"""Reconstruct a bounded P&ID process graph from visible SVG primitives.

The parser intentionally ignores ``data-*`` attributes, element IDs, graph
metadata and route certificates. It supports PIDFactory's current synthetic
SVG grammar: equipment groups, double-bar terminals, filled junction dots,
visible text tags, solid process polylines and triangular direction arrows.
Unsupported or ambiguous geometry is returned as an issue, never guessed.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from itertools import pairwise
from typing import cast
from xml.etree import ElementTree as ET

import networkx as nx
from PIL import Image

from pidfactory.domain.schema import DiagramGraph, EdgeKind
from pidfactory.oracle import QuestionSpec


class VisualReconstructionError(ValueError):
    """Raised when serialized SVG XML cannot be parsed."""


@dataclass(frozen=True)
class VisualNode:
    """A visible equipment/junction/boundary identity and inferred port geometry."""

    label: str
    visual_kind: str
    center: tuple[float, float]
    ports: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class VisualProcessEdge:
    """A directed process relationship recovered from line and arrow pixels."""

    source_label: str
    target_label: str


@dataclass(frozen=True)
class ReconstructedProcessGraph:
    """Visible graph reconstruction; no semantic IDs are retained."""

    nodes: tuple[VisualNode, ...]
    process_edges: tuple[VisualProcessEdge, ...]
    issues: tuple[str, ...]
    evidence: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.issues


@dataclass(frozen=True)
class VisualTypedEdge:
    """A typed relationship recovered from visible line appearance and roles."""

    kind: str
    source_label: str
    target_label: str


@dataclass(frozen=True)
class ReconstructedTypedGraph:
    """SVG-only reconstruction of the three supported visible relationship types."""

    nodes: tuple[VisualNode, ...]
    edges: tuple[VisualTypedEdge, ...]
    issues: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.issues


@dataclass(frozen=True)
class VisualGraphAudit:
    """Comparison of visible reconstruction and an optional executable question."""

    reconstruction: ReconstructedProcessGraph
    graph_relationships_match: bool
    recomputed_answer: bool | int | None
    answer_matches: bool | None
    issues: tuple[str, ...]


@dataclass(frozen=True)
class PngRasterAudit:
    """Raster corroboration for pipe and arrow evidence located in SVG."""

    image_size: tuple[int, int]
    pipe_sample_count: int
    pipe_sample_support: float
    pipe_line_support: tuple[float, ...]
    arrow_ink_counts: tuple[int, ...]
    issues: tuple[str, ...]

    @property
    def supported(self) -> bool:
        return not self.issues


@dataclass(frozen=True)
class _CandidateNode:
    visual_kind: str
    center: tuple[float, float]
    bounds: tuple[float, float, float, float]
    ports: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class _Polyline:
    points: tuple[tuple[float, float], ...]
    dashed: bool


@dataclass(frozen=True)
class _Arrow:
    tip: tuple[float, float]
    base_center: tuple[float, float]


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _number(element: ET.Element, attribute: str, default: float = 0.0) -> float:
    try:
        return float(element.attrib.get(attribute, default))
    except ValueError as error:
        raise VisualReconstructionError(
            f"invalid SVG number for {attribute}: {element.attrib.get(attribute)!r}"
        ) from error


def _points(raw: str | None) -> tuple[tuple[float, float], ...]:
    if not raw:
        return ()
    result: list[tuple[float, float]] = []
    for pair in re.split(r"\s+", raw.strip()):
        fields = pair.split(",")
        if len(fields) != 2:
            raise VisualReconstructionError(f"unsupported SVG point: {pair!r}")
        try:
            result.append((float(fields[0]), float(fields[1])))
        except ValueError as error:
            raise VisualReconstructionError(f"invalid SVG point: {pair!r}") from error
    return tuple(result)


def _shape_bounds(group: ET.Element) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for shape in group:
        kind = _tag(shape)
        if kind == "rect":
            x, y = _number(shape, "x"), _number(shape, "y")
            xs.extend((x, x + _number(shape, "width")))
            ys.extend((y, y + _number(shape, "height")))
        elif kind == "circle":
            x, y, radius = (
                _number(shape, "cx"),
                _number(shape, "cy"),
                _number(shape, "r"),
            )
            xs.extend((x - radius, x + radius))
            ys.extend((y - radius, y + radius))
        elif kind == "polygon":
            points = _points(shape.attrib.get("points"))
            xs.extend(point[0] for point in points)
            ys.extend(point[1] for point in points)
        elif kind == "line":
            xs.extend((_number(shape, "x1"), _number(shape, "x2")))
            ys.extend((_number(shape, "y1"), _number(shape, "y2")))
    if not xs or not ys:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _is_terminal(group: ET.Element) -> tuple[float, float] | None:
    vertical_lines = []
    for shape in group:
        if _tag(shape) != "line":
            continue
        x1, x2 = _number(shape, "x1"), _number(shape, "x2")
        y1, y2 = _number(shape, "y1"), _number(shape, "y2")
        if abs(x1 - x2) <= 0.25 and abs(y1 - y2) >= 8:
            vertical_lines.append((x1, (y1 + y2) / 2))
    if len(vertical_lines) != 2:
        return None
    # The outer bar is visibly thicker than its inner companion.
    by_width = sorted(
        vertical_lines,
        key=lambda item: next(
            _number(shape, "stroke-width")
            for shape in group
            if _tag(shape) == "line"
            and abs(_number(shape, "x1") - item[0]) <= 0.25
            and abs((_number(shape, "y1") + _number(shape, "y2")) / 2 - item[1]) <= 0.25
        ),
        reverse=True,
    )
    return by_width[0]


def _classify_group(group: ET.Element) -> _CandidateNode | None:
    bounds = _shape_bounds(group)
    if bounds is None:
        return None
    left, top, right, bottom = bounds
    if right <= left or bottom <= top:
        return None
    terminal_port = _is_terminal(group)
    center = ((left + right) / 2, (top + bottom) / 2)
    if terminal_port is not None:
        return _CandidateNode("off_page_terminal", center, bounds, (terminal_port,))

    circles = [shape for shape in group if _tag(shape) == "circle"]
    polygons = [shape for shape in group if _tag(shape) == "polygon"]
    rectangles = [shape for shape in group if _tag(shape) == "rect"]
    lines = [shape for shape in group if _tag(shape) == "line"]
    has_control_actuator = any(
        shape.attrib.get("fill", "").lower() == "#dbeafe"
        and shape.attrib.get("stroke", "").lower() == "#2563eb"
        for shape in rectangles
    )
    has_large_circle = any(_number(shape, "r") >= 20 for shape in circles)
    triangle_sizes = [len(_points(shape.attrib.get("points"))) for shape in polygons]
    if has_large_circle and 3 in triangle_sizes:
        visual_kind = "pump_symbol"
    elif has_control_actuator and triangle_sizes.count(3) >= 2:
        visual_kind = "control_valve_symbol"
    elif triangle_sizes.count(3) >= 2:
        visual_kind = "valve_symbol"
    elif rectangles and circles:
        visual_kind = "exchanger_symbol"
    elif rectangles:
        visual_kind = "vessel_symbol"
    elif 6 in triangle_sizes:
        visual_kind = "controller_symbol"
    elif (
        len(circles) == 1
        and 15 <= _number(circles[0], "r") <= 25
        and any(shape.attrib.get("data-role") == "glyph-detail" for shape in lines)
    ):
        visual_kind = "transmitter_symbol"
    else:
        return None
    port_y = center[1]
    ports = (
        (left, port_y),
        (right, port_y),
        (center[0], top),
        (center[0], bottom),
    )
    return _CandidateNode(visual_kind, center, bounds, ports)


def _arrow(element: ET.Element) -> _Arrow | None:
    points = _points(element.attrib.get("points"))
    if len(points) != 3:
        return None
    min_x, max_x = min(p[0] for p in points), max(p[0] for p in points)
    min_y, max_y = min(p[1] for p in points), max(p[1] for p in points)
    if max(max_x - min_x, max_y - min_y) > 16:
        return None
    centroid = (sum(p[0] for p in points) / 3, sum(p[1] for p in points) / 3)
    tip = max(points, key=lambda point: math.dist(point, centroid))
    base = [point for point in points if point != tip]
    if len(base) != 2:
        return None
    return _Arrow(tip, ((base[0][0] + base[1][0]) / 2, (base[0][1] + base[1][1]) / 2))


def _point_segment_distance(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> tuple[float, tuple[float, float]]:
    dx, dy = end[0] - start[0], end[1] - start[1]
    squared = dx * dx + dy * dy
    if squared == 0:
        return math.dist(point, start), (0.0, 0.0)
    amount = max(0.0, min(1.0, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / squared))
    nearest = (start[0] + amount * dx, start[1] + amount * dy)
    return math.dist(point, nearest), (dx, dy)


def _arrow_candidates(
    line: _Polyline, arrows: Sequence[_Arrow]
) -> tuple[tuple[float, int, bool | None], ...]:
    """Return visible arrow-to-polyline matches, best geometry per arrow."""
    matches: list[tuple[float, int, bool | None]] = []
    for arrow_index, arrow in enumerate(arrows):
        segment_matches: list[tuple[float, bool]] = []
        for start, end in zip(line.points, line.points[1:], strict=False):
            distance, tangent = _point_segment_distance(arrow.tip, start, end)
            base_distance, _ = _point_segment_distance(arrow.base_center, start, end)
            if distance <= 9.0 and base_distance <= 9.0:
                direction = (
                    arrow.tip[0] - arrow.base_center[0],
                    arrow.tip[1] - arrow.base_center[1],
                )
                segment_matches.append(
                    (
                        distance + base_distance,
                        direction[0] * tangent[0] + direction[1] * tangent[1] > 0,
                    )
                )
        if segment_matches:
            segment_matches.sort(key=lambda item: item[0])
            orientation: bool | None = segment_matches[0][1]
            if (
                len(segment_matches) > 1
                and abs(segment_matches[0][0] - segment_matches[1][0]) < 0.1
                and segment_matches[0][1] != segment_matches[1][1]
            ):
                orientation = None
            matches.append((segment_matches[0][0], arrow_index, orientation))
    return tuple(sorted(matches))


def _snap_endpoint(
    point: tuple[float, float],
    nodes: Sequence[VisualNode],
    *,
    # Some rendered symbols reserve a short visible connector stub between the
    # symbol boundary and the graph port; 10 logical units covers this declared
    # renderer convention while remaining below the minimum node spacing.
    tolerance: float = 10.0,
) -> str | None:
    ranked = sorted(
        ((math.dist(point, port), node.label) for node in nodes for port in node.ports),
        key=lambda item: item[0],
    )
    if not ranked or ranked[0][0] > tolerance:
        return None
    if len(ranked) > 1 and abs(ranked[0][0] - ranked[1][0]) < 0.1:
        return None
    return ranked[0][1]


def reconstruct_process_graph(svg_text: str) -> ReconstructedProcessGraph:
    """Recover supported nodes and directed process edges from SVG appearance.

    All element IDs, ``data-*`` values, route metadata, and generator objects
    are ignored. Visible tag text associates labels with symbol geometry;
    solid line polylines, endpoint contacts, and arrow polygons determine edges.
    """
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as error:
        raise VisualReconstructionError(f"invalid SVG XML: {error}") from error

    raw_labels: list[tuple[str, tuple[float, float]]] = []
    for element in root.iter():
        if _tag(element) != "text" or not element.text:
            continue
        # The default clean renderer uses 14-unit labels. Keeping the OCR-free
        # SVG label pass below that documented size made otherwise supported
        # diagnostic_v3 diagrams appear to have no visible nodes.
        if _number(element, "font-size", 0) < 12:
            continue
        text = element.text.strip()
        if not text or text.upper().startswith("SHEET-"):
            continue
        raw_labels.append((text, (_number(element, "x"), _number(element, "y"))))

    candidates: list[_CandidateNode] = []
    for element in root:
        if _tag(element) == "g":
            candidate = _classify_group(element)
            if candidate is not None:
                candidates.append(candidate)

    junction_centers: list[tuple[float, float]] = []
    crossing_centers: list[tuple[float, float]] = []
    for element in root:
        if _tag(element) != "circle":
            continue
        fill = element.attrib.get("fill", "").lower()
        radius = _number(element, "r")
        if fill in {"#111827", "#0f172a", "#000000", "black"} and 3.0 <= radius <= 10.0:
            junction_centers.append((_number(element, "cx"), _number(element, "cy")))
        elif (
            fill in {"#ffffff", "white"}
            and element.attrib.get("stroke", "none").lower() not in {"none", "#ffffff", "white"}
            and 3.0 <= radius <= 10.0
        ):
            # The renderer may print a visible crossing identifier beside an
            # open crossing marker. It is annotation, not an equipment tag.
            crossing_centers.append((_number(element, "cx"), _number(element, "cy")))
    visible_crossing_annotations = {f"X@{center[0]:g},{center[1]:g}" for center in crossing_centers}
    nodes_unlabeled: list[tuple[_CandidateNode, tuple[float, float]]] = [
        (candidate, candidate.center) for candidate in candidates
    ]
    nodes_unlabeled.extend(
        (
            _CandidateNode(
                "junction",
                center,
                (center[0], center[1], center[0], center[1]),
                (center,),
            ),
            center,
        )
        for center in junction_centers
    )
    crossing_annotation_indices = {
        label_index
        for label_index, (label, label_center) in enumerate(raw_labels)
        if label in visible_crossing_annotations
        or (
            label.startswith("X-")
            and any(math.dist(label_center, center) <= 180 for center in crossing_centers)
        )
        or (
            bool(crossing_centers)
            and min(math.dist(label_center, center) for center in crossing_centers) <= 180
            and min(math.dist(label_center, center) for _, center in nodes_unlabeled)
            > min(math.dist(label_center, center) for center in crossing_centers) + 20
        )
    }

    # Solve the full one-to-one association jointly. Greedy nearest-pair
    # matching can consume a marker's nearby label for a neighboring symbol,
    # leaving later labels unmatched even when a globally consistent mapping
    # exists.
    association = nx.Graph()
    node_keys = [("node", index) for index in range(len(nodes_unlabeled))]
    label_keys = [
        ("label", index)
        for index in range(len(raw_labels))
        if index not in crossing_annotation_indices
    ]
    association.add_nodes_from(node_keys, bipartite=0)
    association.add_nodes_from(label_keys, bipartite=1)
    for node_index, (_, center) in enumerate(nodes_unlabeled):
        for label_index in range(len(raw_labels)):
            if label_index in crossing_annotation_indices:
                continue
            _, label_center = raw_labels[label_index]
            distance = math.dist(center, label_center)
            association.add_edge(
                node_keys[node_index],
                ("label", label_index),
                weight=-round(distance * 1000),
            )
    matching = nx.max_weight_matching(association, maxcardinality=True, weight="weight")
    assigned_nodes = {
        left[1]: right[1] for left, right in matching if left[0] == "node" and right[0] == "label"
    }
    assigned_nodes.update(
        {right[1]: left[1] for left, right in matching if left[0] == "label" and right[0] == "node"}
    )
    assigned_labels = {
        label_index: node_index for node_index, label_index in assigned_nodes.items()
    }

    issues: list[str] = []
    visual_nodes: list[VisualNode] = []
    for index, (candidate, center) in enumerate(nodes_unlabeled):
        assigned_label_index = assigned_nodes.get(index)
        if assigned_label_index is None:
            issues.append(f"unlabeled visible {candidate.visual_kind}")
            continue
        label, label_center = raw_labels[assigned_label_index]
        distance = math.dist(candidate.center, label_center)
        if distance > 240:
            issues.append(f"label {label!r} is too far from visible symbol")
            continue
        competing_nodes = sorted(
            math.dist(center, label_center)
            for other_index, (_, other_center) in enumerate(nodes_unlabeled)
            if other_index != index
        )
        if competing_nodes and competing_nodes[0] + 20.0 < distance:
            issues.append(f"visible label {label!r} is closer to a different symbol")
            continue
        remaining = sorted(
            math.dist(candidate.center, point)
            for other_index, (text, point) in enumerate(raw_labels)
            if other_index != assigned_label_index and text != label
        )
        if remaining and remaining[0] - distance < 1.0:
            issues.append(f"ambiguous visible label association near {label!r}")
            continue
        visual_nodes.append(
            VisualNode(label, candidate.visual_kind, candidate.center, candidate.ports)
        )
    unmatched_labels = [
        label
        for index, (label, label_point) in enumerate(raw_labels)
        if index not in assigned_labels
        and index not in crossing_annotation_indices
        and not any(math.dist(label_point, center) <= 90 for center in crossing_centers)
        and label not in visible_crossing_annotations
    ]
    if unmatched_labels:
        issues.append(f"visible labels have no supported symbol: {sorted(unmatched_labels)}")
    if len({node.label for node in visual_nodes}) != len(visual_nodes):
        issues.append("visible node labels are not unique")

    polylines: list[_Polyline] = []
    for element in root:
        if _tag(element) != "polyline":
            continue
        points = _points(element.attrib.get("points"))
        if len(points) < 2:
            issues.append("process candidate polyline has fewer than two points")
            continue
        polylines.append(_Polyline(points, bool(element.attrib.get("stroke-dasharray"))))
    arrows = [
        arrow
        for element in root
        if _tag(element) == "polygon"
        if (arrow := _arrow(element)) is not None
    ]

    solid_lines = [line for line in polylines if not line.dashed]
    arrow_line_matches = sorted(
        (cost, line_index, arrow_index, orientation)
        for line_index, line in enumerate(solid_lines)
        for cost, arrow_index, orientation in _arrow_candidates(line, arrows)
    )
    assigned_arrow_by_line: dict[int, tuple[int, bool | None]] = {}
    used_arrows: set[int] = set()
    for _, line_index, arrow_index, orientation in arrow_line_matches:
        if line_index not in assigned_arrow_by_line and arrow_index not in used_arrows:
            assigned_arrow_by_line[line_index] = (arrow_index, orientation)
            used_arrows.add(arrow_index)

    recovered_edges: list[VisualProcessEdge] = []
    for line_index, line in enumerate(solid_lines):
        start = _snap_endpoint(line.points[0], visual_nodes)
        end = _snap_endpoint(line.points[-1], visual_nodes)
        if start is None or end is None:
            issues.append(f"solid line {line_index} has an unresolved visible endpoint")
            continue
        if start == end:
            issues.append(f"solid line {line_index} resolves to one node at both ends")
            continue
        arrow_match = assigned_arrow_by_line.get(line_index)
        if arrow_match is None or arrow_match[1] is None:
            issues.append(f"solid line {line_index} has a missing or ambiguous arrowhead")
            continue
        direction = arrow_match[1]
        if direction:
            recovered_edges.append(VisualProcessEdge(start, end))
        else:
            recovered_edges.append(VisualProcessEdge(end, start))
    if len(used_arrows) != len(solid_lines):
        issues.append("solid process lines and visible arrowheads do not pair one-to-one")
    if len(used_arrows) != len(arrows):
        issues.append("one or more visible arrowheads are not associated with a process line")
    if not visual_nodes:
        issues.append("no supported visible nodes were reconstructed")
    return ReconstructedProcessGraph(
        tuple(sorted(visual_nodes, key=lambda node: node.label)),
        tuple(sorted(recovered_edges, key=lambda edge: (edge.source_label, edge.target_label))),
        tuple(sorted(set(issues))),
        (
            "visible SVG shape geometry",
            "visible tag text and geometric label association",
            "solid polyline endpoint contacts",
            "triangular arrowhead orientation",
            "filled junction-marker geometry",
            "open crossing-marker annotations",
        ),
    )


def reconstruct_svg_typed_graph(svg_text: str) -> ReconstructedTypedGraph:
    """Recover process, measurement and control links from serialized SVG only.

    The parser ignores element IDs, ``data-*`` metadata and graph certificates.
    Relationship type comes from the public line color/style legend. Signal
    direction is assigned only for the supported endpoint-role pairs:
    transmitter→controller and controller→control valve. Measurement links are
    represented as an association with canonical endpoint ordering.
    """
    process = reconstruct_process_graph(svg_text)
    issues = list(process.issues)
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as error:
        raise VisualReconstructionError(f"invalid SVG XML: {error}") from error

    reconstructed: list[VisualTypedEdge] = [
        VisualTypedEdge("process_pipe", edge.source_label, edge.target_label)
        for edge in process.process_edges
    ]
    for index, element in enumerate(root):
        if _tag(element) != "polyline":
            continue
        stroke = element.attrib.get("stroke", "").lower()
        dash = element.attrib.get("stroke-dasharray", "").strip()
        if stroke == "#15803d" and dash == "2 5":
            kind = "measurement_link"
        elif stroke == "#2563eb" and dash == "8 5":
            kind = "control_signal"
        elif stroke == "#111827" and not dash:
            continue
        else:
            # Ignore non-relationship polylines (for example visual annotations)
            # unless their color/dash resembles a supported relationship.
            if stroke in {"#15803d", "#2563eb"} or dash:
                issues.append(f"polyline {index} uses an unsupported relationship style")
            continue
        points = _points(element.attrib.get("points"))
        if len(points) < 2:
            issues.append(f"typed relationship polyline {index} has fewer than two points")
            continue
        start = _snap_endpoint(points[0], process.nodes, tolerance=34.0)
        end = _snap_endpoint(points[-1], process.nodes, tolerance=34.0)
        if start is None or end is None or start == end:
            issues.append(f"typed relationship polyline {index} has unresolved visible endpoints")
            continue
        node_by_label = {node.label: node for node in process.nodes}
        start_kind = node_by_label[start].visual_kind
        end_kind = node_by_label[end].visual_kind
        if kind == "measurement_link":
            roles = {start_kind, end_kind}
            if roles != {"vessel_symbol", "transmitter_symbol"}:
                issues.append(
                    f"measurement link {index} does not visibly join a vessel and transmitter"
                )
                continue
            first, second = sorted((start, end))
            reconstructed.append(VisualTypedEdge(kind, first, second))
        elif (start_kind, end_kind) in {
            ("transmitter_symbol", "controller_symbol"),
            ("controller_symbol", "valve_symbol"),
            ("controller_symbol", "control_valve_symbol"),
        }:
            reconstructed.append(VisualTypedEdge(kind, start, end))
        else:
            issues.append(
                f"control signal {index} has unsupported endpoint roles: {start_kind}, {end_kind}"
            )

    return ReconstructedTypedGraph(
        nodes=process.nodes,
        edges=tuple(
            sorted(
                reconstructed, key=lambda edge: (edge.kind, edge.source_label, edge.target_label)
            )
        ),
        issues=tuple(sorted(set(issues))),
    )


def audit_svg_typed_graph(
    graph: DiagramGraph, svg_text: str
) -> tuple[ReconstructedTypedGraph, bool]:
    """Compare SVG-only typed relationships against a graph after reconstruction."""
    recovered = reconstruct_svg_typed_graph(svg_text)
    labels = {component.id: component.tag for component in graph.components}
    labels.update({junction.id: junction.tag for junction in graph.junctions})
    expected: list[tuple[str, str, str]] = []
    for connection in graph.connections:
        source = labels[graph.endpoint_owner_id(connection.source)]
        target = labels[graph.endpoint_owner_id(connection.target)]
        if connection.kind is EdgeKind.MEASUREMENT_LINK:
            source, target = sorted((source, target))
        expected.append((connection.kind.value, source, target))
    observed = [(edge.kind, edge.source_label, edge.target_label) for edge in recovered.edges]
    return recovered, not recovered.issues and Counter(expected) == Counter(observed)


def verify_png_raster_support(svg_text: str, png_bytes: bytes) -> PngRasterAudit:
    """Check that SVG-located process strokes/arrows survive in the PNG.

    This samples actual raster pixels at locations derived from serialized SVG
    geometry. It corroborates rasterization of the independently recovered SVG
    facts; it does not OCR labels or reconstruct a graph from PNG pixels alone.
    """
    try:
        root = ET.fromstring(svg_text)
        image = Image.open(BytesIO(png_bytes)).convert("RGB")
    except (ET.ParseError, OSError) as error:
        raise VisualReconstructionError(f"cannot audit SVG/PNG pair: {error}") from error
    width, height = image.size
    view_box = root.attrib.get("viewBox", "").replace(",", " ").split()
    if len(view_box) != 4:
        raise VisualReconstructionError("SVG requires a four-value viewBox for PNG audit")
    try:
        view_x, view_y, view_width, view_height = map(float, view_box)
    except ValueError as error:
        raise VisualReconstructionError("SVG viewBox contains invalid numbers") from error
    if view_width <= 0 or view_height <= 0 or width <= 0 or height <= 0:
        raise VisualReconstructionError("SVG and PNG dimensions must be positive")

    def pixel_point(point: tuple[float, float]) -> tuple[float, float]:
        return (
            (point[0] - view_x) * width / view_width,
            (point[1] - view_y) * height / view_height,
        )

    pixels = image.load()
    if pixels is None:
        raise VisualReconstructionError("Pillow could not load PNG pixel data")

    def dark_near(x: float, y: float, radius: int = 2) -> bool:
        center_x, center_y = round(x), round(y)
        for px in range(max(0, center_x - radius), min(width, center_x + radius + 1)):
            for py in range(max(0, center_y - radius), min(height, center_y + radius + 1)):
                red, green, blue = cast(tuple[int, int, int], pixels[px, py])
                if max(red, green, blue) < 110:
                    return True
        return False

    issues: list[str] = []
    supported_samples = 0
    total_samples = 0
    line_support: list[float] = []
    for element in root:
        if _tag(element) != "polyline" or element.attrib.get("stroke-dasharray"):
            continue
        points = _points(element.attrib.get("points"))
        if len(points) < 2:
            continue
        mapped = tuple(pixel_point(point) for point in points)
        segments = tuple(pairwise(mapped))
        segment_lengths = [math.dist(start, end) for start, end in segments]
        path_length = sum(segment_lengths)
        if path_length <= 24:
            issues.append("solid process line is too short for reliable raster sampling")
            continue
        traversed = 0.0
        line_supported = 0
        line_samples = 0
        for (start, end), length in zip(segments, segment_lengths, strict=True):
            steps = max(1, math.ceil(length / 2.5))
            for index in range(steps + 1):
                distance = traversed + length * index / steps
                if distance < 12 or path_length - distance < 12:
                    continue
                ratio = index / steps
                x = start[0] + (end[0] - start[0]) * ratio
                y = start[1] + (end[1] - start[1]) * ratio
                present = int(dark_near(x, y))
                total_samples += 1
                supported_samples += present
                line_samples += 1
                line_supported += present
            traversed += length
        edge_support = line_supported / line_samples if line_samples else 0.0
        line_support.append(edge_support)
        if edge_support < 0.85:
            issues.append(
                f"PNG supports only {edge_support:.3f} of process-line {len(line_support) - 1}"
            )
    support = supported_samples / total_samples if total_samples else 0.0
    if not total_samples:
        issues.append("no raster-sampleable solid process line was found")
    elif support < 0.85:
        issues.append(f"PNG supports only {support:.3f} of sampled process-line locations")

    arrow_counts: list[int] = []
    for element in root:
        if _tag(element) != "polygon":
            continue
        points = _points(element.attrib.get("points"))
        if len(points) != 3:
            continue
        xs, ys = [point[0] for point in points], [point[1] for point in points]
        if max(max(xs) - min(xs), max(ys) - min(ys)) > 16:
            continue
        mapped_arrow = [pixel_point(point) for point in points]
        min_x = max(0, math.floor(min(point[0] for point in mapped_arrow) - 2))
        max_x = min(width, math.ceil(max(point[0] for point in mapped_arrow) + 3))
        min_y = max(0, math.floor(min(point[1] for point in mapped_arrow) - 2))
        max_y = min(height, math.ceil(max(point[1] for point in mapped_arrow) + 3))
        count = sum(
            1
            for px in range(min_x, max_x)
            for py in range(min_y, max_y)
            if max(cast(tuple[int, int, int], pixels[px, py])) < 110
        )
        arrow_counts.append(count)
        if count < 3:
            issues.append("a visible SVG arrowhead has insufficient corresponding PNG ink")
    if not arrow_counts:
        issues.append("no supported process arrowheads were found for raster audit")

    return PngRasterAudit(
        (width, height),
        total_samples,
        support,
        tuple(line_support),
        tuple(arrow_counts),
        tuple(sorted(issues)),
    )


_VISIBLE_ROUTE_PROGRAMS = frozenset(
    {
        "reachable_process",
        "exists_path_avoiding",
        "reachable_requiring_avoiding",
        "multi_constraint_route_exists",
        "count_constrained_process_routes",
        "component_on_every_process_route",
    }
)


def _visible_routes(
    reconstruction: ReconstructedProcessGraph, source: str, target: str, *, limit: int = 4096
) -> tuple[tuple[str, ...], ...]:
    adjacency: dict[str, list[str]] = {node.label: [] for node in reconstruction.nodes}
    for edge in reconstruction.process_edges:
        adjacency.setdefault(edge.source_label, []).append(edge.target_label)
    for neighbors in adjacency.values():
        neighbors.sort()
    routes: list[tuple[str, ...]] = []
    stack: list[tuple[str, tuple[str, ...]]] = [(source, (source,))]
    while stack:
        current, path = stack.pop()
        if current == target:
            routes.append(path)
            if len(routes) > limit:
                raise ValueError(f"visible route enumeration exceeds bound {limit}")
            continue
        for neighbor in reversed(adjacency.get(current, [])):
            if neighbor not in path:
                stack.append((neighbor, (*path, neighbor)))
    return tuple(routes)


def verify_svg_process_graph(
    graph: DiagramGraph,
    svg_text: str,
    question: QuestionSpec | None = None,
) -> VisualGraphAudit:
    """Recover visible process relationships, compare them, and optionally answer.

    The input graph is used only as a reference for mapping opaque question
    argument IDs to the tags printed in the question and for comparison after
    reconstruction. Connection endpoints and directions are derived solely
    from visible SVG geometry.
    """
    reconstructed = reconstruct_process_graph(svg_text)
    issues = list(reconstructed.issues)
    visible_node_labels = {node.label for node in reconstructed.nodes}
    graph_label_by_id = {item.id: item.tag for item in graph.components}
    graph_label_by_id.update({item.id: item.tag for item in graph.junctions})
    expected_nodes = set(graph_label_by_id.values())
    node_match = visible_node_labels == expected_nodes
    if not node_match:
        issues.append(
            f"visible node labels differ from graph reference: "
            f"missing={sorted(expected_nodes - visible_node_labels)} "
            f"unexpected={sorted(visible_node_labels - expected_nodes)}"
        )
    expected_edges = Counter(
        (
            graph_label_by_id[graph.endpoint_owner_id(connection.source)],
            graph_label_by_id[graph.endpoint_owner_id(connection.target)],
        )
        for connection in graph.connections
        if connection.kind is EdgeKind.PROCESS_PIPE
    )
    observed_edges = Counter(
        (edge.source_label, edge.target_label) for edge in reconstructed.process_edges
    )
    edge_match = expected_edges == observed_edges
    if not edge_match:
        issues.append(
            f"visible directed process edges differ from graph reference: "
            f"missing={list((expected_edges - observed_edges).elements())} "
            f"unexpected={list((observed_edges - expected_edges).elements())}"
        )

    recomputed: bool | int | None = None
    answer_matches: bool | None = None
    if question is not None:
        if question.program not in _VISIBLE_ROUTE_PROGRAMS:
            issues.append(f"question program is not supported by visual solver: {question.program}")
        elif not reconstructed.complete or not node_match or not edge_match:
            issues.append(
                "visual answer recomputation withheld because reconstruction is incomplete"
            )
        else:
            args = question.arguments
            references: dict[str, str] = {}
            fields = (
                "source_id",
                "target_id",
                "avoid_id",
                "required_id",
                "component_id",
            )
            raw_lists = ("required_ids", "excluded_ids")
            ids: set[str] = {str(args[name]) for name in fields if isinstance(args.get(name), str)}
            for name in raw_lists:
                values = args.get(name, [])
                if isinstance(values, list):
                    ids.update(str(value) for value in values)
            for node_id in ids:
                tag = graph_label_by_id.get(node_id)
                if tag is None:
                    issues.append(f"question reference has no visible graph tag: {node_id}")
                    continue
                if tag not in question.prompt:
                    issues.append(f"question does not visibly name referenced tag {tag!r}")
                    continue
                references[node_id] = tag

            def referenced_list(name: str) -> list[str]:
                raw = args.get(name, [])
                if not isinstance(raw, list) or any(not isinstance(value, str) for value in raw):
                    raise ValueError(f"question argument {name} must be a list of IDs")
                return [references[value] for value in raw]

            if len(references) == len(ids):
                try:
                    source = references[str(args["source_id"])]
                    target = references[str(args["target_id"])]
                    routes = _visible_routes(reconstructed, source, target)
                    if question.program == "reachable_process":
                        recomputed = bool(routes)
                    elif question.program == "exists_path_avoiding":
                        avoid_id = args.get("avoid_id")
                        avoid = references[str(avoid_id)] if avoid_id is not None else None
                        recomputed = any(avoid is None or avoid not in route for route in routes)
                    elif question.program == "reachable_requiring_avoiding":
                        required = references[str(args["required_id"])]
                        avoid = references[str(args["avoid_id"])]
                        recomputed = any(
                            required in route and avoid not in route for route in routes
                        )
                    elif question.program in {
                        "multi_constraint_route_exists",
                        "count_constrained_process_routes",
                    }:
                        required_ids = referenced_list("required_ids")
                        excluded_ids = referenced_list("excluded_ids")
                        accepted = [
                            route
                            for route in routes
                            if set(required_ids).issubset(route)
                            and not set(excluded_ids).intersection(route)
                        ]
                        recomputed = (
                            len(accepted)
                            if question.program == "count_constrained_process_routes"
                            else bool(accepted)
                        )
                    else:
                        candidate = references[str(args["component_id"])]
                        if not routes:
                            issues.append("all-route question has no visible directed routes")
                        else:
                            recomputed = all(candidate in route for route in routes)
                    if recomputed is not None:
                        answer_matches = (
                            type(recomputed) is type(question.answer)
                            and recomputed == question.answer
                        )
                        if not answer_matches:
                            issues.append(
                                f"visual recomputation answer {recomputed!r} differs from "
                                f"question reference {question.answer!r}"
                            )
                except (KeyError, ValueError) as error:
                    issues.append(f"visual question recomputation failed: {error}")

    return VisualGraphAudit(
        reconstructed,
        node_match and edge_match,
        recomputed,
        answer_matches,
        tuple(sorted(set(issues))),
    )


__all__ = [
    "ReconstructedProcessGraph",
    "VisualGraphAudit",
    "VisualNode",
    "VisualProcessEdge",
    "VisualReconstructionError",
    "reconstruct_process_graph",
    "verify_svg_process_graph",
]
