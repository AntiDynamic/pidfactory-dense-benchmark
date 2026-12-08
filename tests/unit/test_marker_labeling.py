"""Diagnostic marker labels must not disclose junction/crossing semantics."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.patterns import build_crossing, build_split_merge
from pidfactory.domain.schema import DiagramGraph, PatternId
from pidfactory.layout.routing import build_geometry
from pidfactory.oracle import make_crossing
from pidfactory.pipeline import audit_artifact_quality, prepare_graph_geometry, render_graph
from pidfactory.tasks import _neutralize_diagnostic_marker_tags
from pidfactory.validate import validate_graph


def test_diagnostic_crossing_and_junction_use_visible_neutral_marker_tags() -> None:
    crossing = _neutralize_diagnostic_marker_tags(build_crossing(410, random.Random(0)), 42)
    junction = _neutralize_diagnostic_marker_tags(build_split_merge(410, random.Random(0)), 42)
    crossing_tag = crossing.metadata["crossing_ids"][0]
    junction_tag = junction.junctions[0].tag

    assert re.fullmatch(r"M-\d{4}", crossing_tag)
    assert re.fullmatch(r"M-\d{4}", junction_tag)
    assert not crossing_tag.startswith("X-")
    assert not junction_tag.startswith("J-")

    crossing_geometry = build_geometry(crossing, svg_width=1200, svg_height=750, font_size=14)
    junction_geometry = build_geometry(junction, svg_width=1200, svg_height=750, font_size=14)
    assert any(label.text == crossing_tag for label in crossing_geometry.labels)
    assert any(label.text == junction_tag for label in junction_geometry.labels)

    crossing_question = make_crossing(crossing, random.Random(1))
    junction_question = make_crossing(junction, random.Random(1))
    assert crossing_question is not None and junction_question is not None
    assert crossing_question.answer is False
    assert junction_question.answer is True
    assert re.sub(r"M-\d{4}", "M-MARKER", crossing_question.prompt) == re.sub(
        r"M-\d{4}", "M-MARKER", junction_question.prompt
    )


def test_neutral_marker_suffixes_do_not_encode_answer_class() -> None:
    false_suffixes: set[str] = set()
    true_suffixes: set[str] = set()
    for base in range(500, 540):
        false_graph = _neutralize_diagnostic_marker_tags(
            build_crossing(base, random.Random(base)), 42
        )
        true_graph = _neutralize_diagnostic_marker_tags(
            build_split_merge(base, random.Random(base)), 42
        )
        false_suffixes.add(false_graph.metadata["crossing_ids"][0].split("-", 1)[1])
        true_suffixes.add(true_graph.junctions[0].tag.split("-", 1)[1])
    assert len(false_suffixes) > 35
    assert len(true_suffixes) > 35
    false_values = [int(value) for value in false_suffixes]
    true_values = [int(value) for value in true_suffixes]
    assert max(min(false_values), min(true_values)) < min(max(false_values), max(true_values))
    assert abs(sum(false_values) / len(false_values) - sum(true_values) / len(true_values)) < 1000


def test_geometry_discovered_crossing_ids_are_neutralized() -> None:
    graph = build_crossing(902, random.Random(0)).model_copy(
        update={"metadata": {"crossing_ids": ["X@877.833,254"]}}
    )
    neutral = _neutralize_diagnostic_marker_tags(graph, 12)
    marker = neutral.metadata["crossing_ids"][0]
    assert re.fullmatch(r"M-\d{4}", marker)
    assert "X@" not in marker
    assert _neutralize_diagnostic_marker_tags(neutral, 12) == neutral


def test_diagnostic_rewrite_junctions_are_neutral_before_hashing() -> None:
    composed = compose_graph_detailed(
        PatternId.TRANSFER,
        seed=0,
        attempt_index=0,
        rewrite_steps=1,
        max_components=40,
        operators=("insert_valve_bypass",),
        grammar_profile="diagnostic_v3",
    )
    assert composed.rewrite_history
    assert all(re.fullmatch(r"M-\d{4}", junction.tag) for junction in composed.graph.junctions)
    assert (
        semantic_graph_hash(composed.graph) == composed.rewrite_history[-1].destination_graph_hash
    )
    assert _neutralize_diagnostic_marker_tags(composed.graph, 0) == composed.graph


def test_diagnostic_component_tags_are_independent_of_serial_position() -> None:
    graph = compose_graph_detailed(
        PatternId.SERIAL_CHAIN,
        seed=7301,
        attempt_index=0,
        grammar_profile="diagnostic_v3",
        route_length_edges=8,
    ).graph
    replay = compose_graph_detailed(
        PatternId.SERIAL_CHAIN,
        seed=7301,
        attempt_index=0,
        grammar_profile="diagnostic_v3",
        route_length_edges=8,
    ).graph
    assert graph == replay
    assert validate_graph(graph).ok

    suffixes = [int(component.tag.rsplit("-", maxsplit=1)[1]) for component in graph.components]
    assert len(suffixes) == len(set(suffixes))
    assert suffixes != sorted(suffixes)
    inlet = next(component for component in graph.components if component.tag.startswith("IN-"))
    outlet = next(component for component in graph.components if component.tag.startswith("OUT-"))
    assert int(outlet.tag.split("-")[1]) - int(inlet.tag.split("-")[1]) - 1 != 8
    assert all(component.id == component.tag.replace("-", "") for component in graph.components)

    component_ids = graph.component_map()
    port_ids = graph.port_map()
    for component in graph.components:
        assert all(port.component_id == component.id for port in component.ports)
    assert all(
        endpoint.id in port_ids
        for connection in graph.connections
        for endpoint in (connection.source, connection.target)
        if endpoint.kind == "port"
    )
    assert set(graph.metadata["layout_hints"]) == set(component_ids)


def test_central_tag_assignment_randomizes_every_generation_profile() -> None:
    legacy = compose_graph_detailed(
        PatternId.TRANSFER,
        seed=7301,
        attempt_index=0,
        grammar_profile="legacy_v1",
    ).graph
    expanded = compose_graph_detailed(
        PatternId.TRANSFER,
        seed=7301,
        attempt_index=0,
        grammar_profile="expanded_v2",
    ).graph
    for graph in (legacy, expanded):
        suffixes = [int(component.tag.rsplit("-", maxsplit=1)[1]) for component in graph.components]
        assert len(suffixes) == len(set(suffixes))
        assert (
            graph.metadata["tag_assignment_scheme"] == "type_prefix_random_suffix_all_profiles_v2"
        )
        assert graph.metadata["marker_label_scheme"] == "neutral_all_profiles_v2"
    assert [component.tag for component in expanded.components] == [
        component.tag for component in legacy.components
    ]


def test_dense_instrument_label_fixture_passes_conservative_render_audit() -> None:
    fixture = Path(__file__).parents[1] / "fixtures/visual/measurement_control_label_collision.json"
    graph = DiagramGraph.model_validate(json.loads(fixture.read_text(encoding="utf-8")))
    graph, _ = prepare_graph_geometry(
        graph,
        svg_width=1200,
        svg_height=750,
        font_size=14,
        layout_key=graph.layout_key,
    )
    artifacts = render_graph(
        graph,
        svg_width=1200,
        svg_height=750,
        font_size=14,
        png_width=1600,
        png_height=1000,
    )
    quality = audit_artifact_quality(
        artifacts,
        png_width=1600,
        png_height=1000,
        font_size=14,
        svg_ref="fixture.svg",
    )
    assert quality.ok
    labels = {label.text: label for label in artifacts.geometry.labels}
    assert not labels["XV-RW7BCC"].rect.overlaps(labels["OUT-6713"].rect, padding=2.0)
