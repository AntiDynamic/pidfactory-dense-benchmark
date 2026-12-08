"""Topology-aware placement and obstacle-aware routing invariants."""

from __future__ import annotations

from pidfactory.domain.grammar import choose_rewrite_steps, compose_graph_detailed
from pidfactory.domain.patterns import LEGACY_PATTERNS
from pidfactory.domain.schema import EdgeKind, PatternId
from pidfactory.layout.geometry import (
    Point,
    Rect,
    Segment,
    classify_segment_contact,
    collinear_overlap,
)
from pidfactory.layout.routing import (
    _route_candidates,
    _route_issues,
    _route_score,
    _segment_hits_box,
    _segments,
    build_geometry,
    reconcile_crossing_declarations,
)
from pidfactory.pipeline import prepare_graph_geometry


def test_segment_contact_classifier_preserves_endpoint_and_overlap_classes() -> None:
    def horizontal(x0: float, x1: float, y: float) -> Segment:
        return Segment("a", EdgeKind.PROCESS_PIPE, Point(x0, y), Point(x1, y))

    def vertical(x: float, y0: float, y1: float) -> Segment:
        return Segment("b", EdgeKind.PROCESS_PIPE, Point(x, y0), Point(x, y1))

    proper = classify_segment_contact(horizontal(0, 10, 5), vertical(5, 0, 10))
    assert proper is not None and proper.kind == "proper_intersection"
    assert (
        classify_segment_contact(horizontal(0, 5, 5), vertical(5, 5, 10)).kind == "endpoint_touch"
    )
    assert (
        classify_segment_contact(horizontal(0, 10, 5), vertical(5, 5, 10)).kind
        == "endpoint_to_interior_touch"
    )
    assert (
        classify_segment_contact(horizontal(0, 10, 5), horizontal(5, 15, 5)).kind
        == "collinear_overlap"
    )
    near = classify_segment_contact(horizontal(0, 10, 0), horizontal(0, 10, 2), tolerance=3.0)
    assert near is not None and near.kind == "near_contact" and near.distance == 2.0
    assert (
        classify_segment_contact(horizontal(0, 10, 0), vertical(15, 0, 10), tolerance=3.0) is None
    )


def test_router_rejects_extra_endpoint_contact_between_unrelated_edges() -> None:
    point = Point(20.0, 20.0)
    candidate = (Point(10.0, 20.0), point)
    committed = (Segment("edge-b", EdgeKind.PROCESS_PIPE, point, Point(20.0, 30.0)),)
    canvas = Rect(0.0, 0.0, 100.0, 100.0)

    issues = _route_issues(
        candidate,
        "edge-a",
        EdgeKind.PROCESS_PIPE,
        committed,
        {"edge-a": frozenset(), "edge-b": frozenset()},
        {},
        canvas,
    )
    assert "unauthorized_endpoint_contact" in issues

    authorized = _route_issues(
        candidate,
        "edge-a",
        EdgeKind.PROCESS_PIPE,
        committed,
        {"edge-a": frozenset({point}), "edge-b": frozenset({point})},
        {},
        canvas,
    )
    assert "unauthorized_endpoint_contact" not in authorized


def test_router_can_forbid_unmarked_crossings_for_regional_profiles() -> None:
    candidate = (Point(10.0, 20.0), Point(30.0, 20.0))
    committed = (Segment("edge-b", EdgeKind.CONTROL_SIGNAL, Point(20.0, 10.0), Point(20.0, 30.0)),)
    common = (
        candidate,
        "edge-a",
        EdgeKind.PROCESS_PIPE,
        committed,
        {"edge-a": frozenset(), "edge-b": frozenset()},
        {},
        Rect(0.0, 0.0, 100.0, 100.0),
    )
    assert "unintended_crossing" not in _route_issues(*common)
    assert "unintended_crossing" in _route_issues(*common, forbid_proper_intersections=True)


def test_rewritten_layouts_have_no_component_overlaps() -> None:
    for pattern in LEGACY_PATTERNS:
        for attempt in range(4):
            graph = compose_graph_detailed(
                pattern, seed=42, attempt_index=attempt, rewrite_steps=3
            ).graph
            geometry = build_geometry(graph, svg_width=1200, svg_height=750, font_size=14)
            boxes = list(geometry.component_boxes.values())
            for index, first in enumerate(boxes):
                for second in boxes[index + 1 :]:
                    assert not first.overlaps(second, padding=1.0), (pattern, attempt)


