"""Raster-size text-versus-route collision evidence.

The SVG quality gate works in drawing coordinates. This module answers the
reviewer's separate question: after rasterization at the exact model-facing PNG
size, do any label glyphs share pixels with a process, measurement or control
stroke? A route mask and each label mask are rendered from the *saved SVG bytes*
with the same renderer and output size as the delivered PNG, then intersected.

An authorized attachment zone around the label owner's own port/junction is
excluded so an intentionally adjacent tag is not reported as a collision. This
is an objective machine check, not human legibility judgement.
"""

from __future__ import annotations

from html import escape
from io import BytesIO
from math import ceil
from xml.etree import ElementTree

import cairosvg
from PIL import Image, ImageChops
from pydantic import BaseModel, ConfigDict

from pidfactory.domain.schema import DiagramGraph
from pidfactory.domain.symbol_legend import EDGE_STYLE
from pidfactory.layout.framing import ViewBox
from pidfactory.layout.geometry import GeometryIR, Point
from pidfactory.layout.quality import _parse_svg_geometry
from pidfactory.render import parse_view_box

_OWNER_CONTACT_RADIUS = 18.0
_DARK_PIXEL = 128
_INK_LOOKUP = tuple(1 if value < _DARK_PIXEL else 0 for value in range(256))


class RasterCollision(BaseModel):
    model_config = ConfigDict(frozen=True)

    label_id: str
    text: str
    overlap_pixels: int
    sample_pixel: tuple[int, int] = (0, 0)


class RasterAuditReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    diagram_id: str
    raster_width: int
    raster_height: int
    route_pixels: int
    label_pixels: int
    overlap_pixels: int
    ok: bool
    collisions: tuple[RasterCollision, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return self.model_dump(mode="json")


def _owner_anchors(graph: DiagramGraph, geometry: GeometryIR, owner: str) -> tuple[Point, ...]:
    anchors: list[Point] = []
    if owner in geometry.junction_points:
        anchors.append(geometry.junction_points[owner])
    for port in graph.port_map().values():
        if port.component_id == owner and port.id in geometry.port_points:
            anchors.append(geometry.port_points[port.id])
    return tuple(anchors)


def _svg_header(frame: ViewBox) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{frame.width:g}" '
        f'height="{frame.height:g}" viewBox="{frame.as_svg()}">'
        f'<rect x="{frame.x:g}" y="{frame.y:g}" '
        f'width="{frame.width:g}" height="{frame.height:g}" fill="white"/>'
    )


def _mask_svg(frame: ViewBox, shapes: tuple[str, ...]) -> bytes:
    return (_svg_header(frame) + "".join(shapes) + "</svg>").encode("utf-8")


def _rasterize(svg: bytes, width: int, height: int) -> Image.Image:
    png = cairosvg.svg2png(bytestring=svg, output_width=width, output_height=height)
    return Image.open(BytesIO(png)).convert("L")


def _ink_pixels(mask: Image.Image) -> bytearray:
    return bytearray(mask.point(_INK_LOOKUP).tobytes())


