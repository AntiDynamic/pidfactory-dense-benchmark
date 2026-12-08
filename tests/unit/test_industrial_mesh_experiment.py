from __future__ import annotations

import random

import pytest

from pidfactory.domain.industrial_mesh import build_irregular_industrial_network
from pidfactory.domain.patterns import BUILDERS, DIAGNOSTIC_PATTERNS, LEGACY_PATTERNS
from pidfactory.domain.schema import ComponentType, EdgeKind, PatternId
from pidfactory.oracle import make_count
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pairs import make_edge_removal_counterfactual_specs
from pidfactory.validate import validate_graph


@pytest.mark.parametrize("target", (50, 100, 150, 200, 250))
def test_mesh_profile_has_exact_size_and_valid_executable_count(target: int) -> None:
    graph = build_irregular_industrial_network(620 + target, target_symbols=target)
    question = make_count(graph, random.Random(620 + target))

    assert len(graph.components) == target
    assert validate_graph(graph, spec=question).ok
    assert evaluate_oracle(graph, question.program, question.arguments).answer == question.answer
    assert any("cross-tie" in edge.service for edge in graph.connections)
    assert any("bypass" in edge.service for edge in graph.connections)
    assert any(edge.kind is EdgeKind.CONTROL_SIGNAL for edge in graph.connections)


def test_mesh_profile_is_deterministic_and_does_not_expand_default_grammars() -> None:
    first = build_irregular_industrial_network(777, target_symbols=100)
    second = build_irregular_industrial_network(777, target_symbols=100)

    assert first.canonical_dict() == second.canonical_dict()
    assert first.metadata == second.metadata
    assert PatternId.INDUSTRIAL_MESH_EXPERIMENT_V1 not in LEGACY_PATTERNS
    assert PatternId.INDUSTRIAL_MESH_EXPERIMENT_V1 not in DIAGNOSTIC_PATTERNS
    assert PatternId.INDUSTRIAL_MESH_EXPERIMENT_V1 not in BUILDERS


def test_regional_layout_uses_staggered_compact_module_placement() -> None:
    graph = build_irregular_industrial_network(670, target_symbols=50)
    hints = graph.metadata["layout_hints"]
    grid = graph.metadata["module_grid"]

    assert grid["placement"] == "staggered_regions_v2"
    assert grid["columns"] == 1
    assert grid["rows"] == 4
    assert grid["cell_height"] < 1000
    assert hints["M01_IN"][0] > hints["M00_IN"][0]
    assert hints["M02_IN"][0] > hints["M00_IN"][0]
    assert graph.metadata["placement_method"].startswith("seeded staggered regional packing")


def test_dense_hybrid_changes_only_layout_and_uses_side_exit_transition_routes() -> None:
    regions = build_irregular_industrial_network(670, target_symbols=50)
    hybrid = build_irregular_industrial_network(670, target_symbols=50, layout_style="dense_hybrid")

    assert [item.model_dump() for item in regions.components] == [
        item.model_dump() for item in hybrid.components
    ]
    assert [item.model_dump() for item in regions.junctions] == [
        item.model_dump() for item in hybrid.junctions
    ]
    assert [item.model_dump() for item in regions.connections] == [
        item.model_dump() for item in hybrid.connections
    ]
    assert hybrid.metadata["module_grid"]["columns"] == 2
    assert hybrid.metadata["module_grid"]["placement"] == "dense_hybrid_v2"
    assert hybrid.metadata["layout_hints"] != regions.metadata["layout_hints"]
    assert hybrid.metadata["layout_engine"] == "dense_hybrid_mesh_v2"
    assert [item.model_dump() for item in regions.connections] == [
        item.model_dump() for item in hybrid.connections
    ]
    for connection_id in (
        "REGION_MAIN_00_01",
        "REGION_MAIN_01_02",
        "REGION_MAIN_02_03",
    ):
        route = hybrid.metadata["route_waypoints"][connection_id]
        assert len(route) >= 4


