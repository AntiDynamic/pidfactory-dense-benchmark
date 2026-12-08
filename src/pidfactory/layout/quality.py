"""Auditable visual-quality classification for generated P&ID drawings.

This module turns the *saved SVG bytes*, the saved graph and the saved geometry
IR into typed, located violations. It is deliberately independent of the
renderer: a mutation that changes bytes without changing intent is still found.
Raw contacts/intersections are reported separately from classified illegal
collisions so authorized port contacts and declared crossings are auditable but
never silently counted as failures.

This is a deterministic geometry check, not a substitute for human perception.
"""

from __future__ import annotations

from enum import StrEnum
from itertools import pairwise
from typing import Any
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict

from pidfactory.domain.schema import ComponentType, DiagramGraph, EdgeKind, Endpoint
from pidfactory.domain.symbol_legend import EDGE_STYLE
from pidfactory.layout.framing import ViewBox, compute_content_view_box
from pidfactory.layout.geometry import (
    GeometryIR,
    Point,
    Rect,
    Segment,
    SegmentContact,
    classify_segment_contact,
    collinear_overlap,
    compute_crossings,
    estimate_text_width,
    segment_rect_overlap_midpoint,
)

FATAL_VISUAL_CODES: frozenset[str] = frozenset(
    {
        "unrelated_pipe_through_component",
        "wrong_attachment_or_port_side",
        "own_component_penetration",
        "label_label_collision",
        "label_glyph_collision",
        "label_pipe_occlusion",
        "junction_occluded",
        "crossing_occluded",
        "false_junction",
        "unrelated_edge_contact",
        "undeclared_crossing",
        "illegal_collinear_overlap",
        "signal_process_ambiguity",
        "canvas_clipping",
        "insufficient_pixel_legibility",
        "svg_route_mismatch",
        "svg_marker_missing",
        "svg_marker_position_mismatch",
        "component_glyph_missing",
        "component_box_mismatch",
        "port_anchor_mismatch",
        "svg_label_text_mismatch",
        "svg_label_position_mismatch",
        "visible_terminal_missing",
        "visible_terminal_discontinuity",
        "visible_terminal_extra_stub",
    }
)

_POINT_TOLERANCE = 0.75
_OVERLAP_TOLERANCE = 2.0
_LABEL_PADDING = 2.0
_OWNER_CONTACT_RADIUS = 18.0
_CROSSING_LABEL_CLEARANCE = 10.0
_MIN_LABEL_PIXEL_HEIGHT = 12.0
_CANVAS_MARGIN = 4.0
_JUNCTION_RADIUS = 6.0


class ViolationSeverity(StrEnum):
    FATAL = "fatal"
    WARNING = "warning"
    INFO = "info"


class VisualViolation(BaseModel):
    """One classified, locatable visual-quality finding or exemption."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    severity: ViolationSeverity
    detail: str = ""
    edge_id: str = ""
    component_id: str = ""
    label_id: str = ""
    other_id: str = ""
    bounding_boxes: tuple[tuple[float, float, float, float], ...] = ()
    segments: tuple[tuple[float, float, float, float], ...] = ()
    clearance: float = 0.0
    exemption_reason: str = ""
    rendered_svg: str = ""
    pixel_location: tuple[float, float] = (0.0, 0.0)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class VisualQualityReport(BaseModel):
    """Per-image quality record; ``ok`` is true only without fatal violations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    diagram_id: str
    rendered_svg: str
    svg_width: float
    svg_height: float
    png_width: int
    png_height: int
    pixel_scale_x: float
    pixel_scale_y: float
    render_profile: str
    raw_segment_pair_intersections: int
    raw_box_segment_contacts: int
    classified_fatal_count: int
    classified_warning_count: int
    authorized_port_contacts: int
    declared_crossings: int
    violations: tuple[VisualViolation, ...] = ()
    exemptions: tuple[VisualViolation, ...] = ()

    @property
    def ok(self) -> bool:
        return self.classified_fatal_count == 0

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class _ParsedSvg(BaseModel):
    model_config = ConfigDict(frozen=True)

    routes: dict[str, tuple[Point, ...]] = {}
    glyph_boxes: dict[str, Rect] = {}
    ports: dict[str, Point] = {}
    junctions: dict[str, Point] = {}
    crossings: dict[str, Point] = {}
    labels: dict[str, tuple[str, Rect]] = {}
    terminal_anchors: dict[str, Point] = {}
    terminal_bars: dict[str, dict[str, tuple[float, float, float]]] = {}
    terminal_bar_counts: dict[str, int] = {}


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _float(value: str | None) -> float | None:
    try:
        return float(value or "")
    except ValueError:
        return None


def _points(element: ElementTree.Element) -> tuple[Point, ...]:
    result: list[Point] = []
    for pair in element.get("points", "").split():
        x_text, _, y_text = pair.partition(",")
        x_value, y_value = _float(x_text), _float(y_text)
        if x_value is None or y_value is None:
            return ()
        result.append(Point(x_value, y_value))
    return tuple(result)


