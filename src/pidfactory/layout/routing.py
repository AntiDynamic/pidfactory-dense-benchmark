"""Orthogonal routing and geometry-IR construction from a semantic graph.

Routing uses a finite, deterministic candidate search with hard-constraint
scoring, then a bounded A* fallback over a rectilinear visibility grid. A route
that still has conflicts is retained (with diagnostics) so the artifact can be
audited and rejected by the saved-byte quality gate instead of failing silently.
"""

from __future__ import annotations

import heapq
import re
from itertools import pairwise

from pidfactory.domain.schema import Connection, DiagramGraph, EdgeKind, Endpoint
from pidfactory.layout.geometry import (
    CrossingPoint,
    GeometryIR,
    LabelBox,
    Point,
    Rect,
    Segment,
    classify_segment_contact,
    collinear_overlap,
    compute_crossings,
    estimate_text_width,
    segment_rect_overlap_midpoint,
)
from pidfactory.layout.planner import (
    adaptive_canvas_size,
    pattern_waypoints,
    plan_boxes,
    plan_junctions,
)

_PORT_STUB = 26.0
_MIN_PORT_STUB = 4.0
_ROUTE_CLEARANCE = 10.0
_HARD_HIT_TOLERANCE = 2.0
_LABEL_PADDING = 2.0
_OWNER_CONTACT_RADIUS = 18.0
_CROSSING_LABEL_CLEARANCE = 10.0
_CANVAS_MARGIN = 6.0
_MAX_ASTAR_EXPANSIONS = 12_000


def _dedupe(points: list[Point]) -> tuple[Point, ...]:
    result: list[Point] = []
    for point in points:
        if not result or point.distance_to(result[-1]) > 1e-6:
            result.append(point)
    return tuple(result)


def endpoint_point(
    graph: DiagramGraph,
    boxes: dict[str, Rect],
    junction_points: dict[str, Point],
    endpoint: Endpoint,
) -> Point:
    """Resolve an endpoint to its rendered coordinate."""
    if endpoint.kind == "junction":
        if endpoint.id not in junction_points:
            raise ValueError(f"unknown junction endpoint: {endpoint.id}")
        return junction_points[endpoint.id]
    port = graph.port_map().get(endpoint.id)
    if port is None:
        raise ValueError(f"unknown port endpoint: {endpoint.id}")
    if port.component_id not in boxes:
        raise ValueError(f"unknown port owner: {port.component_id}")
    component = graph.component_map()[port.component_id]
    return boxes[port.component_id].port_point(
        port.side, offset=port.offset, orientation=component.orientation
    )


def _outward(graph: DiagramGraph, endpoint: Endpoint) -> Point | None:
    if endpoint.kind == "junction":
        return None
    port = graph.port_map().get(endpoint.id)
    if port is None:
        return None
    vector = {
        "left": Point(-1.0, 0.0),
        "right": Point(1.0, 0.0),
        "top": Point(0.0, -1.0),
        "bottom": Point(0.0, 1.0),
    }[port.side]
    orientation = graph.component_map()[port.component_id].orientation
    if orientation == 90:
        return Point(-vector.y, vector.x)
    if orientation == 180:
        return Point(-vector.x, -vector.y)
    if orientation == 270:
        return Point(vector.y, -vector.x)
    return vector


def _stub_length(
    point: Point,
    outward: Point | None,
    boxes: dict[str, Rect],
    canvas: Rect,
    pair_distance: float,
) -> float:
    """Choose a finite stub that cannot overshoot a port gap or enter a box."""
    if outward is None:
        return 0.0
    cap = min(_PORT_STUB, max(_MIN_PORT_STUB, pair_distance * 0.35))
    free = _PORT_STUB
    if outward.x > 0:
        free = min(free, canvas.x + canvas.width - _CANVAS_MARGIN - point.x)
        for box in boxes.values():
            if box.y < point.y < box.y + box.height and box.x >= point.x - 1e-6:
                free = min(free, box.x - point.x)
    elif outward.x < 0:
        free = min(free, point.x - (canvas.x + _CANVAS_MARGIN))
        for box in boxes.values():
            if box.y < point.y < box.y + box.height and box.x + box.width <= point.x + 1e-6:
                free = min(free, point.x - (box.x + box.width))
    elif outward.y > 0:
        free = min(free, canvas.y + canvas.height - _CANVAS_MARGIN - point.y)
        for box in boxes.values():
            if box.x < point.x < box.x + box.width and box.y >= point.y - 1e-6:
                free = min(free, box.y - point.y)
    elif outward.y < 0:
        free = min(free, point.y - (canvas.y + _CANVAS_MARGIN))
        for box in boxes.values():
            if box.x < point.x < box.x + box.width and box.y + box.height <= point.y + 1e-6:
                free = min(free, point.y - (box.y + box.height))
    if free >= _PORT_STUB:
        return cap
    return min(cap, max(0.0, free - 1.0))


