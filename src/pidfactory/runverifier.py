"""Independent verification of a saved run's actual bytes.

The verifier reads exactly the files a reviewer would receive. It never treats a
regenerated artifact as a substitute for the saved SVG/PNG: hashes, vector
structure, raster dimensions and oracle answers are checked on saved bytes first.
Regeneration is only a secondary cross-check (``cross_check_render``).

Limitations are deliberate: someone who can rewrite every file (including the
manifest self-hash) can forge a self-consistent run. This layer detects missing,
corrupted, tampered, misplaced and internally inconsistent evidence, not
cryptographic authorship.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from PIL import Image

from pidfactory.canonical import canonical_hash, sha256_hex
from pidfactory.config import GeneratorConfig
from pidfactory.diversity import diversity_summary
from pidfactory.domain.family_quota import family_targets
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.rewrites import RULE_PROFILE
from pidfactory.domain.schema import ComponentType, DiagramGraph
from pidfactory.errors import RenderError
from pidfactory.layout.framing import ViewBox, compute_content_view_box
from pidfactory.layout.geometry import GeometryIR
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.layout.routing import build_geometry, endpoint_point
from pidfactory.oracle import question_spec_from_task
from pidfactory.pipeline import render_graph
from pidfactory.raster_audit import audit_raster_text_routes
from pidfactory.render import parse_svg, parse_view_box
from pidfactory.task_schema import BenchmarkTask
from pidfactory.validate import validate_image, validate_oracle, validate_task

_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_CONTROLLED_DIRS = ("diagrams", "pairs", "graphs", "validations")
_APPROVED_LINE_ROLES = frozenset(
    {
        "crossing",
        "legend-swatch",
        "title-divider",
        "glyph-detail",
        "column-tray",
        "terminal-bar",
    }
)


@dataclass(frozen=True)
class RunFailure:
    """One structured, actionable verification failure."""

    code: str
    detail: str = ""
    task_id: str | None = None
    path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "detail": self.detail,
            "task_id": self.task_id,
            "path": self.path,
        }


@dataclass
class RunVerification:
    """Aggregate result of verifying one saved run."""

    ok: bool = True
    failures: list[RunFailure] = field(default_factory=list)
    tasks_checked: int = 0
    pairs_checked: int = 0
    details: dict[str, Any] = field(default_factory=dict)

    def add(
        self,
        code: str,
        detail: str = "",
        *,
        task_id: str | None = None,
        path: str | None = None,
    ) -> None:
        self.failures.append(RunFailure(code, detail, task_id, path))
        self.ok = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "failures": [failure.to_dict() for failure in self.failures],
            "tasks_checked": self.tasks_checked,
            "pairs_checked": self.pairs_checked,
            "details": self.details,
        }


def _safe_relative(root: Path, relative: str, expected_prefix: str) -> Path | None:
    """Resolve *relative* under *root*, refusing traversal and symlink escapes."""
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative:
        return None
    parts = relative.split("/")
    if parts[0] != expected_prefix or len(parts) < 2:
        return None
    if any(not part or part in {".", ".."} or not _SAFE_NAME.fullmatch(part) for part in parts):
        return None
    cursor = root
    for part in parts:
        cursor = cursor / part
        if cursor.is_symlink():
            return None
    candidate = root.joinpath(*parts).resolve()
    return candidate if candidate.is_relative_to(root) else None


def _safe_stem(value: str) -> bool:
    return bool(isinstance(value, str) and _SAFE_NAME.fullmatch(value))


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _points(element: ElementTree.Element) -> list[tuple[float, float]]:
    raw = element.get("points", "")
    result: list[tuple[float, float]] = []
    for pair in raw.split():
        x_str, _, y_str = pair.partition(",")
        try:
            result.append((float(x_str), float(y_str)))
        except ValueError:
            return []
    return result


def _attr_point(element: ElementTree.Element, x_name: str, y_name: str) -> tuple[float, float]:
    try:
        return (float(element.get(x_name, "")), float(element.get(y_name, "")))
    except ValueError:
        return (float("nan"), float("nan"))


def _near(first: tuple[float, float], second: tuple[float, float], tolerance: float = 0.5) -> bool:
    return abs(first[0] - second[0]) <= tolerance and abs(first[1] - second[1]) <= tolerance


def _stored_view_box(task: BenchmarkTask) -> ViewBox | None:
    raw = task.provenance.get("view_box")
    if isinstance(raw, list) and len(raw) == 4:
        try:
            values = [float(value) for value in raw]
            if values[2] > 0 and values[3] > 0:
                return ViewBox(*values)
        except (TypeError, ValueError):
            pass
    return None


def _task_view_box(task: BenchmarkTask, geometry: GeometryIR, config: GeneratorConfig) -> ViewBox:
    """Read the frame committed to the task, falling back to the deterministic frame."""
    return _stored_view_box(task) or compute_content_view_box(
        geometry, png_width=config.image_width, png_height=config.image_height
    )


def validate_saved_svg(
    svg_text: str,
    graph: DiagramGraph,
    geometry: GeometryIR,
    *,
    expected_view_box: ViewBox | None = None,
) -> list[tuple[str, str]]:
    """Check that saved SVG vector objects actually match the saved graph."""
    problems: list[tuple[str, str]] = []
    try:
        root = parse_svg(svg_text)
    except RenderError as exc:
        return [("svg_parse_failed", str(exc))]
    if expected_view_box is not None:
        try:
            saved_view_box = parse_view_box(svg_text)
        except RenderError as exc:
            return [("view_box_mismatch", str(exc))]
        expected_frame = expected_view_box.as_tuple()
        actual_frame = saved_view_box.as_tuple()
        if any(
            abs(left - right) > 0.02
            for left, right in zip(expected_frame, actual_frame, strict=True)
        ):
            problems.append(
                ("view_box_mismatch", f"expected={expected_frame} saved={actual_frame}")
            )
    elements = list(root.iter())

    def tagged(role: str) -> list[ElementTree.Element]:
        return [element for element in elements if element.get("data-role") == role]

    def ids(role: str) -> set[str]:
        return {element.get("data-id", "") for element in tagged(role) if element.get("data-id")}

    expected_sets = {
        "glyph": set(graph.component_map()),
        "port": set(graph.port_map()),
        "edge": set(graph.connection_map()),
        "junction": set(graph.junction_map()),
        "crossing": {crossing.id for crossing in geometry.crossings},
    }
    for role, expected_ids in expected_sets.items():
        actual = ids(role)
        if actual != expected_ids:
            problems.append(
                (
                    "svg_structure_invalid",
                    f"{role}: missing={sorted(expected_ids - actual)} "
                    f"extra={sorted(actual - expected_ids)}",
                )
            )

    expected_labels = {
        **{component.id: component.tag for component in graph.components},
        **{junction.id: junction.tag for junction in graph.junctions},
    }
    declared_crossings = graph.metadata.get("crossing_ids", [])
    if isinstance(declared_crossings, list):
        expected_labels.update(
            {
                marker_id: marker_id
                for marker_id in declared_crossings
                if isinstance(marker_id, str) and re.fullmatch(r"M-\d{4}", marker_id)
            }
        )
    # Crossing identity is also checked by the dedicated SVG marker above.
    # Only neutral M-#### labels are visible; coordinate-derived X@... IDs are
    # internal geometry keys and are never required or emitted as label text.
    label_elements = {
        element.get("data-id", ""): element.get("text") or (element.text or "").strip()
        for element in tagged("label")
    }
    if set(label_elements) != set(expected_labels):
        problems.append(
            (
                "svg_structure_invalid",
                f"labels: missing={sorted(set(expected_labels) - set(label_elements))}",
            )
        )
    for owner_id, expected_text in expected_labels.items():
        if owner_id in label_elements and label_elements[owner_id] != expected_text:
            problems.append(
                (
                    "missing_svg_text",
                    f"{owner_id}: expected {expected_text!r} found {label_elements[owner_id]!r}",
                )
            )

    polylines = [element for element in elements if _local_name(element.tag) == "polyline"]
    if any(element.get("data-role") not in {"edge", "glyph-detail"} for element in polylines):
        problems.append(("extra_graphical_connection", "undeclared polyline in saved SVG"))
    lines = [element for element in elements if _local_name(element.tag) == "line"]
    if any(element.get("data-role") not in _APPROVED_LINE_ROLES for element in lines):
        problems.append(("extra_graphical_connection", "undeclared line in saved SVG"))

    terminal_bars = tagged("terminal-bar")
    for component in graph.components:
        if component.type not in {ComponentType.INLET, ComponentType.OUTLET}:
            continue
        bars = [item for item in terminal_bars if item.get("data-id") == component.id]
        kinds = sorted(item.get("data-terminal-kind", "") for item in bars)
        if kinds != ["inner", "outer"]:
            problems.append(
                ("visible_terminal_invalid", f"{component.id}: expected two visible bars")
            )
            continue
        ports = [port for port in graph.port_map().values() if port.component_id == component.id]
        if len(ports) != 1 or component.id not in geometry.component_boxes:
            problems.append(("visible_terminal_invalid", f"{component.id}: no unique process port"))
            continue
        anchor = geometry.component_boxes[component.id].port_point(
            ports[0].side, offset=ports[0].offset, orientation=component.orientation
        )
        outer = next(item for item in bars if item.get("data-terminal-kind") == "outer")
        bar_x = float(outer.get("x1", "nan"))
        bar_top = float(outer.get("y1", "nan"))
        bar_bottom = float(outer.get("y2", "nan"))
        if not (
            _near((bar_x, anchor.y), (anchor.x, anchor.y))
            and bar_top - 1.0 <= anchor.y <= bar_bottom + 1.0
        ):
            problems.append(
                (
                    "visible_terminal_discontinuity",
                    f"{component.id}: visible bar does not meet the declared port",
                )
            )

    edges_by_id = {
        element.get("data-id", ""): element for element in tagged("edge") if element.get("data-id")
    }
    for connection in graph.connections:
        element = edges_by_id.get(connection.id)
        if element is None:
            continue
        points = _points(element)
        if len(points) < 2:
            problems.append(("svg_endpoint_mismatch", f"{connection.id}: fewer than two points"))
            continue
        expected_start = endpoint_point(
            graph, geometry.component_boxes, geometry.junction_points, connection.source
        )
        expected_end = endpoint_point(
            graph, geometry.component_boxes, geometry.junction_points, connection.target
        )
        if not _near(points[0], (expected_start.x, expected_start.y)) or not _near(
            points[-1], (expected_end.x, expected_end.y)
        ):
            problems.append(
                (
                    "svg_endpoint_mismatch",
                    f"{connection.id}: {points[0]}->{points[-1]} expected "
                    f"({expected_start.x:g},{expected_start.y:g})->"
                    f"({expected_end.x:g},{expected_end.y:g})",
                )
            )

    for role, expected_points in (
        ("port", geometry.port_points),
        ("junction", geometry.junction_points),
    ):
        for element in tagged(role):
            anchor_id = element.get("data-id", "")
            point = expected_points.get(anchor_id)
            if point is None:
                continue
            actual_point = _attr_point(element, "cx", "cy")
            if not _near(actual_point, (point.x, point.y)):
                problems.append(
                    ("svg_endpoint_mismatch", f"{role} {anchor_id}: anchor coordinate differs")
                )

    crossing_points = {crossing.id: crossing.point for crossing in geometry.crossings}
    for element in tagged("crossing"):
        crossing_id = element.get("data-id", "")
        point = crossing_points.get(crossing_id)
        if point is not None:
            actual_point = _attr_point(element, "cx", "cy")
            if not _near(actual_point, (point.x, point.y)):
                problems.append(
                    ("svg_endpoint_mismatch", f"crossing {crossing_id}: marker coordinate differs")
                )

    return sorted(set(problems))


def _unreadable_labels(
    png: bytes, geometry: GeometryIR, config: GeneratorConfig, frame: ViewBox
) -> list[str]:
    """Conservative raster check: every declared label must leave dark pixels."""
    scale_x = config.image_width / frame.width
    scale_y = config.image_height / frame.height
    unreadable: list[str] = []
    try:
        with Image.open(BytesIO(png)) as image:
            gray = image.convert("L")
            for label in geometry.labels:
                rect = label.rect
                left = max(0, int((rect.x - frame.x) * scale_x) - 2)
                top = max(0, int((rect.y - frame.y) * scale_y) - 2)
                right = min(gray.width, int((rect.x + rect.width - frame.x) * scale_x) + 2)
                bottom = min(gray.height, int((rect.y + rect.height - frame.y) * scale_y) + 2)
                if right <= left or bottom <= top:
                    unreadable.append(label.owner_id)
                    continue
                crop = gray.crop((left, top, right, bottom))
                extrema = crop.getextrema()
                minimum = extrema[0] if isinstance(extrema, tuple) else extrema
                if isinstance(minimum, int) and minimum > 160:
                    unreadable.append(label.owner_id)
    except Exception:  # pragma: no cover - decode already checked separately
        return []
    return sorted(unreadable)


def _verify_manifest(root: Path, result: RunVerification) -> dict[str, Any] | None:
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        result.add("manifest_missing", path="manifest.json")
        return None
    try:
        # Decode raw bytes so Windows CRLF translation cannot alter the content
        # whose hash we recompute below.
        manifest: dict[str, Any] = json.loads(manifest_path.read_bytes().decode("utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result.add("manifest_invalid", str(exc), path="manifest.json")
        return None
    if manifest.get("schema_version") != "1.0":
        result.add("manifest_unsupported", path="manifest.json")
    stored_hash = manifest.pop("manifest_sha256", None)
    recomputed = sha256_hex(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    )
    if stored_hash != recomputed:
        result.add("manifest_hash_mismatch", f"stored={stored_hash} recomputed={recomputed}")
    manifest["manifest_sha256"] = stored_hash
    return manifest


def _verify_task_files(
    root: Path,
    task: BenchmarkTask,
    *,
    directory: str,
    config: GeneratorConfig,
    result: RunVerification,
    geometries: dict[str, GeometryIR] | None = None,
) -> DiagramGraph | None:
    task_id = task.task_id
    if not _safe_stem(task.diagram_id):
        result.add("unsafe_evidence_path", task.diagram_id, task_id=task_id)
        return None
    stem = task.diagram_id
    expected_ref = f"{directory}/{stem}.png"
    if task.image_ref != expected_ref or not _safe_relative(root, task.image_ref, directory):
        result.add("unsafe_image_ref", task.image_ref, task_id=task_id)
        return None

    relative_paths = {
        "graph": f"graphs/{stem}.json",
        "svg": f"{directory}/{stem}.svg",
        "png": task.image_ref,
    }
    paths: dict[str, Path] = {}
    for kind, relative in relative_paths.items():
        resolved = _safe_relative(root, relative, relative.split("/", 1)[0])
        if resolved is None or not resolved.is_file():
            result.add("artifact_missing", relative, task_id=task_id, path=relative)
            return None
        paths[kind] = resolved

    try:
        graph = DiagramGraph.model_validate(json.loads(paths["graph"].read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        result.add("graph_invalid", str(exc)[:200], task_id=task_id, path=relative_paths["graph"])
        return None

    graph_hash = semantic_graph_hash(graph)
    if graph_hash != task.provenance.get("graph_hash"):
        result.add("graph_hash_mismatch", task_id=task_id, path=relative_paths["graph"])

    history_raw = graph.metadata.get("rewrite_history", [])
    history = (
        [item for item in history_raw if isinstance(item, dict)]
        if isinstance(history_raw, list)
        else []
    )
    if history:
        provenance_history = task.provenance.get("rewrite_history", [])
        if (
            not isinstance(provenance_history, list)
            or any(not isinstance(item, dict) for item in provenance_history)
            or provenance_history != history
        ):
            result.add("rewrite_history_mismatch", task_id=task_id)
        for index, record in enumerate(history):
            operator = record.get("operator")
            if not isinstance(operator, str) or not operator:
                result.add("rewrite_record_invalid", f"index={index}", task_id=task_id)
                continue
            if record.get("status") != "accepted" or record.get("rejection_reason"):
                result.add("rewrite_record_invalid", f"index={index}", task_id=task_id)
            if record.get("rule_profile") != RULE_PROFILE:
                result.add("rewrite_record_invalid", f"index={index}", task_id=task_id)
            if not record.get("postcondition_checks") or not record.get("engineering_assumptions"):
                result.add("rewrite_record_invalid", f"index={index}", task_id=task_id)
            source_hash = record.get("source_graph_hash")
            destination_hash = record.get("destination_graph_hash")
            if not isinstance(source_hash, str) or len(source_hash) != 64:
                result.add("rewrite_record_invalid", f"index={index}", task_id=task_id)
            if not isinstance(destination_hash, str) or len(destination_hash) != 64:
                result.add("rewrite_record_invalid", f"index={index}", task_id=task_id)
        if directory == "diagrams" and history[-1].get("destination_graph_hash") != graph_hash:
            result.add("rewrite_terminal_hash_mismatch", task_id=task_id)

    svg_text = paths["svg"].read_text(encoding="utf-8")
    if sha256_hex(svg_text.encode("utf-8")) != task.provenance.get("svg_hash"):
        result.add("svg_hash_mismatch", task_id=task_id, path=relative_paths["svg"])
    png_bytes = paths["png"].read_bytes()
    if sha256_hex(png_bytes) != task.provenance.get("png_hash"):
        result.add("png_hash_mismatch", task_id=task_id, path=relative_paths["png"])

    try:
        geometry = build_geometry(
            graph,
            svg_width=config.svg_width,
            svg_height=config.svg_height,
            font_size=config.font_size,
            layout_key=graph.layout_key,
        )
    except (ValueError, KeyError) as exc:
        result.add("geometry_invalid", str(exc)[:200], task_id=task_id)
        return graph
    if geometries is not None:
        geometries[task.diagram_id] = geometry

    raw_crossings = graph.metadata.get("crossing_ids", [])
    declared_crossings = (
        [item for item in raw_crossings if isinstance(item, str)]
        if isinstance(raw_crossings, list)
        else []
    )
    rendered_crossings = [crossing.id for crossing in geometry.crossings]
    if len(declared_crossings) != len(rendered_crossings) or set(declared_crossings) != set(
        rendered_crossings
    ):
        result.add(
            "crossing_declaration_mismatch",
            f"declared={declared_crossings} rendered={rendered_crossings}",
            task_id=task_id,
            path=relative_paths["graph"],
        )

    frame = _task_view_box(task, geometry, config)
    for code, detail in validate_saved_svg(svg_text, graph, geometry, expected_view_box=frame):
        result.add(code, detail, task_id=task_id, path=relative_paths["svg"])

    image_report = validate_image(
        png_bytes,
        width=config.image_width,
        height=config.image_height,
        geometry=geometry,
        view_box=frame,
        edge_kinds={connection.kind for connection in graph.connections},
    )
    for code in image_report.failed_codes():
        result.add(code, task_id=task_id, path=relative_paths["png"])
    for owner_id in _unreadable_labels(png_bytes, geometry, config, frame):
        result.add("png_label_unreadable", owner_id, task_id=task_id, path=relative_paths["png"])

    spec = question_spec_from_task(task)
    for code in validate_oracle(graph, spec).failed_codes():
        result.add(code, task_id=task_id)
    for code in validate_task(
        task.to_dict(),
        spec=spec,
        image_ref=task.image_ref,
        seen_fingerprints=None,
    ).failed_codes():
        result.add(code, task_id=task_id)

    return graph


def _verify_visual_quality(
    root: Path,
    config: GeneratorConfig,
    main_tasks: list[BenchmarkTask],
    pair_tasks: list[BenchmarkTask],
    graphs_by_id: dict[str, DiagramGraph],
    geometries: dict[str, GeometryIR],
    result: RunVerification,
) -> None:
    """Reclassify visual quality from saved SVG bytes and compare with the run record."""
    path = root / "visual_quality.json"
    if not path.is_file() or path.is_symlink():
        result.add("visual_quality_report_missing", path="visual_quality.json")
        return
    try:
        saved = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        result.add("visual_quality_report_invalid", str(exc)[:200], path="visual_quality.json")
        return
    if saved.get("schema_version") != "1.0" or not isinstance(saved.get("images"), list):
        result.add(
            "visual_quality_report_invalid", "unsupported schema", path="visual_quality.json"
        )
        return
    stored_reports = {
        str(item.get("rendered_svg", "")): item
        for item in saved["images"]
        if isinstance(item, dict)
    }
    recomputed_codes: Counter[str] = Counter()
    recomputed_box_contacts = 0
    recomputed_raw_intersections = 0
    recomputed_authorized = 0
    recomputed_crossings = 0
    raster_images = 0
    raster_overlap_pixels = 0
    for task, directory in (
        *((item, "diagrams") for item in main_tasks),
        *((item, "pairs") for item in pair_tasks),
    ):
        stem = task.diagram_id
        svg_ref = f"{directory}/{stem}.svg"
        graph = graphs_by_id.get(stem)
        geometry = geometries.get(stem)
        svg_path = _safe_relative(root, svg_ref, directory)
        if graph is None or geometry is None or svg_path is None or not svg_path.is_file():
            result.add("visual_quality_report_missing", svg_ref, task_id=task.task_id)
            continue
        if svg_ref not in stored_reports:
            result.add("visual_quality_report_missing", svg_ref, task_id=task.task_id)
            continue
        recomputed = audit_svg_geometry(
            svg_path.read_text(encoding="utf-8"),
            graph,
            geometry,
            diagram_id=stem,
            svg_ref=svg_ref,
            png_width=config.image_width,
            png_height=config.image_height,
            font_size=config.font_size,
            render_profile=str(task.provenance.get("image_profile", config.image_profile)),
        )
        fatal_codes = sorted(
            item.code for item in recomputed.violations if item.severity.value == "fatal"
        )
        if fatal_codes:
            result.add(
                "visual_quality_violation",
                ",".join(fatal_codes),
                task_id=task.task_id,
                path=svg_ref,
            )
        stored = stored_reports[svg_ref]
        stored_codes = sorted(
            item.get("code", "")
            for item in stored.get("violations", [])
            if isinstance(item, dict) and item.get("severity") == "fatal"
        )
        if (
            stored_codes != fatal_codes
            or stored.get("classified_fatal_count") != recomputed.classified_fatal_count
        ):
            result.add(
                "visual_quality_report_mismatch",
                f"stored={stored_codes} recomputed={fatal_codes}",
                task_id=task.task_id,
                path=svg_ref,
            )
        recomputed_codes.update(fatal_codes)
        recomputed_box_contacts += recomputed.raw_box_segment_contacts
        recomputed_raw_intersections += recomputed.raw_segment_pair_intersections
        recomputed_authorized += recomputed.authorized_port_contacts
        recomputed_crossings += recomputed.declared_crossings

        raster = audit_raster_text_routes(
            svg_path.read_text(encoding="utf-8"),
            graph,
            geometry,
            diagram_id=stem,
            png_width=config.image_width,
            png_height=config.image_height,
            font_size=config.font_size,
        )
        raster_images += 1
        raster_overlap_pixels += raster.overlap_pixels
        if not raster.ok:
            result.add(
                "raster_text_route_collision",
                f"overlap_pixels={raster.overlap_pixels} labels="
                + ",".join(item.text for item in raster.collisions),
                task_id=task.task_id,
                path=svg_ref,
            )
    result.details["raster_text_route"] = {
        "images": raster_images,
        "overlap_pixels": raster_overlap_pixels,
        "ok": raster_overlap_pixels == 0,
    }

    aggregate = saved.get("aggregate", {})
    if not isinstance(aggregate, dict):
        result.add("visual_quality_report_invalid", "aggregate missing", path="visual_quality.json")
        return
    expected_aggregate = {
        "images": len(main_tasks) + len(pair_tasks),
        "classified_fatal_violations": sum(recomputed_codes.values()),
        "raw_box_segment_contacts": recomputed_box_contacts,
        "raw_segment_pair_intersections": recomputed_raw_intersections,
        "authorized_port_contacts": recomputed_authorized,
        "declared_crossings": recomputed_crossings,
        "fatal_counts_by_code": dict(sorted(recomputed_codes.items())),
        "zero_fatal": not recomputed_codes,
    }
    for key, value in expected_aggregate.items():
        if aggregate.get(key) != value:
            result.add(
                "visual_quality_report_mismatch",
                f"{key}: stored={aggregate.get(key)!r} recomputed={value!r}",
                path="visual_quality.json",
            )


def verify_run(run_dir: Path, *, cross_check_render: bool = True) -> RunVerification:
    """Verify all saved evidence in *run_dir* without modifying submitted files."""
    result = RunVerification()
    root = run_dir.resolve()
    if not root.is_dir():
        result.add("run_not_directory", str(run_dir))
        return result

    manifest = _verify_manifest(root, result)
    if manifest is None:
        return result
    try:
        config = GeneratorConfig.model_validate(manifest["config"])
    except (KeyError, ValueError) as exc:
        result.add("config_invalid", str(exc)[:200])
        return result

    try:
        main_records = _read_jsonl(root / "tasks.jsonl")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        result.add("tasks_invalid", str(exc)[:200], path="tasks.jsonl")
        return result
    pairs_path = root / "pairs.jsonl"
    pair_records = _read_jsonl(pairs_path) if pairs_path.is_file() else []
    try:
        main_tasks = [BenchmarkTask.model_validate(record) for record in main_records]
        pair_tasks = [BenchmarkTask.model_validate(record) for record in pair_records]
    except ValueError as exc:
        result.add("task_schema_invalid", str(exc)[:200])
        return result

    all_ids = [task.task_id for task in (*main_tasks, *pair_tasks)]
    if len(all_ids) != len(set(all_ids)):
        result.add("duplicate_task_id")
    result.tasks_checked = len(main_tasks)
    result.pairs_checked = len(pair_tasks)

    graphs_by_id: dict[str, DiagramGraph] = {}
    geometries: dict[str, GeometryIR] = {}
    for task, directory in (
        *((item, "diagrams") for item in main_tasks),
        *((item, "pairs") for item in pair_tasks),
    ):
        graph = _verify_task_files(
            root, task, directory=directory, config=config, result=result, geometries=geometries
        )
        if graph is not None:
            graphs_by_id[task.diagram_id] = graph

    _verify_visual_quality(root, config, main_tasks, pair_tasks, graphs_by_id, geometries, result)
    _verify_evidence_policy(root, main_tasks, pair_tasks, result)
    _verify_pairs(manifest, main_tasks, pair_tasks, graphs_by_id, result)
    _verify_manifest_counts(root, manifest, main_tasks, pair_tasks, graphs_by_id, result, config)

    recomputed_semantic = canonical_hash(sorted(task.semantic_hash() for task in main_tasks))
    if recomputed_semantic != manifest.get("canonical", {}).get("semantic_hash"):
        result.add("semantic_hash_mismatch")
    recomputed_render = canonical_hash(
        sorted(task.provenance.get("png_hash") for task in main_tasks)
    )
    if recomputed_render != manifest.get("canonical", {}).get("render_hash"):
        result.add("render_hash_mismatch")

    if cross_check_render and result.ok:
        for task, directory in (
            *((item, "diagrams") for item in main_tasks),
            *((item, "pairs") for item in pair_tasks),
        ):
            graph = graphs_by_id.get(task.diagram_id)
            if graph is None:
                continue
            try:
                artifacts = render_graph(
                    graph,
                    svg_width=config.svg_width,
                    svg_height=config.svg_height,
                    font_size=config.font_size,
                    png_width=config.image_width,
                    png_height=config.image_height,
                    profile=str(task.provenance.get("image_profile", "benchmark_clean")),  # type: ignore[arg-type]
                    debug_overlays=bool(config.debug_overlays),
                    view_box=_stored_view_box(task),
                )
            except Exception as exc:  # cross-check must not crash verification
                result.add("render_cross_check_failed", str(exc)[:200], task_id=task.task_id)
                continue
            if artifacts.svg_hash != task.provenance.get(
                "svg_hash"
            ) or artifacts.png_hash != task.provenance.get("png_hash"):
                result.add("render_cross_check_mismatch", task_id=task.task_id)
            _ = directory

    result.details = {
        "semantic_hash_recomputed": recomputed_semantic,
        "semantic_hash_manifest": manifest.get("canonical", {}).get("semantic_hash"),
        "generator_version": manifest.get("generator_version"),
    }
    return result


def _verify_manifest_counts(
    root: Path,
    manifest: dict[str, Any],
    main_tasks: list[BenchmarkTask],
    pair_tasks: list[BenchmarkTask],
    graphs_by_id: dict[str, DiagramGraph],
    result: RunVerification,
    config: GeneratorConfig,
) -> None:
    """Recompute saveable counts instead of trusting manifest declarations."""
    counts = manifest.get("counts", {})
    if not isinstance(counts, dict):
        result.add("manifest_counts_invalid")
        return
    if counts.get("accepted") != len(main_tasks):
        result.add(
            "manifest_count_mismatch",
            f"accepted: manifest={counts.get('accepted')} saved={len(main_tasks)}",
        )
    if counts.get("attempts", 0) < counts.get("accepted", 0):
        result.add("manifest_count_mismatch", "attempts lower than accepted")
    family_counts: dict[str, int] = {}
    for task in main_tasks:
        family_counts[task.question_family] = family_counts.get(task.question_family, 0) + 1
    if counts.get("family_counts") != family_counts:
        result.add("manifest_count_mismatch", "family_counts differ from saved tasks")
    quota = manifest.get("family_quota", {})
    expected_targets = (
        family_targets(config.count, config.families) if config.balance_families else {}
    )
    if not isinstance(quota, dict) or quota.get("targets", {}) != expected_targets:
        result.add("manifest_family_quota_mismatch", "quota targets differ from config")
    elif config.balance_families:
        if quota.get("achieved", {}) != family_counts:
            result.add("manifest_family_quota_mismatch", "quota achieved differs from saved tasks")
        expected_met = sum(
            1
            for family, target in expected_targets.items()
            if family_counts.get(family, 0) >= target
        )
        if quota.get("families_met") != expected_met:
            result.add("manifest_family_quota_mismatch", "families_met differs from saved tasks")
    rejected_path = root / "rejected.jsonl"
    saved_rejections = len(_read_jsonl(rejected_path)) if rejected_path.is_file() else 0
    if counts.get("rejected") != saved_rejections:
        result.add(
            "manifest_count_mismatch",
            f"rejected: manifest={counts.get('rejected')} saved={saved_rejections}",
        )
    graphs = [
        graphs_by_id[task.diagram_id] for task in main_tasks if task.diagram_id in graphs_by_id
    ]
    if len(graphs) == len(main_tasks):
        summary = diversity_summary(
            graphs,
            graph_hashes=[str(task.provenance.get("graph_hash", "")) for task in main_tasks],
            representative_ids=[task.task_id for task in main_tasks],
        )
        declared = manifest.get("diversity", {})
        for key in ("tag_distinct_graph_count", "topology_distinct_graph_count"):
            if declared.get(key) != summary[key]:
                result.add(
                    "manifest_diversity_mismatch", f"{key}: {declared.get(key)} != {summary[key]}"
                )
    if len(pair_tasks) != len(manifest.get("pairs", [])):
        result.add("manifest_count_mismatch", "pair count differs from saved pair records")


def _verify_evidence_policy(
    root: Path,
    main_tasks: list[BenchmarkTask],
    pair_tasks: list[BenchmarkTask],
    result: RunVerification,
) -> None:
    expected: set[str] = {"manifest.json", "tasks.jsonl"}
    if pair_tasks:
        expected.add("pairs.jsonl")
    for tasks, directory in ((main_tasks, "diagrams"), (pair_tasks, "pairs")):
        for task in tasks:
            if not _safe_stem(task.diagram_id):
                continue
            stem = task.diagram_id
            expected.update(
                {
                    f"{directory}/{stem}.svg",
                    f"{directory}/{stem}.png",
                    f"graphs/{stem}.json",
                }
            )
    for task in main_tasks:
        if _safe_stem(task.task_id):
            expected.add(f"validations/{task.task_id}.json")
    for directory in _CONTROLLED_DIRS:
        folder = root / directory
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if relative not in expected:
                result.add("unexpected_evidence", relative, path=relative)

    for task in main_tasks:
        validation_path = root / "validations" / f"{task.task_id}.json"
        if not validation_path.is_file():
            continue
        try:
            payload = json.loads(validation_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            result.add("validation_metadata_invalid", str(exc)[:200], task_id=task.task_id)
            continue
        if payload.get("task_id") != task.task_id or payload.get("accepted") is not True:
            result.add("validation_metadata_conflict", task_id=task.task_id)


def _verify_pairs(
    manifest: dict[str, Any],
    main_tasks: list[BenchmarkTask],
    pair_tasks: list[BenchmarkTask],
    graphs_by_id: dict[str, DiagramGraph],
    result: RunVerification,
) -> None:
    main_by_id = {task.task_id: task for task in main_tasks}
    pair_by_id = {task.task_id: task for task in pair_tasks}
    records = manifest.get("pairs", [])
    if not isinstance(records, list):
        result.add("pair_metadata_invalid")
        return
    seen_variants: set[str] = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            result.add("pair_metadata_invalid", str(index))
            continue
        base = main_by_id.get(str(record.get("base_task_id")))
        variant = pair_by_id.get(str(record.get("variant_task_id")))
        if base is None or variant is None:
            result.add("pair_task_missing", str(record))
            continue
        if variant.task_id in seen_variants:
            result.add("pair_duplicate", variant.task_id)
        seen_variants.add(variant.task_id)
        graph_hash_equal = base.provenance.get("graph_hash") == variant.provenance.get("graph_hash")
        answer_equal = base.answer == variant.answer
        if record.get("graph_hash_equal") is not graph_hash_equal:
            result.add("pair_inconsistent", "graph_hash_equal", task_id=base.task_id)
        if record.get("answer_equal") is not answer_equal:
            result.add("pair_inconsistent", "answer_equal", task_id=base.task_id)
        if (
            record.get("base_answer") != base.answer
            or record.get("variant_answer") != variant.answer
        ):
            result.add("pair_inconsistent", "answer mismatch", task_id=base.task_id)
        expected_provenance = {
            "base_image_ref": base.image_ref,
            "variant_image_ref": variant.image_ref,
            "base_png_hash": base.provenance.get("png_hash"),
            "variant_png_hash": variant.provenance.get("png_hash"),
            "base_svg_hash": base.provenance.get("svg_hash"),
            "variant_svg_hash": variant.provenance.get("svg_hash"),
            "base_view_box": base.provenance.get("view_box"),
            "variant_view_box": variant.provenance.get("view_box"),
        }
        for key, expected in expected_provenance.items():
            if record.get(key) != expected:
                result.add("pair_inconsistent", key, task_id=base.task_id)
        pair_type = str(record.get("pair_type", ""))
        diff = record.get("exact_graph_diff")
        if not isinstance(diff, dict):
            result.add("pair_inconsistent", "exact_graph_diff missing", task_id=base.task_id)
        if pair_type == "layout_invariant" and not (graph_hash_equal and answer_equal):
            result.add("pair_inconsistent", "layout pair changed semantics", task_id=base.task_id)
        if pair_type == "topology_counterfactual":
            if graph_hash_equal or answer_equal:
                result.add("pair_inconsistent", "counterfactual did not flip", task_id=base.task_id)
            base_graph = graphs_by_id.get(base.diagram_id)
            variant_graph = graphs_by_id.get(variant.diagram_id)
            changed = record.get("changed_edge_ids")
            if (
                base_graph is None
                or variant_graph is None
                or not isinstance(changed, list)
                or not changed
            ):
                result.add(
                    "pair_inconsistent", "missing changed-edge evidence", task_id=base.task_id
                )
            else:
                base_edges = set(base_graph.connection_map())
                variant_edges = set(variant_graph.connection_map())
                if not set(changed) <= base_edges - variant_edges:
                    result.add(
                        "pair_inconsistent", "changed edges not removed", task_id=base.task_id
                    )
                if isinstance(diff, dict):
                    described: set[str] = set()
                    for key in ("removed_connections", "added_connections"):
                        values = diff.get(key)
                        if isinstance(values, list):
                            described.update(
                                str(item.get("id"))
                                for item in values
                                if isinstance(item, dict) and "id" in item
                            )
                    if not set(changed) <= described:
                        result.add(
                            "pair_inconsistent",
                            "changed edge not in exact diff",
                            task_id=base.task_id,
                        )
    if seen_variants != set(pair_by_id):
        result.add("pair_unreferenced", str(sorted(set(pair_by_id) - seen_variants)))


__all__ = ["RunFailure", "RunVerification", "validate_saved_svg", "verify_run"]
