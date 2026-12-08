"""Constructive synthesis of difficult multi-constraint route questions."""

from __future__ import annotations

import pytest
from scripts import build_advanced_composition_showcase as showcase

from pidfactory.advanced_synthesis import synthesize_interacting_route_constraints
from pidfactory.domain.composition import (
    CompositionSpec,
    WitnessFirstSpec,
    synthesize_composition,
    synthesize_process_network,
)
from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.domain.schema import ComponentType
from pidfactory.layout.routing import build_geometry
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import prepare_graph_geometry


def test_raster_canvas_preserves_expanded_logical_aspect_ratio() -> None:
    assert showcase.raster_dimensions(5000, 1897) == (5000, 1897)
    assert showcase.raster_dimensions(2500, 2000, raster_width=5000) == (5000, 4000)
    with pytest.raises(ValueError, match="must be positive"):
        showcase.raster_dimensions(0, 100)


def test_showcase_cli_forwards_multiple_exact_synthesis_requests(monkeypatch, tmp_path) -> None:
    received: dict[str, object] = {}

    def fake_build(output, *, requests=None, construction="graph_first"):
        received["output"] = output
        received["requests"] = requests
        received["construction"] = construction
        return {
            "records": [{"validation": {"stub": True}}],
            "rejected_layout_candidates": [],
            "rejected_request_count": 0,
            "status": "accepted",
            "topology_class_count": 1,
        }

    monkeypatch.setattr(showcase, "build_showcase", fake_build)
    monkeypatch.setattr(
        "sys.argv",
        [
            "build_advanced_composition_showcase.py",
            "--output",
            str(tmp_path),
            "--request",
            "517",
            "6",
            "18",
            "24",
            "--request",
            "701",
            "8",
            "20",
            "32",
        ],
    )

    assert showcase.main() == 0
    assert received == {
        "output": tmp_path,
        "requests": ((517, 6, 18, 24), (701, 8, 20, 32)),
        "construction": "graph_first",
    }


@pytest.mark.parametrize("route_count", (3, 4, 5, 6, 8, 9, 12))
def test_witness_first_constructor_builds_exact_route_interactions(route_count: int) -> None:
    from pidfactory.advanced_synthesis import synthesize_witness_first_route_family

    example = synthesize_witness_first_route_family(
        8000 + route_count,
        WitnessFirstSpec(
            route_count=route_count,
            min_equipment_count=20,
            max_equipment_count=32,
            min_parallel_depth=2,
            max_parallel_depth=4,
            seed=700 + route_count,
        ),
    )
    graph, family = example.graph, example.family
    assert graph.metadata["witness_first_contract"]["achieved_route_count"] == route_count
    assert [question.answer for question in family.questions] == [False, True, True, True]
    assert family.certificate["unrestricted_route_count"] == route_count
    assert any(
        route["violations"] == ["contains_first_exclusion"]
        for route in family.certificate["routes"]
    )
    assert any(
        route["violations"] == ["contains_second_exclusion"]
        for route in family.certificate["routes"]
    )
    assert any(
        route["violations"] == ["missing_required"] for route in family.certificate["routes"]
    )
    for question in family.questions:
        assert (
            evaluate_oracle(graph, question.program, question.arguments).answer is question.answer
        )


def _six_route_graph(seed: int = 512):
    return synthesize_process_network(
        5000 + seed,
        CompositionSpec(
            route_count=6,
            min_equipment_count=18,
            max_equipment_count=24,
            min_parallel_depth=2,
            max_parallel_depth=3,
            seed=seed,
        ),
    )


def test_synthesis_finds_two_separately_consequential_exclusions() -> None:
    graph = _six_route_graph()
    family = synthesize_interacting_route_constraints(graph)

    assert [question.answer for question in family.questions] == [False, True, True, True]
    certificate = family.certificate
    assert certificate["unrestricted_route_count"] == 6
    routes = certificate["routes"]
    assert isinstance(routes, list)
    assert any(route["violations"] == ["contains_first_exclusion"] for route in routes)
    assert any(route["violations"] == ["contains_second_exclusion"] for route in routes)
    assert any(route["violations"] == ["missing_required"] for route in routes)
    for question in family.questions:
        assert (
            evaluate_oracle(graph, question.program, question.arguments).answer == question.answer
        )


def test_constructed_family_is_deterministic_for_a_fixed_composition_seed() -> None:
    first = synthesize_interacting_route_constraints(_six_route_graph(516))
    second = synthesize_interacting_route_constraints(_six_route_graph(516))
    assert first.certificate == second.certificate
    assert [question.model_dump() for question in first.questions] == [
        question.model_dump() for question in second.questions
    ]


def test_composition_tags_are_seeded_but_not_traversal_sequences() -> None:
    first = _six_route_graph(512)
    replay = _six_route_graph(512)
    alternate = _six_route_graph(513)
    first_tags = [
        item.tag
        for item in first.components
        if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    replay_tags = [
        item.tag
        for item in replay.components
        if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    alternate_tags = [
        item.tag
        for item in alternate.components
        if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    suffixes = [int(tag.rsplit("-", 1)[1]) for tag in first_tags]

    assert first_tags == replay_tags
    assert first_tags != alternate_tags
    assert suffixes != list(range(suffixes[0], suffixes[0] + len(suffixes)))
    assert len(set(first_tags)) == len(first_tags)


def test_component_budget_padding_is_distributed_across_branch_routes() -> None:
    graph = _six_route_graph()
    contract = graph.metadata["composition_contract"]
    role_ids = contract["role_ids"]
    padding_ids = {
        component_id for key, component_id in role_ids.items() if key.startswith("padding_")
    }
    source = next(item.id for item in graph.components if item.type is ComponentType.INLET)
    target = next(item.id for item in graph.components if item.type is ComponentType.OUTLET)
    routes = enumerate_process_paths(graph, source, target)
    route_padding = {tuple(sorted(padding_ids.intersection(nodes))) for nodes, _ in routes}

    assert len(padding_ids) > 0
    assert len(route_padding) > 1


def test_composition_budget_replay_is_deterministic() -> None:
    spec = CompositionSpec(
        route_count=6,
        min_equipment_count=18,
        max_equipment_count=24,
        min_parallel_depth=2,
        max_parallel_depth=3,
        seed=512,
    )
    assert synthesize_composition(spec) == synthesize_composition(spec)


def test_synthesis_rejects_a_graph_without_interacting_route_structure() -> None:
    graph = synthesize_process_network(
        7000,
        CompositionSpec(
            route_count=1,
            min_equipment_count=5,
            max_equipment_count=5,
            min_parallel_depth=0,
            max_parallel_depth=0,
            seed=6,
        ),
    )
    with pytest.raises(ValueError, match="no route set satisfies"):
        synthesize_interacting_route_constraints(graph)


def test_route_order_avoids_previous_seeded_contact_without_mutating_graph() -> None:
    graph = _six_route_graph(516)
    prepared, status = prepare_graph_geometry(
        graph,
        svg_width=5000,
        svg_height=1000,
        font_size=26,
    )
    assert status in {"crossings_added", "unchanged"}
    assert graph.canonical_dict() == prepared.canonical_dict()
    geometry = build_geometry(prepared, svg_width=5000, svg_height=1000, font_size=26)
    assert not geometry.diagnostics["hard_conflict_edges"]