def _anchor(
    point: Point,
    outward: Point | None,
    boxes: dict[str, Rect],
    canvas: Rect,
    pair_distance: float,
) -> Point:
    length = _stub_length(point, outward, boxes, canvas, pair_distance)
    if outward is None or length <= 0.0:
        return point
    return Point(point.x + outward.x * length, point.y + outward.y * length)


def _orthogonal_between(
    start: Point, end: Point, kind: EdgeKind, measurement_horizontal: bool = False
) -> tuple[Point, ...]:
    if abs(start.y - end.y) < 1e-6:
        return _dedupe([start, end])
    if (kind is EdgeKind.MEASUREMENT_LINK or measurement_horizontal) and abs(
        start.x - end.x
    ) > 1e-6:
        middle_y = (start.y + end.y) / 2
        return _dedupe([start, Point(start.x, middle_y), Point(end.x, middle_y), end])
    middle_x = (start.x + end.x) / 2
    return _dedupe([start, Point(middle_x, start.y), Point(middle_x, end.y), end])


def _procedural_train_route(start: Point, end: Point, kind: EdgeKind) -> tuple[Point, ...]:
    """Route the authored lanes and headers without the general candidate search.

    The industrial-scale grammar constrains process edges to aligned train or
    header segments and places instrument edges in reserved row corridors.
    This fast path is intentionally private to that grammar. Saved-artifact
    validation still checks all resulting contacts and labels.
    """
    if abs(start.x - end.x) < 1e-6 or abs(start.y - end.y) < 1e-6:
        return _dedupe([start, end])
    if kind is EdgeKind.CONTROL_SIGNAL:
        return _dedupe([start, Point(end.x, start.y), end])
    middle_x = (start.x + end.x) / 2.0
    return _dedupe([start, Point(middle_x, start.y), Point(middle_x, end.y), end])


def _segments(points: tuple[Point, ...], edge_id: str, kind: EdgeKind) -> tuple[Segment, ...]:
    return tuple(
        Segment(edge_id=edge_id, kind=kind, start=first, end=second)
        for first, second in pairwise(points)
    )


def _segment_hits_box(segment: Segment, box: Rect) -> bool:
    """True when an axis-aligned segment passes through a component interior."""
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    if abs(y0 - y1) < 1e-6:
        return (
            y0 > box.y + 1e-6
            and y0 < box.y + box.height - 1e-6
            and x1 > box.x + 1e-6
            and x0 < box.x + box.width - 1e-6
        )
    if abs(x0 - x1) < 1e-6:
        return (
            x0 > box.x + 1e-6
            and x0 < box.x + box.width - 1e-6
            and y1 > box.y + 1e-6
            and y0 < box.y + box.height - 1e-6
        )
    return False


def _route_issues(
    points: tuple[Point, ...],
    edge_id: str,
    kind: EdgeKind,
    committed: tuple[Segment, ...],
    edge_junctions: dict[str, frozenset[Point]],
    boxes: dict[str, Rect],
    canvas: Rect,
    *,
    forbid_proper_intersections: bool = False,
) -> tuple[str, ...]:
    """Return hard-constraint violation codes for one candidate route."""
    if len(points) < 2:
        return ("invalid_route",)
    segments = _segments(points, edge_id, kind)
    issues: list[str] = []
    if any(not segment.is_axis_aligned for segment in segments):
        issues.append("non_orthogonal")
    if any(
        point.x < _CANVAS_MARGIN
        or point.y < _CANVAS_MARGIN
        or point.x > canvas.width - _CANVAS_MARGIN
        or point.y > canvas.height - _CANVAS_MARGIN
        for point in points
    ):
        issues.append("off_canvas")
    if any(_segment_hits_box(segment, box) for segment in segments for box in boxes.values()):
        issues.append("component_hit")

    for segment in segments:
        for other in committed:
            if collinear_overlap(segment, other):
                issues.append("collinear_overlap")
                continue
            contact = classify_segment_contact(segment, other, tolerance=_HARD_HIT_TOLERANCE)
            if contact is None:
                continue
            if contact.kind == "proper_intersection":
                if forbid_proper_intersections:
                    issues.append("unintended_crossing")
                continue
            shared_junction = any(
                contact.point.distance_to(point) < 1e-6
                for point in (
                    edge_junctions.get(edge_id, frozenset())
                    & edge_junctions.get(other.edge_id, frozenset())
                )
            )
            if shared_junction:
                continue
            if contact.kind == "endpoint_touch":
                issues.append("unauthorized_endpoint_contact")
            elif contact.kind == "endpoint_to_interior_touch":
                issues.append("false_junction")
            elif contact.kind == "near_contact":
                issues.append("near_contact")
    return tuple(sorted(set(issues)))


def _route_score(
    points: tuple[Point, ...],
    segments: tuple[Segment, ...],
    committed: tuple[Segment, ...],
    boxes: dict[str, Rect],
    declared_crossings: int,
) -> int:
    """Rank a candidate by crossings, preserved declarations, length and bends."""
    hits = sum(
        1 for segment in segments for box in boxes.values() if _segment_hits_box(segment, box)
    )
    crossings = len(compute_crossings((*committed, *segments), {}))
    length = sum(first.distance_to(second) for first, second in pairwise(points))
    return (
        1000 * hits
        + 1000 * max(0, declared_crossings - crossings)
        + int(length)
        + 6 * max(0, len(points) - 2)
    )