def _attr_point(element: ElementTree.Element, x_name: str, y_name: str) -> Point | None:
    x_value, y_value = _float(element.get(x_name)), _float(element.get(y_name))
    if x_value is None or y_value is None:
        return None
    return Point(x_value, y_value)


def _box_from_text(value: str | None) -> Rect | None:
    parts = [_float(item) for item in (value or "").split(",")]
    if len(parts) != 4 or any(item is None for item in parts):
        return None
    return Rect(parts[0], parts[1], parts[2], parts[3])  # type: ignore[arg-type]


def _pair_from_text(value: str | None) -> Point | None:
    parts = [_float(item) for item in (value or "").split(",")]
    if len(parts) != 2 or any(item is None for item in parts):
        return None
    return Point(parts[0], parts[1])  # type: ignore[arg-type]


def _segments_of_route(
    points: tuple[Point, ...], edge_id: str, kind: EdgeKind
) -> tuple[Segment, ...]:
    return tuple(
        Segment(edge_id=edge_id, kind=kind, start=first, end=second)
        for first, second in pairwise(points)
    )


def _segment_box(segment: Segment) -> tuple[float, float, float, float]:
    return (segment.start.x, segment.start.y, segment.end.x, segment.end.y)


def _box_tuple(rect: Rect) -> tuple[float, float, float, float]:
    return (rect.x, rect.y, rect.width, rect.height)


def _penetration_length(segment: Segment, box: Rect, *, margin: float = 0.0) -> float:
    """Length of an axis-aligned segment strictly inside an inset component box."""
    left, top = box.x + margin, box.y + margin
    right, bottom = box.x + box.width - margin, box.y + box.height - margin
    if right <= left or bottom <= top:
        return 0.0
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    if abs(y0 - y1) < 1e-6:
        if not top + 1e-6 < y0 < bottom - 1e-6:
            return 0.0
        return max(0.0, min(x1, right) - max(x0, left))
    if abs(x0 - x1) < 1e-6:
        if not left + 1e-6 < x0 < right - 1e-6:
            return 0.0
        return max(0.0, min(y1, bottom) - max(y0, top))
    return 0.0


def _rect_hits_segment(rect: Rect, segment: Segment, padding: float) -> bool:
    left, top = rect.x - padding, rect.y - padding
    right, bottom = rect.x + rect.width + padding, rect.y + rect.height + padding
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    if abs(y0 - y1) < 1e-6:
        return top < y0 < bottom and x1 > left and x0 < right
    if abs(x0 - x1) < 1e-6:
        return left < x0 < right and y1 > top and y0 < bottom
    return False


def _point_on_segment_interior(point: Point, segment: Segment, tolerance: float) -> bool:
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    if x1 - x0 < 1e-6 and y1 - y0 < 1e-6:
        return False
    if x1 - x0 > 2 * tolerance and not x0 + tolerance < point.x < x1 - tolerance:
        return False
    if y1 - y0 > 2 * tolerance and not y0 + tolerance < point.y < y1 - tolerance:
        return False
    if abs(y0 - y1) < 1e-6:
        return abs(point.y - y0) <= tolerance and x0 + tolerance < point.x < x1 - tolerance
    if abs(x0 - x1) < 1e-6:
        return abs(point.x - x0) <= tolerance and y0 + tolerance < point.y < y1 - tolerance
    return False


def _outward_direction(graph: DiagramGraph, endpoint: Endpoint) -> Point | None:
    if endpoint.kind == "junction":
        return None
    port = graph.port_map().get(endpoint.id)
    if port is None:
        return None
    return {
        "left": Point(-1.0, 0.0),
        "right": Point(1.0, 0.0),
        "top": Point(0.0, -1.0),
        "bottom": Point(0.0, 1.0),
    }[port.side]


def _leaves_port_correctly(outward: Point | None, vector: Point) -> bool:
    """True when *vector* is a nonzero move along the declared port normal."""
    if outward is None:
        return True
    dot = outward.x * vector.x + outward.y * vector.y
    cross = abs(outward.x * vector.y - outward.y * vector.x)
    return dot > _POINT_TOLERANCE and cross <= _POINT_TOLERANCE * abs(vector.x + vector.y)


def _saved_view_box(
    svg_text: str, geometry: GeometryIR, *, png_width: int, png_height: int
) -> ViewBox:
    """Read the persisted viewBox so pixel checks use the delivered raster scale."""
    try:
        root = ElementTree.fromstring(svg_text)
        parts = (root.get("viewBox") or "").replace(",", " ").split()
        values = tuple(float(part) for part in parts)
        if len(values) == 4 and values[2] > 0 and values[3] > 0:
            return ViewBox(*values)
    except (ElementTree.ParseError, ValueError):
        pass
    return compute_content_view_box(geometry, png_width=png_width, png_height=png_height)


