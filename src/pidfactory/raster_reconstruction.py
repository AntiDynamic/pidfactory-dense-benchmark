"""Pixel-only reconstruction for a deliberately narrow straight-route profile.

This module takes PNG bytes and visible tag strings only. It does not read an
SVG, graph, layout hints, expected coordinates, or answer key. It supports a
single horizontal process chain with the project's clean synthetic renderer;
branching, crossings, bends, colored instrument lines, and damaged OCR return
``unsupported`` rather than a guessed graph.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_TAG_PATTERN = re.compile(r"(?:IN|OUT|XV|E|V|P|J)-[0-9]{3,5}\Z")
_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/Adwaita/AdwaitaSans-Bold.ttf",
)


@dataclass(frozen=True, slots=True)
class RasterTag:
    tag: str
    center: tuple[float, float]
    bounds: tuple[int, int, int, int]
    confidence: float


@dataclass(frozen=True, slots=True)
class RasterEdge:
    source_tag: str
    target_tag: str
    arrow_tip: tuple[int, int]
    arrow_score: float


@dataclass(frozen=True, slots=True)
class RasterReconstruction:
    status: str
    image_size: tuple[int, int]
    tags: tuple[RasterTag, ...]
    process_edges: tuple[RasterEdge, ...]
    route_row: int | None
    issues: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return self.status == "fully_reconstructed"


def _font_path(explicit: str | Path | None) -> Path | None:
    if explicit is not None:
        candidate = Path(explicit)
        return candidate if candidate.is_file() else None
    return next((Path(value) for value in _FONT_CANDIDATES if Path(value).is_file()), None)


def _tag_template(tag: str, font_path: Path, size: int) -> np.ndarray:
    font = ImageFont.truetype(str(font_path), size)
    left, top, right, bottom = font.getbbox(tag)
    image = Image.new("L", (round(right - left + 4), round(bottom - top + 4)), 255)
    ImageDraw.Draw(image).text((2 - left, 2 - top), tag, font=font, fill=15)
    return np.asarray(image)


def _locate_tag(
    gray: np.ndarray, tag: str, font_path: Path, *, threshold: float
) -> RasterTag | None:
    best_score = -1.0
    best: tuple[int, int, int, int] | None = None
    # The renderer may scale its SVG viewBox to the PNG bounds. Search the
    # supported label range in pixels instead of assuming SVG font units equal
    # raster glyph height.
    for size in range(18, 45, 2):
        template = _tag_template(tag, font_path, size)
        if template.shape[0] >= gray.shape[0] or template.shape[1] >= gray.shape[1]:
            continue
        scores = cv2.matchTemplate(gray, template, cv2.TM_CCOEFF_NORMED)
        _, score, _, (x, y) = cv2.minMaxLoc(scores)
        if score > best_score:
            best_score = float(score)
            best = (x, y, template.shape[1], template.shape[0])
    if best is None or best_score < threshold:
        return None
    x, y, width, height = best
    return RasterTag(
        tag,
        (x + width / 2, y + height / 2),
        (x, y, x + width, y + height),
        best_score,
    )


def _arrow_profile(binary: np.ndarray, row: int, start: int, end: int) -> tuple[float, float, int]:
    top = max(0, row - 5)
    bottom = min(binary.shape[0], row + 6)
    profile = binary[top:bottom, start:end].copy()
    center = row - top
    profile[max(0, center - 1) : min(profile.shape[0], center + 2), :] = False
    vertical_ink = profile.sum(axis=0).astype(np.float64)
    best_score = 0.0
    best_corr = 0.0
    best_x = start
    ramp = np.arange(11, dtype=np.float64)
    for offset in range(max(0, len(vertical_ink) - 10)):
        window = vertical_ink[offset : offset + 11]
        total = float(window.sum())
        if total < 34 or window.std() < 0.5:
            continue
        correlation = float(np.corrcoef(ramp, window)[0, 1])
        score = abs(correlation) * total
        if score > best_score:
            best_score, best_corr, best_x = score, correlation, start + offset
    return best_score, best_corr, best_x


def reconstruct_straight_serial_png(
    png_bytes: bytes,
    candidate_tags: tuple[str, ...],
    *,
    font_path: str | Path | None = None,
    tag_threshold: float = 0.56,
) -> RasterReconstruction:
    """Recover visible tags and directed links for a no-branch straight chain.

    ``candidate_tags`` is a set of tag spellings to search for in the pixels,
    drawn from the question's visible references or a documented task lexicon.
    It is not a list of coordinates or a semantic graph. The parser requires
    each named tag to be present exactly once and refuses line geometries that
    do not match its supported one-row chain contract.
    """
    try:
        with Image.open(BytesIO(png_bytes)) as source:
            if source.format != "PNG":
                raise ValueError("input bytes are not PNG")
            rgb = np.asarray(source.convert("RGB"))
    except Exception as error:
        return RasterReconstruction("unsupported", (0, 0), (), (), None, (str(error),))
    height, width = rgb.shape[:2]
    issues: list[str] = []
    if width < 1200 or height < 700:
        issues.append("image dimensions are outside the qualified native-resolution range")
    if not candidate_tags or len(candidate_tags) != len(set(candidate_tags)):
        issues.append("candidate_tags must be a nonempty unique tuple")
    if any(_TAG_PATTERN.fullmatch(tag) is None for tag in candidate_tags):
        issues.append("one or more candidate tags are outside the documented tag syntax")
    font = _font_path(font_path)
    if font is None:
        issues.append("a supported bold font is unavailable for pixel tag matching")
    if issues:
        return RasterReconstruction("unsupported", (width, height), (), (), None, tuple(issues))
    assert font is not None

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    tags: list[RasterTag] = []
    for spelling in candidate_tags:
        detected = _locate_tag(gray, spelling, font, threshold=tag_threshold)
        if detected is None:
            issues.append(f"visible tag could not be matched from PNG pixels: {spelling}")
        else:
            tags.append(detected)
    if issues:
        return RasterReconstruction(
            "ambiguous", (width, height), tuple(tags), (), None, tuple(issues)
        )
    centers = [tag.center[0] for tag in tags]
    if any(abs(centers[i] - centers[j]) < 60 for i in range(len(centers)) for j in range(i)):
        return RasterReconstruction(
            "ambiguous",
            (width, height),
            tuple(tags),
            (),
            None,
            ("two candidate labels have overlapping horizontal positions",),
        )

    order = sorted(tags, key=lambda item: item.center[0])
    dark = gray < 85
    row_start, row_end = int(height * 0.35), int(height * 0.68)
    row_counts = dark[row_start:row_end].sum(axis=1)
    row = row_start + int(np.argmax(row_counts))
    if int(row_counts.max(initial=0)) < int(width * 0.04):
        return RasterReconstruction(
            "unsupported",
            (width, height),
            tuple(order),
            (),
            None,
            ("no dominant horizontal process route was found",),
        )

    edges: list[RasterEdge] = []
    for left, right in pairwise(order):
        # The visible arrow may be placed close to either terminal. Candidate
        # labels locate the interval; a small exclusion protects the glyphs
        # while retaining arrows adjacent to equipment ports.
        start = round(left.center[0] + 25)
        end = round(right.center[0] - 25)
        if end - start < 20 or start < 0 or end >= width:
            issues.append("candidate labels do not leave a supported straight pipe interval")
            continue
        segment_pixels = np.flatnonzero(dark[row, start:end])
        runs = np.split(segment_pixels, np.where(np.diff(segment_pixels) > 1)[0] + 1)
        longest_pipe_run = max((len(run) for run in runs), default=0)
        if longest_pipe_run < 30:
            issues.append(
                f"no continuous horizontal pipe pixels between {left.tag} and {right.tag}"
            )
            continue
        score, correlation, arrow_x = _arrow_profile(dark, row, start, end)
        if score < 34 or abs(correlation) < 0.55:
            issues.append(
                f"arrow direction is not independently visible between {left.tag} and {right.tag}"
            )
            continue
        if correlation < 0:
            source_tag, target_tag = left.tag, right.tag
        else:
            source_tag, target_tag = right.tag, left.tag
        edges.append(
            RasterEdge(
                source_tag,
                target_tag,
                (arrow_x + 5, row),
                round(score, 3),
            )
        )
    status = "fully_reconstructed" if not issues and len(edges) == len(order) - 1 else "unsupported"
    return RasterReconstruction(
        status, (width, height), tuple(order), tuple(edges), row, tuple(issues)
    )