def _core_candidates(
    start: Point,
    end: Point,
    kind: EdgeKind,
    canvas: Rect,
) -> tuple[tuple[Point, ...], ...]:
    """Generate orthogonal core paths, shortest lane first."""
    candidates: list[tuple[Point, ...]] = [
        _orthogonal_between(start, end, kind),
    ]
    left = canvas.x + _CANVAS_MARGIN + 2.0
    right = canvas.x + canvas.width - _CANVAS_MARGIN - 2.0
    top = canvas.y + _CANVAS_MARGIN + 2.0
    bottom = canvas.y + canvas.height - _CANVAS_MARGIN - 2.0

    def add(points: list[Point]) -> None:
        clean = _dedupe(points)
        if (
            len(clean) >= 2
            and all(left <= point.x <= right and top <= point.y <= bottom for point in clean)
            and clean not in candidates
        ):
            candidates.append(clean)

    add([start, Point(end.x, start.y), end])
    add([start, Point(start.x, end.y), end])
    for distance in (36.0, 60.0, 90.0, 130.0, 180.0, 240.0):
        for sign in (1.0, -1.0):
            lane_y = max(top, min(bottom, start.y + sign * distance))
            add([start, Point(start.x, lane_y), Point(end.x, lane_y), end])
            lane_y = max(top, min(bottom, end.y + sign * distance))
            add([start, Point(start.x, lane_y), Point(end.x, lane_y), end])
            lane_x = max(left, min(right, start.x + sign * distance))
            add([start, Point(lane_x, start.y), Point(lane_x, end.y), end])
            lane_x = max(left, min(right, end.x + sign * distance))
            add([start, Point(lane_x, start.y), Point(lane_x, end.y), end])
    return tuple(candidates[:81])


def _route_candidates(
    start: Point,
    end: Point,
    kind: EdgeKind,
    canvas: Rect,
) -> tuple[tuple[Point, ...], ...]:
    """Backward-compatible name for the deterministic core candidate generator."""
    return _core_candidates(start, end, kind, canvas)


def _waypoint_candidate(
    start: Point,
    end: Point,
    waypoints: tuple[tuple[float, float], ...],
    kind: EdgeKind,
) -> tuple[Point, ...]:
    """Turn reviewed waypoints into an orthogonal core path."""
    core: list[Point] = [start]
    for x_value, y_value in waypoints:
        point = Point(x_value, y_value)
        previous = core[-1]
        if abs(previous.x - point.x) > 1e-6 and abs(previous.y - point.y) > 1e-6:
            if kind is EdgeKind.MEASUREMENT_LINK:
                core.append(Point(point.x, previous.y))
            else:
                core.append(Point(previous.x, point.y))
        core.append(point)
    if abs(core[-1].x - end.x) > 1e-6 and abs(core[-1].y - end.y) > 1e-6:
        core.append(Point(end.x, core[-1].y))
    core.append(end)
    return _dedupe(core)


def _with_stubs(
    core: tuple[Point, ...],
    start: Point,
    end: Point,
    start_anchor: Point,
    end_anchor: Point,
) -> tuple[Point, ...]:
    points = [start, *core]
    if len(points) < 2 or points[1].distance_to(end) > 1e-6:
        points.append(end)
    return _dedupe(points)