def test_composition_canvas_expands_instead_of_clamping_hinted_outlet() -> None:
    graph = compose_graph_detailed(
        PatternId.NESTED_NETWORK,
        seed=31012,
        attempt_index=0,
        rewrite_steps=0,
        grammar_profile="diagnostic_v3",
    ).graph
    geometry = build_geometry(graph, svg_width=2000, svg_height=1400, font_size=16)
    outlet = next(component for component in graph.components if component.type.value == "outlet")
    hints = graph.metadata["layout_hints"]
    expected_x = hints[outlet.id][0]
    assert geometry.canvas.width > 2500
    minimum_aspect_height = geometry.canvas.width * 1400 / 2000 * 1.02
    assert geometry.canvas.height >= minimum_aspect_height
    assert geometry.component_boxes[outlet.id].center.x == expected_x
    y_coordinates = [box.center.y for box in geometry.component_boxes.values()]
    y_coordinates.extend(point.y for point in geometry.junction_points.values())
    target_center = (geometry.canvas.height - 150) / 2
    assert abs((min(y_coordinates) + max(y_coordinates)) / 2 - target_center) < 100


def test_adaptive_stubs_avoid_short_gaps_and_neighbour_boxes() -> None:
    """Regression for stub overshoot and junction fan-out lane reuse."""
    for pattern, attempt in ((PatternId.TRANSFER, 5), (PatternId.MEASUREMENT_CONTROL, 3)):
        steps = choose_rewrite_steps(42, attempt, 1, 3)
        graph = compose_graph_detailed(
            pattern, seed=42, attempt_index=attempt, rewrite_steps=steps
        ).graph
        geometry = build_geometry(graph, svg_width=1200, svg_height=750, font_size=14)
        for segment in geometry.segments:
            for box in geometry.component_boxes.values():
                assert not _segment_hits_box(segment, box), (pattern, segment.edge_id)
        for index, first in enumerate(geometry.segments):
            for second in geometry.segments[index + 1 :]:
                if first.edge_id == second.edge_id:
                    continue
                assert not collinear_overlap(first, second), (
                    pattern,
                    first.edge_id,
                    second.edge_id,
                )


def test_route_score_prefers_lane_that_avoids_component() -> None:
    start, end = Point(150.0, 300.0), Point(750.0, 300.0)
    blocker = Rect(400.0, 255.0, 100.0, 90.0)
    canvas = Rect(0.0, 0.0, 900.0, 600.0)
    candidates = _route_candidates(start, end, EdgeKind.PROCESS_PIPE, canvas)
    assert candidates
    scored = [
        (
            _route_score(
                candidate,
                _segments(candidate, "L001", EdgeKind.PROCESS_PIPE),
                (),
                {"B1": blocker},
                0,
            ),
            index,
            candidate,
        )
        for index, candidate in enumerate(candidates)
    ]
    _, _, best = min(scored, key=lambda item: (item[0], item[1]))
    assert all(
        not _segment_hits_box(segment, blocker)
        for segment in _segments(best, "L001", EdgeKind.PROCESS_PIPE)
    )


def test_crossing_reconciliation_adds_and_removes_markers() -> None:
    graph = compose_graph_detailed(
        PatternId.TRANSFER, seed=42, attempt_index=0, rewrite_steps=2
    ).graph
    geometry = build_geometry(graph, svg_width=1200, svg_height=750, font_size=14)
    updated, status = reconcile_crossing_declarations(graph, geometry)
    assert status == "unchanged"
    assert updated is graph

    forged = graph.model_copy(
        update={"metadata": {**graph.metadata, "crossing_ids": ["X-STALE-1", "X-STALE-2"]}}
    )
    repaired, status = reconcile_crossing_declarations(forged, geometry)
    assert status == "crossings_removed"
    assert repaired.metadata["crossing_ids"] == [item.id for item in geometry.crossings]


def test_prepare_and_render_are_geometry_stable() -> None:
    graph = compose_graph_detailed(
        PatternId.CROSSING, seed=42, attempt_index=0, rewrite_steps=2
    ).graph
    prepared, status = prepare_graph_geometry(graph, svg_width=1200, svg_height=750, font_size=14)
    assert status in {"unchanged", "crossings_added", "crossings_removed"}
    first = build_geometry(prepared, svg_width=1200, svg_height=750, font_size=14)
    second = build_geometry(prepared, svg_width=1200, svg_height=750, font_size=14)
    assert first.routes == second.routes
    assert [item.id for item in first.crossings] == prepared.metadata["crossing_ids"]
