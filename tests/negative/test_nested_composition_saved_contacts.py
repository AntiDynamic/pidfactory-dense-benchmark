"""Regression coverage for contacts in the committed nested-network SVG."""

from __future__ import annotations

import json
from pathlib import Path

from pidfactory.domain.schema import DiagramGraph
from pidfactory.layout.quality import VisualViolation, audit_svg_geometry
from pidfactory.layout.routing import build_geometry

_EVIDENCE = (
    Path(__file__).parents[2]
    / "docs/evidence/diagnostic_v3_2026-12-01/nested_composition_slice/run_release"
)


def _intersection_point(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> tuple[float, float] | None:
    """Return an exact orthogonal-segment intersection from serialized bounds."""
    ax0, ay0, ax1, ay1 = first
    bx0, by0, bx1, by1 = second
    if (
        ay0 == ay1
        and bx0 == bx1
        and min(ax0, ax1) <= bx0 <= max(ax0, ax1)
        and min(by0, by1) <= ay0 <= max(by0, by1)
    ):
        return bx0, ay0
    if (
        ax0 == ax1
        and by0 == by1
        and min(bx0, bx1) <= ax0 <= max(bx0, bx1)
        and min(ay0, ay1) <= by0 <= max(ay0, ay1)
    ):
        return ax0, by0
    return None


def test_saved_nested_svg_rejects_unrelated_edge_contacts() -> None:
    """The preserved SVG contains three false joins hidden by the old audit."""
    persisted = json.loads((_EVIDENCE / "visual_quality.json").read_text())
    archived = next(
        item for item in persisted["images"] if item["diagram_id"] == "nested_network-2127"
    )
    assert archived["classified_fatal_count"] == 0
    assert archived["raw_segment_pair_intersections"] == 0

    graph = DiagramGraph.model_validate_json(
        (_EVIDENCE / "graphs/nested_network-2127.json").read_bytes()
    )
    svg = (_EVIDENCE / "diagrams/nested_network-2127.svg").read_text()
    geometry = build_geometry(graph, svg_width=2000, svg_height=1400, font_size=16)
    report = audit_svg_geometry(
        svg,
        graph,
        geometry,
        diagram_id=graph.id,
        svg_ref="nested_network-2127.svg",
        png_width=2200,
        png_height=1500,
        font_size=16,
        render_profile="benchmark_clean",
    )

    findings: dict[frozenset[str], list[VisualViolation]] = {}
    for item in report.violations:
        if item.code == "unrelated_edge_contact":
            findings.setdefault(frozenset((item.edge_id, item.other_id)), []).append(item)
    expected = {
        frozenset(("L003", "L016")): {(1188.0, 720.0), (1894.0, 1000.0)},
        frozenset(("L006", "L016")): {(1790.0, 1000.0)},
    }
    for edge_pair, points in expected.items():
        contacts = {
            point
            for finding in findings[edge_pair]
            for point in [_intersection_point(finding.segments[0], finding.segments[1])]
            if point is not None
        }
        assert contacts & points, (edge_pair, contacts, points)
    assert report.classified_fatal_count > 0
