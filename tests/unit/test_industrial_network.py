from __future__ import annotations

from typing import cast

import pytest

from pidfactory.domain.industrial_network import (
    IndustrialArchitecture,
    build_industrial_region_network_v4,
)
from pidfactory.domain.schema import EdgeKind
from pidfactory.oracle import make_multi_constraint_route_question
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph

ARCHITECTURES: tuple[IndustrialArchitecture, ...] = (
    "separation_recovery",
    "pump_distribution",
    "heat_recovery",
    "interconnected_regions",
)
SCALES = (25, 50, 100, 150)


@pytest.mark.parametrize("target_components", SCALES)
@pytest.mark.parametrize("architecture", ARCHITECTURES)
def test_industrial_network_v4_builds_exact_valid_graphs(
    target_components: int, architecture: IndustrialArchitecture
) -> None:
    graph = build_industrial_region_network_v4(
        627 + target_components,
        target_components=target_components,
        architecture=architecture,
    )

    assert len(graph.components) == target_components
    assert graph.pattern_id.value == "industrial_region_network_v4"
    assert validate_graph(graph).ok


def test_interconnected_network_uses_typed_midstream_mesh_junctions() -> None:
    graph = build_industrial_region_network_v4(
        20261508,
        target_components=25,
        architecture="interconnected_regions",
    )
    junction_ids = {junction.id for junction in graph.junctions}
    mesh_ids = cast(list[str], graph.metadata["inter_branch_mesh_ids"])
    mesh_edges = {edge.id: edge for edge in graph.connections if edge.id in mesh_ids}

    assert mesh_edges
    assert all(edge.kind is EdgeKind.PROCESS_PIPE for edge in mesh_edges.values())
    assert all(edge.source.id in junction_ids for edge in mesh_edges.values())
    assert all(edge.target.id in junction_ids for edge in mesh_edges.values())
    assert any(junction.kind == "tee" for junction in graph.junctions)
    assert any(junction.kind == "merge" for junction in graph.junctions)
    assert validate_graph(graph).ok


def test_seed_changes_branch_composition_not_only_identifiers() -> None:
    branch_compositions: set[tuple[int, ...]] = {
        tuple(
            cast(
                list[int],
                build_industrial_region_network_v4(
                    seed,
                    target_components=50,
                    architecture="interconnected_regions",
                ).metadata["branch_counts"],
            )
        )
        for seed in range(8)
    }

    assert len(branch_compositions) >= 4


@pytest.mark.parametrize("target_components", (100, 150))
def test_instrument_density_does_not_force_one_parallel_lane_per_chain(
    target_components: int,
) -> None:
    graph = build_industrial_region_network_v4(
        20261205 + target_components + len("separation_recovery"),
        target_components=target_components,
        architecture="separation_recovery",
    )
    branch_counts = cast(list[int], graph.metadata["branch_counts"])
    chains = cast(list[dict[str, object]], graph.metadata["instrumentation_chains"])
    chain_counts: dict[tuple[object, object], int] = {}
    for chain in chains:
        key = (chain["region_index"], chain["branch_index"])
        chain_counts[key] = chain_counts.get(key, 0) + 1

    assert len(chains) > len(chain_counts)
    assert any(count == 1 for count in branch_counts)
    assert any(count > 1 for count in chain_counts.values())


@pytest.mark.integration
def test_interconnected_mesh_survives_saved_artifact_validation() -> None:
    seed = 20261508
    graph = build_industrial_region_network_v4(
        seed,
        target_components=25,
        architecture="interconnected_regions",
    )
    chains = cast(list[dict[str, object]], graph.metadata["instrumentation_chains"])
    chain = chains[seed % 2]
    question = make_multi_constraint_route_question(
        graph,
        source_id="INLET",
        target_id="OUTLET",
        required_ids=(str(chain["vessel_id"]),),
        excluded_ids=(str(chain["control_valve_id"]),),
    )
    result = evaluate_oracle(graph, question.program, question.arguments)
    assert result.answer == question.answer

    grid = cast(dict[str, int], graph.metadata["grid"])
    svg_width = grid["canvas_width_hint"]
    svg_height = grid["canvas_height_hint"]
    png_width = 3000
    png_height = round(png_width * svg_height / svg_width)
    artifacts = render_graph(
        graph,
        svg_width=svg_width,
        svg_height=svg_height,
        font_size=17,
        png_width=png_width,
        png_height=png_height,
        profile="industrial_cad",
    )
    reports = validate_artifacts(
        artifacts,
        question,
        png_width=png_width,
        png_height=png_height,
        font_size=17,
        svg_ref=f"diagrams/{graph.id}.svg",
    )

    assert all(report.ok for report in reports.values())