def _parse_svg_geometry(
    svg_text: str, graph: DiagramGraph, geometry: GeometryIR, font_size: int
) -> _ParsedSvg:
    """Read the actual vector objects from saved SVG bytes."""
    try:
        root = ElementTree.fromstring(svg_text)
    except ElementTree.ParseError:
        return _ParsedSvg()

    routes: dict[str, tuple[Point, ...]] = {}
    glyph_boxes: dict[str, Rect] = {}
    ports: dict[str, Point] = {}
    junctions: dict[str, Point] = {}
    crossings: dict[str, Point] = {}
    labels: dict[str, tuple[str, Rect]] = {}
    terminal_anchors: dict[str, Point] = {}
    terminal_bars: dict[str, dict[str, tuple[float, float, float]]] = {}
    terminal_bar_counts: dict[str, int] = {}
    known_labels = {label.owner_id: label for label in geometry.labels}

    for element in root.iter():
        role = element.get("data-role")
        name = _local_name(element.tag)
        if role == "edge" and name == "polyline":
            edge_id = element.get("data-id", "")
            points = _points(element)
            if edge_id and points:
                routes[edge_id] = points
        elif role == "glyph" and name == "g":
            box = _box_from_text(element.get("data-box"))
            component_id = element.get("data-id", "")
            if component_id and box is not None:
                glyph_boxes[component_id] = box
            anchor = _pair_from_text(element.get("data-terminal-anchor"))
            if component_id and anchor is not None:
                terminal_anchors[component_id] = anchor
        elif role == "terminal-bar" and name == "line":
            component_id = element.get("data-id", "")
            if component_id:
                terminal_bar_counts[component_id] = terminal_bar_counts.get(component_id, 0) + 1
            kind = element.get("data-terminal-kind", "")
            x_value = _float(element.get("x1"))
            y1_value = _float(element.get("y1"))
            y2_value = _float(element.get("y2"))
            if (
                component_id
                and kind in {"outer", "inner"}
                and x_value is not None
                and y1_value is not None
                and y2_value is not None
            ):
                terminal_bars.setdefault(component_id, {})[kind] = (
                    x_value,
                    y1_value,
                    y2_value,
                )
        elif role == "port" and name == "circle":
            point = _attr_point(element, "cx", "cy")
            port_id = element.get("data-id", "")
            if port_id and point is not None:
                ports[port_id] = point
        elif role == "junction" and name == "circle":
            point = _attr_point(element, "cx", "cy")
            junction_id = element.get("data-id", "")
            if junction_id and point is not None:
                junctions[junction_id] = point
        elif role == "crossing" and name in {"circle", "line"}:
            point = _attr_point(element, "cx", "cy")
            crossing_id = element.get("data-id", "")
            if crossing_id and point is not None:
                crossings.setdefault(crossing_id, point)
        elif role == "label" and name == "text":
            owner = element.get("data-id", "")
            anchor = _attr_point(element, "x", "y")
            template = known_labels.get(owner)
            if owner and anchor is not None and template is not None:
                text = element.text or ""
                width = estimate_text_width(text, font_size)
                height = template.rect.height
                labels[owner] = (
                    text,
                    Rect(
                        anchor.x - width / 2.0,
                        anchor.y - height + 3.0,
                        width,
                        height,
                    ),
                )
    del graph
    return _ParsedSvg(
        routes=routes,
        glyph_boxes=glyph_boxes,
        ports=ports,
        junctions=junctions,
        crossings=crossings,
        labels=labels,
        terminal_anchors=terminal_anchors,
        terminal_bars=terminal_bars,
        terminal_bar_counts=terminal_bar_counts,
    )


def _violation(
    code: str,
    detail: str,
    *,
    scale_x: float,
    scale_y: float,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
    svg_ref: str,
    edge_id: str = "",
    component_id: str = "",
    label_id: str = "",
    other_id: str = "",
    boxes: tuple[tuple[float, float, float, float], ...] = (),
    segments: tuple[tuple[float, float, float, float], ...] = (),
    clearance: float = 0.0,
    point: Point | None = None,
) -> VisualViolation:
    location = (
        point
        if point is not None
        else (Point(boxes[0][0], boxes[0][1]) if boxes else Point(0.0, 0.0))
    )
    return VisualViolation(
        code=code,
        severity=ViolationSeverity.FATAL,
        detail=detail,
        edge_id=edge_id,
        component_id=component_id,
        label_id=label_id,
        other_id=other_id,
        bounding_boxes=boxes,
        segments=segments,
        clearance=clearance,
        rendered_svg=svg_ref,
        pixel_location=((location.x - origin_x) * scale_x, (location.y - origin_y) * scale_y),
    )


def _exemption(
    code: str,
    reason: str,
    detail: str,
    *,
    scale_x: float,
    scale_y: float,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
    svg_ref: str,
    edge_id: str = "",
    component_id: str = "",
    point: Point,
) -> VisualViolation:
    return VisualViolation(
        code=code,
        severity=ViolationSeverity.INFO,
        detail=detail,
        edge_id=edge_id,
        component_id=component_id,
        exemption_reason=reason,
        rendered_svg=svg_ref,
        pixel_location=((point.x - origin_x) * scale_x, (point.y - origin_y) * scale_y),
    )