def _grid_values(
    start: Point,
    end: Point,
    boxes: dict[str, Rect],
    committed: tuple[Segment, ...],
    canvas: Rect,
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    xs = [start.x, end.x, canvas.x + 20.0, canvas.x + canvas.width - 20.0]
    ys = [start.y, end.y, canvas.y + 20.0, canvas.y + canvas.height - 20.0]
    for box in boxes.values():
        xs.extend(
            (
                box.x - _ROUTE_CLEARANCE,
                box.x + box.width + _ROUTE_CLEARANCE,
                box.center.x,
            )
        )
        ys.extend(
            (
                box.y - _ROUTE_CLEARANCE,
                box.y + box.height + _ROUTE_CLEARANCE,
                box.center.y,
            )
        )
    for segment in committed:
        # Offset tracks let fallback routes pass around an existing endpoint
        # instead of reusing its coordinate and creating an accidental join.
        for value in (segment.start.x, segment.end.x):
            xs.extend((value, value - _ROUTE_CLEARANCE * 1.5, value + _ROUTE_CLEARANCE * 1.5))
        for value in (segment.start.y, segment.end.y):
            ys.extend((value, value - _ROUTE_CLEARANCE * 1.5, value + _ROUTE_CLEARANCE * 1.5))
    x_values = tuple(
        sorted(
            {
                round(value, 3)
                for value in xs
                if canvas.x + _CANVAS_MARGIN <= value <= canvas.x + canvas.width - _CANVAS_MARGIN
            }
        )
    )
    y_values = tuple(
        sorted(
            {
                round(value, 3)
                for value in ys
                if canvas.y + _CANVAS_MARGIN <= value <= canvas.y + canvas.height - _CANVAS_MARGIN
            }
        )
    )
    return x_values, y_values


def _astar_core(
    start: Point,
    end: Point,
    kind: EdgeKind,
    boxes: dict[str, Rect],
    committed: tuple[Segment, ...],
    edge_id: str,
    edge_junctions: dict[str, frozenset[Point]],
    canvas: Rect,
    *,
    forbid_proper_intersections: bool = False,
) -> tuple[tuple[Point, ...] | None, int]:
    """Bounded A* fallback; returns the core path and number of expanded nodes."""
    xs, ys = _grid_values(start, end, boxes, committed, canvas)
    if round(start.x, 3) not in xs or round(start.y, 3) not in ys:
        return None, 0
    if round(end.x, 3) not in xs or round(end.y, 3) not in ys:
        return None, 0
    x_index = {value: index for index, value in enumerate(xs)}
    y_index = {value: index for index, value in enumerate(ys)}
    start_node = (x_index[round(start.x, 3)], y_index[round(start.y, 3)])
    goal_node = (x_index[round(end.x, 3)], y_index[round(end.y, 3)])
    committed_bounds = tuple(
        (
            segment,
            min(segment.start.x, segment.end.x),
            min(segment.start.y, segment.end.y),
            max(segment.start.x, segment.end.x),
            max(segment.start.y, segment.end.y),
        )
        for segment in committed
    )

    def point_of(node: tuple[int, int]) -> Point:
        return Point(xs[node[0]], ys[node[1]])

    def move_intersection_cost(from_node: tuple[int, int], to_node: tuple[int, int]) -> int | None:
        """Return crossing count for a legal move, or ``None`` when blocked."""
        move = Segment("probe", kind, point_of(from_node), point_of(to_node))
        if any(_segment_hits_box(move, box) for box in boxes.values()):
            return None
        intersections = 0
        move_min_x = min(move.start.x, move.end.x) - _HARD_HIT_TOLERANCE
        move_min_y = min(move.start.y, move.end.y) - _HARD_HIT_TOLERANCE
        move_max_x = max(move.start.x, move.end.x) + _HARD_HIT_TOLERANCE
        move_max_y = max(move.start.y, move.end.y) + _HARD_HIT_TOLERANCE
        for other, other_min_x, other_min_y, other_max_x, other_max_y in committed_bounds:
            # Contact classification is needed only when these tolerance-
            # expanded axis-aligned bounds overlap. This avoids constructing
            # a contact record for every distant committed segment per A* ray.
            if (
                other_max_x < move_min_x
                or other_min_x > move_max_x
                or other_max_y < move_min_y
                or other_min_y > move_max_y
            ):
                continue
            if collinear_overlap(move, other):
                return None
            contact = classify_segment_contact(move, other, tolerance=_HARD_HIT_TOLERANCE)
            if contact is None:
                continue
            if contact.kind == "proper_intersection":
                if forbid_proper_intersections:
                    return None
                intersections += 1
                continue
            shared_junction = any(
                contact.point.distance_to(point) < 1e-6
                for point in (
                    edge_junctions.get(edge_id, frozenset())
                    & edge_junctions.get(other.edge_id, frozenset())
                )
            )
            if not shared_junction:
                return None
            intersections += 1
        return intersections

    def heuristic(node: tuple[int, int]) -> float:
        point = point_of(node)
        goal = point_of(goal_node)
        return abs(point.x - goal.x) + abs(point.y - goal.y)

    frontier: list[tuple[float, float, float, int, int, int]] = [
        (heuristic(start_node), heuristic(start_node), 0.0, 0, *start_node)
    ]
    best: dict[tuple[int, int], float] = {start_node: 0.0}
    parents: dict[tuple[int, int], tuple[int, int]] = {}
    expanded = 0
    while frontier and expanded < _MAX_ASTAR_EXPANSIONS:
        _, _, cost, _, x, y = heapq.heappop(frontier)
        node = (x, y)
        if cost > best.get(node, float("inf")):
            continue
        if node == goal_node:
            path: list[Point] = []
            cursor = node
            while cursor != start_node:
                path.append(point_of(cursor))
                cursor = parents[cursor]
            path.append(point_of(start_node))
            path.reverse()
            return _dedupe(path), expanded
        expanded += 1
        directions = (
            ((index, y) for index in range(x - 1, -1, -1)),
            ((index, y) for index in range(x + 1, len(xs))),
            ((x, index) for index in range(y - 1, -1, -1)),
            ((x, index) for index in range(y + 1, len(ys))),
        )
        for ray in directions:
            admitted = 0
            for neighbor in ray:
                intersections = move_intersection_cost(node, neighbor)
                if intersections is None:
                    continue
                new_cost = (
                    cost + point_of(node).distance_to(point_of(neighbor)) + 45 * intersections
                )
                if new_cost < best.get(neighbor, float("inf")):
                    best[neighbor] = new_cost
                    parents[neighbor] = node
                    heuristic_cost = heuristic(neighbor)
                    heapq.heappush(
                        frontier,
                        (
                            new_cost + heuristic_cost,
                            heuristic_cost,
                            new_cost,
                            len(parents),
                            neighbor[0],
                            neighbor[1],
                        ),
                    )
                admitted += 1
                # Keep a second visible lane in reserve so A* can route around
                # a later dead end without expanding every Cartesian grid node.
                if admitted == 2:
                    break
    return None, expanded


def _label_candidates(box: Rect, width: float, height: float, canvas: Rect) -> tuple[Rect, ...]:
    candidates: list[Rect] = []
    maximum_association_distance = 220.0
    for distance in (24.0, 40.0, 58.0, 78.0, 100.0, 130.0, 165.0, 205.0):
        candidates.extend(
            (
                Rect(box.center.x - width / 2, box.y - distance - height, width, height),
                Rect(box.center.x - width / 2, box.y + box.height + distance, width, height),
                Rect(box.x + box.width + distance, box.center.y - height / 2, width, height),
                Rect(box.x - distance - width, box.center.y - height / 2, width, height),
            )
        )
        # Nearby horizontal offsets let labels clear a neighbor at the same
        # vertical level without forcing a large global layout expansion.
        for dx in (-112.0, -80.0, -56.0, -32.0, 32.0, 56.0, 80.0, 112.0):
            candidates.extend(
                (
                    Rect(box.center.x + dx - width / 2, box.y - distance - height, width, height),
                    Rect(
                        box.center.x + dx - width / 2,
                        box.y + box.height + distance,
                        width,
                        height,
                    ),
                )
            )
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        for distance in (58.0, 92.0, 138.0):
            candidates.append(
                Rect(
                    box.center.x + dx * distance - width / 2,
                    box.center.y + dy * distance - height / 2,
                    width,
                    height,
                )
            )
    return tuple(
        rect
        for rect in candidates
        if rect.x >= 4.0
        and rect.y >= 4.0
        and rect.x + rect.width <= canvas.width - 4.0
        and rect.y + rect.height <= canvas.height - 4.0
        and rect.center.distance_to(box.center) <= maximum_association_distance
    )


def _rect_hits_segment(rect: Rect, segment: Segment) -> bool:
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    if abs(y0 - y1) < 1e-6:
        return (
            rect.y - _LABEL_PADDING < y0 < rect.y + rect.height + _LABEL_PADDING
            and x1 > rect.x - _LABEL_PADDING
            and x0 < rect.x + rect.width + _LABEL_PADDING
        )
    if abs(x0 - x1) < 1e-6:
        return (
            rect.x - _LABEL_PADDING < x0 < rect.x + rect.width + _LABEL_PADDING
            and y1 > rect.y - _LABEL_PADDING
            and y0 < rect.y + rect.height + _LABEL_PADDING
        )
    return False


def _owner_anchor_points(
    graph: DiagramGraph,
    owner_id: str,
    junctions: dict[str, Point],
    port_points: dict[str, Point],
) -> tuple[Point, ...]:
    """Points where the owner is allowed to touch its own label."""
    anchors: list[Point] = []
    if owner_id in junctions:
        anchors.append(junctions[owner_id])
    for port in graph.port_map().values():
        if port.component_id == owner_id and port.id in port_points:
            anchors.append(port_points[port.id])
    return tuple(anchors)


def _label_segment_penalty(
    graph: DiagramGraph,
    owner_id: str,
    anchors: tuple[Point, ...],
    rect: Rect,
    segments: tuple[Segment, ...],
) -> int:
    """Count route strokes a label would obscure beyond its own attachment."""
    penalty = 0
    for segment in segments:
        if not _rect_hits_segment(rect, segment):
            continue
        connection = graph.connection_map()[segment.edge_id]
        owners = {
            graph.endpoint_owner_id(connection.source),
            graph.endpoint_owner_id(connection.target),
        }
        if owner_id in owners:
            overlap = segment_rect_overlap_midpoint(rect, segment)
            if overlap is not None and any(
                overlap.distance_to(anchor) <= _OWNER_CONTACT_RADIUS for anchor in anchors
            ):
                continue
        penalty += 1
    return penalty


def _place_labels(
    graph: DiagramGraph,
    boxes: dict[str, Rect],
    junctions: dict[str, Point],
    segments: tuple[Segment, ...],
    crossings: tuple[CrossingPoint, ...],
    port_points: dict[str, Point],
    font_size: int,
    canvas: Rect,
    label_clearance_states: tuple[tuple[DiagramGraph, tuple[Segment, ...]], ...] = (),
    label_clearance_crossings: tuple[CrossingPoint, ...] = (),
) -> tuple[tuple[LabelBox, ...], int, tuple[str, ...]]:
    """Choose deterministic label positions with the fewest hard collisions."""
    placed: list[LabelBox] = []
    retries = 0
    conflicts: list[str] = []
    owners: list[tuple[str, str, Rect]] = []
    for component in graph.components:
        owners.append((component.id, component.tag, boxes[component.id]))
    for junction in graph.junctions:
        point = junctions[junction.id]
        owners.append((junction.id, junction.tag, Rect(point.x - 6.0, point.y - 6.0, 12.0, 12.0)))
    # Neutral marker tags let a question refer to one crossing without
    # exposing its coordinate-derived internal ID. Raw X@... geometry keys
    # remain unlabelled in model-facing drawings.
    for crossing in crossings:
        if re.fullmatch(r"M-\d{4}", crossing.id):
            point = crossing.point
            owners.append(
                (crossing.id, crossing.id, Rect(point.x - 6.0, point.y - 6.0, 12.0, 12.0))
            )
    clearance_crossings = label_clearance_crossings or crossings
    for owner_id, tag, owner_box in sorted(owners, key=lambda item: item[0]):
        width = estimate_text_width(tag, font_size)
        height = 18.0
        candidates = _label_candidates(owner_box, width, height, canvas)
        anchors = _owner_anchor_points(graph, owner_id, junctions, port_points)
        if not candidates:
            conflicts.append(owner_id)
            placed.append(LabelBox(text=tag, rect=owner_box, owner_id=owner_id))
            continue
        best_rect: Rect | None = None
        best_penalty: int | None = None
        for rect in candidates:
            retries += 1
            penalty = 0
            penalty += sum(
                1 for other in placed if rect.overlaps(other.rect, padding=_LABEL_PADDING)
            )
            penalty += sum(
                1
                for component in graph.components
                if component.id != owner_id
                and rect.overlaps(boxes[component.id], padding=_LABEL_PADDING)
            )
            penalty += sum(
                1
                for junction_id, point in junctions.items()
                if junction_id != owner_id
                and rect.overlaps(
                    Rect(point.x - 6.0, point.y - 6.0, 12.0, 12.0), padding=_LABEL_PADDING
                )
            )
            if label_clearance_states:
                penalty += sum(
                    _label_segment_penalty(state_graph, owner_id, anchors, rect, state_segments)
                    for state_graph, state_segments in label_clearance_states
                )
            else:
                penalty += _label_segment_penalty(graph, owner_id, anchors, rect, segments)
            penalty += sum(
                1
                for crossing in clearance_crossings
                if rect.overlaps(
                    Rect(
                        crossing.point.x - _CROSSING_LABEL_CLEARANCE,
                        crossing.point.y - _CROSSING_LABEL_CLEARANCE,
                        2 * _CROSSING_LABEL_CLEARANCE,
                        2 * _CROSSING_LABEL_CLEARANCE,
                    )
                )
            )
            if best_penalty is None or penalty < best_penalty:
                best_penalty = penalty
                best_rect = rect
                if penalty == 0:
                    break
        assert best_rect is not None
        if best_penalty:
            conflicts.append(owner_id)
        placed.append(LabelBox(text=tag, rect=best_rect, owner_id=owner_id))
    return tuple(placed), retries, tuple(sorted(set(conflicts)))


def build_geometry(
    graph: DiagramGraph,
    *,
    svg_width: int,
    svg_height: int,
    font_size: int,
    layout_key: str = "base",
    label_clearance_states: tuple[tuple[DiagramGraph, tuple[Segment, ...]], ...] = (),
    label_clearance_crossings: tuple[CrossingPoint, ...] = (),
) -> GeometryIR:
    """Build the complete geometry IR for one graph and layout variant."""
    svg_width, svg_height = adaptive_canvas_size(
        graph, canvas_width=svg_width, canvas_height=svg_height
    )
    canvas = Rect(0.0, 0.0, float(svg_width), float(svg_height))
    boxes = plan_boxes(
        graph,
        canvas_width=float(svg_width),
        canvas_height=float(svg_height),
        layout_key=layout_key,
    )
    junctions = plan_junctions(
        graph,
        canvas_height=float(svg_height),
        layout_key=layout_key,
    )
    waypoints = pattern_waypoints(
        graph,
        canvas_height=float(svg_height),
        layout_key=layout_key,
    )

    diagnostics: dict[str, object] = {
        "stale_waypoints_discarded": [],
        "astar_fallbacks": [],
        "hard_conflict_edges": [],
        "hint_rejections": [],
        "candidate_rejections": 0,
        "candidate_evaluations": 0,
        "astar_expansions": 0,
        "label_retries": 0,
        "label_conflicts": [],
    }

    routes: dict[str, tuple[Point, ...]] = {}
    segments: list[Segment] = []
    port_points: dict[str, Point] = {}
    for port in graph.port_map().values():
        port_points[port.id] = endpoint_point(
            graph, boxes, junctions, Endpoint(kind="port", id=port.id)
        )

    raw_declared = graph.metadata.get("crossing_ids", [])
    raw_intent = graph.metadata.get("intended_crossing_count")
    declared_crossings = (
        raw_intent
        if isinstance(raw_intent, int) and raw_intent >= 0
        else (
            len([item for item in raw_declared if isinstance(item, str)])
            if isinstance(raw_declared, list)
            else 0
        )
    )

    edge_junctions = {
        connection.id: frozenset(
            junctions[endpoint.id]
            for endpoint in (connection.source, connection.target)
            if endpoint.kind == "junction" and endpoint.id in junctions
        )
        for connection in graph.connections
    }

    def route_priority(connection: Connection) -> tuple[float, str]:
        # Short local connections have fewer routing choices. Lay them first so
        # long shared-junction branches must route around the already reserved
        # local geometry instead of consuming its only clear approach corridor.
        source = endpoint_point(graph, boxes, junctions, connection.source)
        target = endpoint_point(graph, boxes, junctions, connection.target)
        return source.distance_to(target), connection.id

    for connection in sorted(graph.connections, key=route_priority):
        start = endpoint_point(graph, boxes, junctions, connection.source)
        end = endpoint_point(graph, boxes, junctions, connection.target)
        pair_distance = start.distance_to(end)
        start_anchor = _anchor(
            start, _outward(graph, connection.source), boxes, canvas, pair_distance
        )
        end_anchor = _anchor(end, _outward(graph, connection.target), boxes, canvas, pair_distance)
        layout_engine = graph.metadata.get("layout_engine")
        if layout_engine in {
            "procedural_train_header_v1",
            "industrial_region_network_v1",
            "industrial_region_network_v2",
            "industrial_region_network_v3",
            "industrial_region_network_v4",
        }:
            custom = waypoints.get(connection.id)
            if custom and layout_engine in {
                "industrial_region_network_v1",
                "industrial_region_network_v2",
                "industrial_region_network_v3",
                "industrial_region_network_v4",
            }:
                core = _waypoint_candidate(start_anchor, end_anchor, custom, connection.kind)
                points = _with_stubs(core, start, end, start_anchor, end_anchor)
            else:
                points = _procedural_train_route(start, end, connection.kind)
            routes[connection.id] = points
            segments.extend(_segments(points, connection.id, connection.kind))
            continue
        committed = tuple(segments)
        candidates: list[tuple[Point, ...]] = []
        layout_profile = graph.metadata.get("layout_engine")
        forbid_proper_intersections = layout_profile in {
            "functional_regions_v1",
            "industrial_mesh_experiment_v1",
            "staggered_regional_mesh_v2",
        }
        if layout_profile == "dense_hybrid_mesh_v1":
            # The hybrid deliberately contains long-range routes; a geometric
            # crossing is allowed only as an unconnected crossing marker. The
            # graph still owns all connectivity and endpoint contacts remain fatal.
            forbid_proper_intersections = False
        if layout_profile == "industrial_mesh_force_experiment_v1":
            # The force-layout experiment supplies topology-derived positions. Crossings
            # are allowed here and independently reconciled into explicit
            # markers; endpoint contacts and collinear merges remain fatal.
            forbid_proper_intersections = False

        custom = waypoints.get(connection.id)
        if custom:
            core = _waypoint_candidate(start_anchor, end_anchor, custom, connection.kind)
            hinted = _with_stubs(core, start, end, start_anchor, end_anchor)
            hint_issues = _route_issues(
                hinted,
                connection.id,
                connection.kind,
                committed,
                edge_junctions,
                boxes,
                canvas,
                forbid_proper_intersections=forbid_proper_intersections,
            )
            if not hint_issues:
                candidates.append(hinted)
            else:
                stale = diagnostics["stale_waypoints_discarded"]
                assert isinstance(stale, list)
                stale.append(connection.id)
                if layout_profile in {
                    "industrial_mesh_experiment_v1",
                    "staggered_regional_mesh_v2",
                    "dense_hybrid_mesh_v1",
                }:
                    details = diagnostics["hint_rejections"]
                    assert isinstance(details, list)
                    details.append({"edge_id": connection.id, "issues": hint_issues})
        # The mesh experiment authors explicit orthogonal routes for every
        # process edge. Once such a route passes the same obstacle and
        # intersection checks as all other candidates, avoid scoring hundreds
        # of redundant alternatives. A rejected hint still uses the existing
        # bounded candidate/A* fallback below.
        mesh_hint_accepted = layout_profile in {
            "industrial_mesh_experiment_v1",
            "staggered_regional_mesh_v2",
            "dense_hybrid_mesh_v1",
        } and bool(candidates)
        core_candidates = (
            []
            if mesh_hint_accepted
            else _core_candidates(start_anchor, end_anchor, connection.kind, canvas)
        )
        # Region-composed profiles already assign equipment and header lanes.
        # Keep local process edges cheap, while giving long signal routes the
        # full bounded lane set before invoking the more expensive A* search.
        if (
            graph.metadata.get("layout_engine") == "functional_regions_v1"
            and connection.kind is not EdgeKind.CONTROL_SIGNAL
        ):
            core_candidates = core_candidates[:16]
        elif graph.metadata.get("layout_engine") == "industrial_mesh_force_experiment_v1":
            core_candidates = core_candidates[:12]
        for core in core_candidates:
            candidates.append(_with_stubs(core, start, end, start_anchor, end_anchor))

        evaluated = diagnostics["candidate_evaluations"]
        assert isinstance(evaluated, int)
        diagnostics["candidate_evaluations"] = evaluated + len(candidates)
        scored: list[tuple[int, int, tuple[str, ...], tuple[Point, ...]]] = []
        for index, candidate in enumerate(candidates):
            issues = _route_issues(
                candidate,
                connection.id,
                connection.kind,
                committed,
                edge_junctions,
                boxes,
                canvas,
                forbid_proper_intersections=forbid_proper_intersections,
            )
            score = _route_score(
                candidate,
                _segments(candidate, connection.id, connection.kind),
                committed,
                boxes,
                declared_crossings,
            )
            scored.append((len(issues), score, issues, candidate))
            if index == 0 and issues:
                rejected = diagnostics["candidate_rejections"]
                assert isinstance(rejected, int)
                diagnostics["candidate_rejections"] = rejected + 1
        scored.sort(key=lambda item: (item[0], item[1], candidates.index(item[3])))
        best_issues = scored[0][0]
        if best_issues and layout_profile != "industrial_mesh_force_experiment_v1":
            fallback, expansions = _astar_core(
                start_anchor,
                end_anchor,
                connection.kind,
                boxes,
                committed,
                connection.id,
                edge_junctions,
                canvas,
                forbid_proper_intersections=forbid_proper_intersections,
            )
        else:
            fallback, expansions = None, 0
        total_expansions = diagnostics["astar_expansions"]
        assert isinstance(total_expansions, int)
        diagnostics["astar_expansions"] = total_expansions + expansions
        if fallback is not None:
            fallback_route = _with_stubs(fallback, start, end, start_anchor, end_anchor)
            fallback_issues = _route_issues(
                fallback_route,
                connection.id,
                connection.kind,
                committed,
                edge_junctions,
                boxes,
                canvas,
                forbid_proper_intersections=forbid_proper_intersections,
            )
            if len(fallback_issues) < best_issues:
                points = fallback_route
                best_issues = len(fallback_issues)
                fallbacks = diagnostics["astar_fallbacks"]
                assert isinstance(fallbacks, list)
                fallbacks.append(connection.id)
            else:
                points = scored[0][3]
        else:
            points = scored[0][3]
        if best_issues:
            conflicts = diagnostics["hard_conflict_edges"]
            assert isinstance(conflicts, list)
            conflicts.append(connection.id)
        routes[connection.id] = points
        segments.extend(_segments(points, connection.id, connection.kind))

    raw_crossings = compute_crossings(tuple(segments), junctions)
    declared = graph.metadata.get("crossing_ids", [])
    declared_ids = (
        [item for item in declared if isinstance(item, str)] if isinstance(declared, list) else []
    )
    crossings = tuple(
        CrossingPoint(
            id=declared_ids[index] if index < len(declared_ids) else crossing.id,
            point=crossing.point,
            edge_ids=crossing.edge_ids,
        )
        for index, crossing in enumerate(raw_crossings)
    )
    labels, label_retries, label_conflicts = _place_labels(
        graph,
        boxes,
        junctions,
        tuple(segments),
        crossings,
        port_points,
        font_size,
        canvas,
        label_clearance_states,
        label_clearance_crossings,
    )
    diagnostics["label_retries"] = label_retries
    diagnostics["label_conflicts"] = list(label_conflicts)
    evaluations_total = diagnostics["candidate_evaluations"]
    expansions_total = diagnostics["astar_expansions"]
    assert isinstance(evaluations_total, int) and isinstance(expansions_total, int)
    diagnostics["routing_work_units"] = evaluations_total + expansions_total

    return GeometryIR(
        canvas=canvas,
        component_boxes=boxes,
        junction_points=junctions,
        port_points=port_points,
        routes=routes,
        segments=tuple(segments),
        labels=labels,
        crossings=crossings,
        diagnostics=diagnostics,
    )


def reconcile_crossing_declarations(
    graph: DiagramGraph,
    geometry: GeometryIR,
) -> tuple[DiagramGraph, str]:
    """Declare exactly the non-junction crossings that the layout actually draws."""
    raw = graph.metadata.get("crossing_ids", [])
    declared = [item for item in raw if isinstance(item, str)] if isinstance(raw, list) else []
    actual = [crossing.id for crossing in geometry.crossings]
    if actual == declared:
        return graph, "unchanged"
    status = "crossings_removed" if len(actual) < len(declared) else "crossings_added"
    updated = graph.model_copy(update={"metadata": {**graph.metadata, "crossing_ids": actual}})
    return updated, status


__all__ = [
    "build_geometry",
    "endpoint_point",
    "reconcile_crossing_declarations",
]