def test_dense_hybrid_topology_adds_two_valid_long_range_transfers() -> None:
    graph = build_irregular_industrial_network(
        670,
        target_symbols=50,
        layout_style="dense_hybrid",
        topology_style="dense_hybrid",
    )
    question = make_count(graph, random.Random(670))

    skips = [edge for edge in graph.connections if edge.id.startswith("REGION_SKIP_")]
    assert {edge.id for edge in skips} == {"REGION_SKIP_00_02", "REGION_SKIP_01_03"}
    assert validate_graph(graph, spec=question).ok
    assert evaluate_oracle(graph, question.program, question.arguments).answer == question.answer


def test_dense_hybrid_is_deterministic_and_validates_graph_oracle() -> None:
    first = build_irregular_industrial_network(671, target_symbols=50, layout_style="dense_hybrid")
    second = build_irregular_industrial_network(671, target_symbols=50, layout_style="dense_hybrid")
    question = make_count(first, random.Random(671))

    assert first.canonical_dict() == second.canonical_dict()
    assert validate_graph(first, spec=question).ok
    assert evaluate_oracle(first, question.program, question.arguments).answer == question.answer


def test_mesh_profile_rejects_unplanned_scale() -> None:
    with pytest.raises(ValueError, match="target_symbols"):
        build_irregular_industrial_network(1, target_symbols=75)


def test_edge_removal_pair_is_pivotal_and_recomputes_answer() -> None:
    graph = build_irregular_industrial_network(
        670,
        target_symbols=50,
        layout_style="dense_hybrid",
        topology_style="dense_hybrid",
    )
    components = graph.component_map()
    selected = None
    for edge in graph.connections:
        if "bypass" not in edge.service:
            continue
        for vessel in sorted(
            (item for item in graph.components if item.type is ComponentType.VESSEL),
            key=lambda item: item.id,
        ):
            selected = make_edge_removal_counterfactual_specs(
                graph,
                edge_id=edge.id,
                source_id=edge.source.id,
                target_id=edge.target.id,
                avoid_id=vessel.id,
            )
            if selected is not None:
                break
        if selected is not None:
            break

    assert selected is not None
    before, after, mutated = selected
    assert before.prompt == after.prompt
    assert before.answer is True and after.answer is False
    assert evaluate_oracle(graph, before.program, before.arguments).answer is True
    assert evaluate_oracle(mutated, after.program, after.arguments).answer is False
    assert {item.id for item in graph.connections} - {item.id for item in mutated.connections} == {
        before.edge_ids[0]
    }
    assert len(graph.components) == len(mutated.components)
    assert validate_graph(graph, spec=before).ok
    assert validate_graph(mutated, spec=after).ok
    assert components.keys() == mutated.component_map().keys()

    inlet = next(item for item in graph.components if item.type is ComponentType.INLET)
    outlet = next(item for item in graph.components if item.type is ComponentType.OUTLET)
    route_arguments = {"source_id": inlet.id, "target_id": outlet.id}
    base_route = evaluate_oracle(graph, "shortest_process_route_length", route_arguments)
    changed_route = evaluate_oracle(mutated, "shortest_process_route_length", route_arguments)
    assert base_route.answer == 28
    assert changed_route.answer == 30
    assert len(base_route.edge_ids) == base_route.answer
    assert len(changed_route.edge_ids) == changed_route.answer


def test_edge_removal_pair_skips_non_pivotal_edits_and_rejects_wrong_edge_kind() -> None:
    graph = build_irregular_industrial_network(
        670,
        target_symbols=50,
        layout_style="dense_hybrid",
        topology_style="dense_hybrid",
    )
    result = make_edge_removal_counterfactual_specs(
        graph,
        edge_id="REGION_SKIP_00_02",
        source_id="INLET",
        target_id="OUTLET",
    )
    assert result is None

    signal = next(edge for edge in graph.connections if edge.kind is EdgeKind.CONTROL_SIGNAL)
    with pytest.raises(ValueError, match="process pipe"):
        make_edge_removal_counterfactual_specs(
            graph,
            edge_id=signal.id,
            source_id="INLET",
            target_id="OUTLET",
        )