def endpoint_point(graph: DiagramGraph, geometry: GeometryIR, endpoint: Endpoint) -> Point | None:
    """Resolve an endpoint from persisted geometry without importing the router."""
    if endpoint.kind == "junction":
        return geometry.junction_points.get(endpoint.id)
    port = graph.port_map().get(endpoint.id)
    if port is None or port.component_id not in geometry.component_boxes:
        return None
    component = graph.component_map()[port.component_id]
    return geometry.component_boxes[port.component_id].port_point(
        port.side, offset=port.offset, orientation=component.orientation
    )


def _shared_graph_endpoint_contact(
    graph: DiagramGraph,
    geometry: GeometryIR,
    first_id: str,
    second_id: str,
    point: Point,
    tolerance: float,
) -> bool:
    """Allow contact only where both semantic edges share the same endpoint."""
    connections = graph.connection_map()
    first, second = connections.get(first_id), connections.get(second_id)
    if first is None or second is None:
        return False
    for first_endpoint in (first.source, first.target):
        for second_endpoint in (second.source, second.target):
            if (
                first_endpoint.kind == second_endpoint.kind
                and first_endpoint.id == second_endpoint.id
            ):
                expected = endpoint_point(graph, geometry, first_endpoint)
                if expected is not None and point.distance_to(expected) <= tolerance:
                    return True
    return False


def _declared_crossing_contact(
    graph: DiagramGraph,
    geometry: GeometryIR,
    parsed: _ParsedSvg,
    first: Segment,
    second: Segment,
    contact: SegmentContact,
    tolerance: float,
) -> bool:
    """Allow marked process crossings and visibly distinct typed-line crossings."""
    if contact.kind != "proper_intersection":
        return False
    if first.kind is not second.kind:
        first_style = EDGE_STYLE[first.kind]
        second_style = EDGE_STYLE[second.kind]
        styles_are_distinct = (first_style["stroke"], first_style["dasharray"]) != (
            second_style["stroke"],
            second_style["dasharray"],
        )
        connections = graph.connection_map()
        first_connection = connections.get(first.edge_id)
        second_connection = connections.get(second.edge_id)
        if first_connection is None or second_connection is None:
            return False
        first_endpoints = {
            (first_connection.source.kind, first_connection.source.id),
            (first_connection.target.kind, first_connection.target.id),
        }
        second_endpoints = {
            (second_connection.source.kind, second_connection.source.id),
            (second_connection.target.kind, second_connection.target.id),
        }
        return styles_are_distinct and not first_endpoints.intersection(second_endpoints)
    if first.kind is not EdgeKind.PROCESS_PIPE:
        return False
    raw = graph.metadata.get("crossing_ids", [])
    declared = (
        {value for value in raw if isinstance(value, str)} if isinstance(raw, list) else set()
    )
    pair = frozenset((first.edge_id, second.edge_id))
    for crossing in geometry.crossings:
        marker = parsed.crossings.get(crossing.id)
        if (
            crossing.id in declared
            and frozenset(crossing.edge_ids) == pair
            and crossing.point.distance_to(contact.point) <= tolerance
            and marker is not None
            and marker.distance_to(contact.point) <= tolerance
        ):
            return True
    return False


def _label_owner_anchors(
    graph: DiagramGraph, geometry: GeometryIR, owner_id: str
) -> tuple[Point, ...]:
    anchors: list[Point] = []
    if owner_id in geometry.junction_points:
        anchors.append(geometry.junction_points[owner_id])
    for port in graph.port_map().values():
        if port.component_id == owner_id and port.id in geometry.port_points:
            anchors.append(geometry.port_points[port.id])
    return tuple(anchors)