def audit_raster_text_routes(
    svg_text: str,
    graph: DiagramGraph,
    geometry: GeometryIR,
    *,
    diagram_id: str,
    png_width: int,
    png_height: int,
    font_size: int,
) -> RasterAuditReport:
    """Intersect rasterized label ink with route ink at the delivered PNG size."""
    parsed = _parse_svg_geometry(svg_text, graph, geometry, font_size)
    frame = parse_view_box(svg_text)
    connection_map = graph.connection_map()
    route_shapes: list[str] = []
    for edge_id, points in sorted(parsed.routes.items()):
        connection = connection_map.get(edge_id)
        if connection is None:
            continue
        style = EDGE_STYLE[connection.kind]
        polyline = " ".join(f"{point.x:g},{point.y:g}" for point in points)
        dash = str(style.get("dasharray", ""))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        route_shapes.append(
            f'<polyline points="{polyline}" fill="none" stroke="black" '
            f'stroke-width="{float(str(style["width"])):g}"{dash_attr}/>'
        )
    root = ElementTree.fromstring(svg_text)
    arrow_shapes: list[str] = []
    for element in root.iter():
        if element.get("data-role") != "arrow" or element.tag.rsplit("}", 1)[-1] != "polygon":
            continue
        raw_points = element.get("points", "").split()
        arrow_points: list[tuple[float, float]] = []
        for pair in raw_points:
            coordinates = pair.split(",", maxsplit=1)
            if len(coordinates) != 2:
                continue
            try:
                arrow_points.append((float(coordinates[0]), float(coordinates[1])))
            except ValueError:
                continue
        if len(arrow_points) < 3:
            continue
        point_text = " ".join(f"{x:g},{y:g}" for x, y in arrow_points)
        arrow_shapes.append(f'<polygon points="{point_text}" fill="black"/>')
    route_mask = _rasterize(
        _mask_svg(frame, tuple(route_shapes)),
        png_width,
        png_height,
    )
    route_pixels_bytes = _ink_pixels(route_mask)
    arrow_mask = _rasterize(_mask_svg(frame, tuple(arrow_shapes)), png_width, png_height)
    arrow_pixels_bytes = _ink_pixels(arrow_mask)
    combined_mask = ImageChops.lighter(route_mask.point(_INK_LOOKUP), arrow_mask.point(_INK_LOOKUP))
    route_pixels = combined_mask.histogram()[1]

    scale_x = png_width / frame.width
    scale_y = png_height / frame.height
    collisions: list[RasterCollision] = []
    label_pixels = 0
    total_overlap = 0
    label_items = sorted(parsed.labels.items())
    label_shapes = tuple(
        f'<text x="{rect.x + rect.width / 2:g}" y="{rect.y + rect.height - 3:g}" '
        'font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="{font_size}" font-weight="bold" text-anchor="middle" '
        f'fill="black">{escape(text)}</text>'
        for _, (text, rect) in label_items
    )
    # Rasterize all labels in one CairoSVG call. The per-label collision test
    # below uses the already measured label bounds, so drawing labels together
    # preserves the same union of glyph pixels while avoiding one full image
    # rasterization per component.
    label_mask = _rasterize(_mask_svg(frame, label_shapes), png_width, png_height)
    label_ink = _ink_pixels(label_mask)
    for owner, (text, rect) in label_items:
        anchors = _owner_anchors(graph, geometry, owner)
        radius_x = max(2, ceil(_OWNER_CONTACT_RADIUS * scale_x))
        radius_y = max(2, ceil(_OWNER_CONTACT_RADIUS * scale_y))
        anchor_pixels = tuple(
            (int((anchor.x - frame.x) * scale_x), int((anchor.y - frame.y) * scale_y))
            for anchor in anchors
        )
        left = max(0, int((rect.x - frame.x) * scale_x))
        right = min(png_width, int((rect.x + rect.width - frame.x) * scale_x) + 1)
        top = max(0, int((rect.y - 4 - frame.y) * scale_y))
        bottom = min(png_height, int((rect.y + rect.height + 2 - frame.y) * scale_y) + 1)
        overlap = 0
        sample = (0, 0)
        for y in range(top, bottom):
            row = y * png_width
            for x in range(left, right):
                if label_ink[row + x]:
                    label_pixels += 1
                    index = row + x
                    # Exempt only the owner's nearby line attachment. Arrowhead
                    # ink remains collision evidence even inside that zone.
                    in_owner_zone = any(
                        ((x - cx) / radius_x) ** 2 + ((y - cy) / radius_y) ** 2 <= 1.0
                        for cx, cy in anchor_pixels
                    )
                    route_occupied = bool(arrow_pixels_bytes[index]) or (
                        bool(route_pixels_bytes[index]) and not in_owner_zone
                    )
                    if route_occupied:
                        overlap += 1
                        if sample == (0, 0):
                            sample = (x, y)
        total_overlap += overlap
        if overlap:
            collisions.append(
                RasterCollision(
                    label_id=owner,
                    text=text,
                    overlap_pixels=overlap,
                    sample_pixel=sample,
                )
            )
    return RasterAuditReport(
        diagram_id=diagram_id,
        raster_width=png_width,
        raster_height=png_height,
        route_pixels=route_pixels,
        label_pixels=label_pixels,
        overlap_pixels=total_overlap,
        ok=total_overlap == 0,
        collisions=tuple(collisions),
    )