def audit_svg_geometry(
    svg_text: str,
    graph: DiagramGraph,
    geometry: GeometryIR,
    *,
    diagram_id: str,
    svg_ref: str,
    png_width: int,
    png_height: int,
    font_size: int,
    render_profile: str,
) -> VisualQualityReport:
    """Classify visual violations in the saved SVG against the saved graph."""
    frame = _saved_view_box(svg_text, geometry, png_width=png_width, png_height=png_height)
    scale_x = png_width / frame.width
    scale_y = png_height / frame.height
    parsed = _parse_svg_geometry(svg_text, graph, geometry, font_size)
    violations: list[VisualViolation] = []
    exemptions: list[VisualViolation] = []
    segments: list[Segment] = []
    connection_map = graph.connection_map()

    def add(code: str, detail: str, **kwargs: Any) -> None:
        violations.append(
            _violation(
                code,
                detail,
                scale_x=scale_x,
                scale_y=scale_y,
                origin_x=frame.x,
                origin_y=frame.y,
                svg_ref=svg_ref,
                **kwargs,
            )
        )

    def exempt(code: str, reason: str, detail: str, point: Point, **kwargs: Any) -> None:
        exemptions.append(
            _exemption(
                code,
                reason,
                detail,
                scale_x=scale_x,
                scale_y=scale_y,
                origin_x=frame.x,
                origin_y=frame.y,
                svg_ref=svg_ref,
                point=point,
                **kwargs,
            )
        )

    # 1. Saved routes must be exactly the declared geometry.
    for connection in sorted(graph.connections, key=lambda item: item.id):
        expected = tuple(geometry.routes.get(connection.id, ()))
        actual = parsed.routes.get(connection.id)
        if actual is None:
            add("svg_route_mismatch", "edge polyline missing", edge_id=connection.id)
            continue
        if len(actual) != len(expected) or any(
            first.distance_to(second) > _POINT_TOLERANCE
            for first, second in zip(expected, actual, strict=False)
        ):
            add(
                "svg_route_mismatch",
                "edge polyline differs from saved geometry",
                edge_id=connection.id,
            )
        segments.extend(_segments_of_route(actual, connection.id, connection.kind))

    # 2. Endpoints, port normals and equipment interiors.
    for connection in sorted(graph.connections, key=lambda item: item.id):
        points = parsed.routes.get(connection.id, ())
        if len(points) < 2:
            continue
        source, target = connection.source, connection.target
        expected_source = endpoint_point(graph, geometry, source)
        expected_target = endpoint_point(graph, geometry, target)
        if expected_source is None or expected_target is None:
            add(
                "wrong_attachment_or_port_side",
                "endpoint cannot be resolved from saved graph",
                edge_id=connection.id,
            )
            continue
        if (
            points[0].distance_to(expected_source) > _POINT_TOLERANCE
            or points[-1].distance_to(expected_target) > _POINT_TOLERANCE
        ):
            add(
                "wrong_attachment_or_port_side",
                "drawn endpoint is not the declared anchor",
                edge_id=connection.id,
                point=points[0],
            )
        if not _leaves_port_correctly(
            _outward_direction(graph, source),
            Point(points[1].x - points[0].x, points[1].y - points[0].y),
        ):
            add(
                "wrong_attachment_or_port_side",
                "source pipe does not leave through the declared port normal",
                edge_id=connection.id,
                point=points[0],
            )
        if not _leaves_port_correctly(
            _outward_direction(graph, target),
            Point(points[-2].x - points[-1].x, points[-2].y - points[-1].y),
        ):
            add(
                "wrong_attachment_or_port_side",
                "target pipe does not enter through the declared port normal",
                edge_id=connection.id,
                point=points[-1],
            )

        owner_ids = {graph.endpoint_owner_id(source), graph.endpoint_owner_id(target)}
        for endpoint, point in ((source, points[0]), (target, points[-1])):
            owner = graph.endpoint_owner_id(endpoint)
            if endpoint.kind == "port" and owner in geometry.component_boxes:
                exempt(
                    "authorized_port_contact",
                    "authorized_port_endpoint_contact",
                    f"{connection.id} terminates on declared port {endpoint.id}",
                    point,
                    edge_id=connection.id,
                    component_id=owner,
                )
        for segment in _segments_of_route(points, connection.id, connection.kind):
            for component in graph.components:
                penetration = _penetration_length(segment, geometry.component_boxes[component.id])
                if penetration <= _OVERLAP_TOLERANCE:
                    continue
                if component.id in owner_ids:
                    add(
                        "own_component_penetration",
                        f"pipe travels {penetration:g} units inside endpoint equipment",
                        edge_id=connection.id,
                        component_id=component.id,
                        boxes=(_box_tuple(geometry.component_boxes[component.id]),),
                        segments=(_segment_box(segment),),
                        clearance=penetration,
                    )
                else:
                    add(
                        "unrelated_pipe_through_component",
                        f"pipe travels {penetration:g} units inside unrelated equipment",
                        edge_id=connection.id,
                        component_id=component.id,
                        boxes=(_box_tuple(geometry.component_boxes[component.id]),),
                        segments=(_segment_box(segment),),
                        clearance=penetration,
                    )

    # Contacts are classified from the polylines parsed out of the exact SVG
    # bytes. A point that happens to coincide with some junction elsewhere in
    # the drawing is not an exemption: both edges must name the same endpoint.
    edge_contact_keys: set[tuple[str, str, str, int, int]] = set()
    for index, first in enumerate(segments):
        first_width = float(str(EDGE_STYLE[first.kind]["width"]))
        for second in segments[index + 1 :]:
            if first.edge_id == second.edge_id:
                continue
            second_width = float(str(EDGE_STYLE[second.kind]["width"]))
            tolerance = (first_width + second_width) / 2.0 + _POINT_TOLERANCE
            contact = classify_segment_contact(first, second, tolerance=tolerance)
            if contact is None or contact.kind == "collinear_overlap":
                continue
            edge_pair = tuple(sorted((first.edge_id, second.edge_id)))
            contact_key = (
                edge_pair[0],
                edge_pair[1],
                contact.kind,
                round(contact.point.x * 1000),
                round(contact.point.y * 1000),
            )
            edge_contact_keys.add(contact_key)
            if contact.kind == "endpoint_touch" and _shared_graph_endpoint_contact(
                graph,
                geometry,
                first.edge_id,
                second.edge_id,
                contact.point,
                tolerance,
            ):
                continue
            if _declared_crossing_contact(
                graph, geometry, parsed, first, second, contact, tolerance
            ):
                continue
            add(
                "unrelated_edge_contact",
                f"{first.edge_id} and {second.edge_id} have an unauthorized "
                f"{contact.kind.replace('_', ' ')} in saved SVG geometry",
                edge_id=first.edge_id,
                other_id=second.edge_id,
                segments=(_segment_box(first), _segment_box(second)),
                clearance=contact.distance,
                point=contact.point,
            )

    raw_box_contacts = sum(
        1
        for segment in segments
        for box in geometry.component_boxes.values()
        if _penetration_length(segment, box) > 0
    )

    # 3. Saved symbols, anchors and markers must match the saved geometry.
    for component in graph.components:
        rendered_box = parsed.glyph_boxes.get(component.id)
        expected_box = geometry.component_boxes.get(component.id)
        if rendered_box is None:
            add(
                "component_glyph_missing",
                f"glyph {component.tag} is absent from saved SVG",
                component_id=component.id,
            )
        elif expected_box is not None and any(
            abs(left - right) > _POINT_TOLERANCE
            for left, right in zip(_box_tuple(rendered_box), _box_tuple(expected_box), strict=True)
        ):
            add(
                "component_box_mismatch",
                f"rendered glyph box differs from geometry for {component.tag}",
                component_id=component.id,
                boxes=(_box_tuple(expected_box), _box_tuple(rendered_box)),
            )
    # 3b. Visible terminal bars must coincide with the declared process port.
    # Invisible anchors and data-box values alone cannot prove that a viewer sees
    # a continuous line; this reads the actual stroked terminal-bar elements.
    for component in graph.components:
        if component.type not in {ComponentType.INLET, ComponentType.OUTLET}:
            continue
        ports = [item for item in graph.port_map().values() if item.component_id == component.id]
        if len(ports) != 1 or component.id not in geometry.component_boxes:
            add(
                "visible_terminal_missing",
                f"terminal {component.tag} has no unique declared process port",
                component_id=component.id,
            )
            continue
        port = ports[0]
        expected_side = port.side
        expected_anchor = geometry.component_boxes[component.id].port_point(
            port.side, offset=port.offset, orientation=component.orientation
        )
        rendered_anchor = parsed.terminal_anchors.get(component.id)
        bars = parsed.terminal_bars.get(component.id, {})
        if rendered_anchor is None or set(bars) != {"outer", "inner"}:
            add(
                "visible_terminal_missing",
                f"terminal {component.tag} is missing its visible double-bar glyph",
                component_id=component.id,
                point=expected_anchor,
            )
            continue
        if parsed.terminal_bar_counts.get(component.id, 0) > 2:
            add(
                "visible_terminal_extra_stub",
                f"terminal {component.tag} has extra visible bar strokes",
                component_id=component.id,
                point=expected_anchor,
            )
        outer_x, outer_top, outer_bottom = bars["outer"]
        inner_x, inner_top, inner_bottom = bars["inner"]
        discontinuity = (
            port.side != expected_side
            or rendered_anchor.distance_to(expected_anchor) > _POINT_TOLERANCE
            or abs(outer_x - expected_anchor.x) > _POINT_TOLERANCE
            or not outer_top - _POINT_TOLERANCE
            <= expected_anchor.y
            <= outer_bottom + _POINT_TOLERANCE
            or not abs(outer_top - inner_top) <= _POINT_TOLERANCE
            or not abs(outer_bottom - inner_bottom) <= _POINT_TOLERANCE
            or (inner_x >= outer_x if expected_side == "right" else inner_x <= outer_x)
        )
        if discontinuity:
            add(
                "visible_terminal_discontinuity",
                f"visible boundary bar of {component.tag} does not meet process port",
                component_id=component.id,
                other_id=port.id,
                segments=(
                    (
                        outer_x,
                        expected_anchor.y,
                        expected_anchor.x,
                        expected_anchor.y,
                    ),
                ),
                clearance=abs(outer_x - expected_anchor.x),
                point=expected_anchor,
            )
        else:
            exempt(
                "visible_terminal_contact",
                "visible_bar_meets_declared_port",
                f"double bar of {component.tag} meets port {port.id} at the outer bar",
                expected_anchor,
                component_id=component.id,
            )

    for port in graph.port_map().values():
        rendered_port = parsed.ports.get(port.id)
        expected_port = geometry.port_points.get(port.id)
        if (
            rendered_port is None
            or expected_port is None
            or rendered_port.distance_to(expected_port) > _POINT_TOLERANCE
        ):
            add(
                "port_anchor_mismatch",
                f"port anchor {port.id} missing or displaced",
                other_id=port.id,
                point=expected_port or Point(0.0, 0.0),
            )
    for junction_id, expected_junction in geometry.junction_points.items():
        rendered_junction = parsed.junctions.get(junction_id)
        if rendered_junction is None:
            add("svg_marker_missing", f"junction marker {junction_id} absent", other_id=junction_id)
        elif rendered_junction.distance_to(expected_junction) > _POINT_TOLERANCE:
            add(
                "svg_marker_position_mismatch",
                f"junction marker {junction_id} is displaced",
                other_id=junction_id,
                point=expected_junction,
            )

    # 4. Labels: text, placement, and freedom from occlusion.
    label_values = tuple(
        (owner, text, rect)
        for owner, (text, rect) in sorted(parsed.labels.items())
        if owner in {label.owner_id for label in geometry.labels}
    )
    expected_labels = {label.owner_id: label for label in geometry.labels}
    for owner, expected_label in sorted(expected_labels.items()):
        if owner not in parsed.labels:
            add(
                "svg_label_text_mismatch",
                f"saved label for {expected_label.text!r} is absent",
                label_id=owner,
                boxes=(_box_tuple(expected_label.rect),),
            )
    for owner, text, rect in label_values:
        expected_label = expected_labels[owner]
        if text != expected_label.text:
            add(
                "svg_label_text_mismatch",
                f"saved label {text!r} differs from graph tag {expected_label.text!r}",
                label_id=owner,
                boxes=(_box_tuple(rect),),
            )
        if any(
            abs(left - right) > _POINT_TOLERANCE
            for left, right in zip(_box_tuple(rect), _box_tuple(expected_label.rect), strict=True)
        ):
            add(
                "svg_label_position_mismatch",
                f"label {expected_label.text} is not at its declared position",
                label_id=owner,
                boxes=(_box_tuple(expected_label.rect), _box_tuple(rect)),
            )
    for index, (owner, text, rect) in enumerate(label_values):
        for other_owner, other_text, other_rect in label_values[index + 1 :]:
            if rect.overlaps(other_rect, padding=_LABEL_PADDING):
                add(
                    "label_label_collision",
                    f"{text} overlaps {other_text}",
                    label_id=owner,
                    other_id=other_owner,
                    boxes=(_box_tuple(rect), _box_tuple(other_rect)),
                )
        for component in graph.components:
            if component.id == owner:
                continue
            if rect.overlaps(geometry.component_boxes[component.id], padding=_LABEL_PADDING):
                add(
                    "label_glyph_collision",
                    f"{text} overlays {component.tag}",
                    label_id=owner,
                    component_id=component.id,
                    boxes=(_box_tuple(rect), _box_tuple(geometry.component_boxes[component.id])),
                )
        owner_anchors = _label_owner_anchors(graph, geometry, owner)
        for segment in segments:
            segment_connection = connection_map.get(segment.edge_id)
            if segment_connection is not None and owner in {
                graph.endpoint_owner_id(segment_connection.source),
                graph.endpoint_owner_id(segment_connection.target),
            }:
                overlap = segment_rect_overlap_midpoint(rect, segment)
                if overlap is not None and any(
                    overlap.distance_to(anchor) <= _OWNER_CONTACT_RADIUS for anchor in owner_anchors
                ):
                    continue
            if _rect_hits_segment(rect, segment, _LABEL_PADDING):
                add(
                    "label_pipe_occlusion",
                    f"{text} is crossed by {segment.edge_id}",
                    label_id=owner,
                    edge_id=segment.edge_id,
                    boxes=(_box_tuple(rect),),
                    segments=(_segment_box(segment),),
                )
        for junction_id, point in geometry.junction_points.items():
            dot = Rect(
                point.x - _JUNCTION_RADIUS,
                point.y - _JUNCTION_RADIUS,
                2 * _JUNCTION_RADIUS,
                2 * _JUNCTION_RADIUS,
            )
            if rect.overlaps(dot, padding=_LABEL_PADDING):
                add(
                    "junction_occluded",
                    f"{text} covers junction {junction_id}",
                    label_id=owner,
                    other_id=junction_id,
                    boxes=(_box_tuple(rect), _box_tuple(dot)),
                )
        for crossing_id, point in parsed.crossings.items():
            marker = Rect(
                point.x - _CROSSING_LABEL_CLEARANCE,
                point.y - _CROSSING_LABEL_CLEARANCE,
                2 * _CROSSING_LABEL_CLEARANCE,
                2 * _CROSSING_LABEL_CLEARANCE,
            )
            if rect.overlaps(marker, padding=_LABEL_PADDING):
                add(
                    "crossing_occluded",
                    f"{text} obscures crossing marker {crossing_id}",
                    label_id=owner,
                    other_id=crossing_id,
                    boxes=(_box_tuple(rect), _box_tuple(marker)),
                )
        if (
            rect.x < _CANVAS_MARGIN
            or rect.y < _CANVAS_MARGIN
            or rect.x + rect.width > geometry.canvas.width - _CANVAS_MARGIN
            or rect.y + rect.height > geometry.canvas.height - _CANVAS_MARGIN
        ):
            add(
                "canvas_clipping",
                f"{text} leaves the raster-safe frame",
                label_id=owner,
                boxes=(_box_tuple(rect),),
            )
        if rect.height * scale_y < _MIN_LABEL_PIXEL_HEIGHT:
            add(
                "insufficient_pixel_legibility",
                f"{text} is below {_MIN_LABEL_PIXEL_HEIGHT:g}px at output scale",
                label_id=owner,
                boxes=(_box_tuple(rect),),
                clearance=rect.height * scale_y,
            )

    # 5. Crossings require both a rendered neutral marker and a graph declaration.
    crossings = compute_crossings(tuple(segments), geometry.junction_points)
    raw_intersections = len(edge_contact_keys)
    declared_raw = graph.metadata.get("crossing_ids", [])
    declared_ids = (
        {item for item in declared_raw if isinstance(item, str)}
        if isinstance(declared_raw, list)
        else set()
    )
    matched_marker_ids: set[str] = set()
    available_markers = dict(parsed.crossings)
    for crossing in crossings:
        marker_id, marker_point = min(
            available_markers.items(),
            key=lambda item: item[1].distance_to(crossing.point),
            default=("", None),
        )
        if marker_point is None or marker_point.distance_to(crossing.point) > _POINT_TOLERANCE:
            add(
                "undeclared_crossing",
                f"unmarked non-connected crossing at {crossing.point}",
                edge_id=",".join(crossing.edge_ids),
                point=crossing.point,
            )
            continue
        matched_marker_ids.add(marker_id)
        available_markers.pop(marker_id, None)
        if marker_id not in declared_ids:
            add(
                "undeclared_crossing",
                f"crossing marker {marker_id} is not declared in graph metadata",
                edge_id=",".join(crossing.edge_ids),
                point=crossing.point,
            )
            continue
        exempt(
            "declared_nonjunction_crossing",
            "declared_crossing_convention_with_rendered_marker",
            f"declared crossing {marker_id} is drawn as not connected",
            crossing.point,
            edge_id=",".join(crossing.edge_ids),
        )
    for crossing_id, point in parsed.crossings.items():
        if crossing_id not in matched_marker_ids:
            add(
                "undeclared_crossing",
                f"crossing marker {crossing_id} has no drawn crossing",
                other_id=crossing_id,
                point=point,
            )

    # 6. Endpoint-on-segment contacts and collinear merges are false joins.
    junction_points = tuple(geometry.junction_points.values())
    for touch_segment in segments:
        for touch_point in (touch_segment.start, touch_segment.end):
            if any(touch_point.distance_to(junction) < 1e-6 for junction in junction_points):
                continue
            for candidate_segment in segments:
                if candidate_segment.edge_id == touch_segment.edge_id:
                    continue
                if _point_on_segment_interior(touch_point, candidate_segment, _POINT_TOLERANCE):
                    add(
                        "false_junction",
                        f"{touch_segment.edge_id} endpoint touches "
                        f"{candidate_segment.edge_id} without a junction",
                        edge_id=touch_segment.edge_id,
                        other_id=candidate_segment.edge_id,
                        point=touch_point,
                    )
    for index, first in enumerate(segments):
        for second in segments[index + 1 :]:
            if first.edge_id == second.edge_id:
                continue
            if collinear_overlap(first, second):
                add(
                    "illegal_collinear_overlap",
                    f"{first.edge_id} visually merges with {second.edge_id}",
                    edge_id=first.edge_id,
                    other_id=second.edge_id,
                    segments=(_segment_box(first), _segment_box(second)),
                )

    # 7. Declared line kinds must remain distinguishable in the saved bytes.
    expected_styles = {
        kind: (str(EDGE_STYLE[kind]["stroke"]), str(EDGE_STYLE[kind]["dasharray"]))
        for kind in EdgeKind
    }
    if len(set(expected_styles.values())) != len(expected_styles):
        add("signal_process_ambiguity", "configured line styles are not unique")
    try:
        root = ElementTree.fromstring(svg_text)
    except ElementTree.ParseError:
        root = None
    if root is not None:
        for element in root.iter():
            if element.get("data-role") != "edge":
                continue
            styled_connection = connection_map.get(element.get("data-id", ""))
            if styled_connection is None:
                continue
            actual_style = (element.get("stroke", ""), element.get("stroke-dasharray", ""))
            if actual_style != expected_styles[styled_connection.kind]:
                add(
                    "signal_process_ambiguity",
                    f"{styled_connection.id} line style does not match its declared kind",
                    edge_id=styled_connection.id,
                )

    fatal = [item for item in violations if item.severity is ViolationSeverity.FATAL]
    warnings = [item for item in violations if item.severity is ViolationSeverity.WARNING]
    return VisualQualityReport(
        diagram_id=diagram_id,
        rendered_svg=svg_ref,
        svg_width=geometry.canvas.width,
        svg_height=geometry.canvas.height,
        png_width=png_width,
        png_height=png_height,
        pixel_scale_x=scale_x,
        pixel_scale_y=scale_y,
        render_profile=render_profile,
        raw_segment_pair_intersections=raw_intersections,
        raw_box_segment_contacts=raw_box_contacts,
        classified_fatal_count=len(fatal),
        classified_warning_count=len(warnings),
        authorized_port_contacts=sum(
            1 for item in exemptions if item.code == "authorized_port_contact"
        ),
        declared_crossings=sum(
            1 for item in exemptions if item.code == "declared_nonjunction_crossing"
        ),
        violations=tuple(violations),
        exemptions=tuple(exemptions),
    )


__all__ = [
    "FATAL_VISUAL_CODES",
    "ViolationSeverity",
    "VisualQualityReport",
    "VisualViolation",
    "audit_svg_geometry",
    "endpoint_point",
]
