"""Focused contracts for the opt-in compositional grammar profile."""

from __future__ import annotations

import random

import pytest

from pidfactory.diversity import compare_topology_splits, topology_classes
from pidfactory.domain.complexity import compute_complexity
from pidfactory.domain.graph import (
    find_process_path,
    reachable,
    reachable_by_enumeration,
    semantic_graph_hash,
)
from pidfactory.domain.patterns import (
    build_crossing,
    build_multi_stage,
    build_parallel_equipment,
    build_serial_chain,
    build_split_merge,
)
from pidfactory.domain.rewrites import EXPANDED_OPERATORS, apply_rewrites, insert_equipment_stage
from pidfactory.domain.schema import PatternId, QuestionFamily
from pidfactory.oracle import (
    AnswerType,
    generate_question,
    make_branch_route_comparison,
    make_crossing,
    make_shortest_route_length,
)
from pidfactory.oracle_registry import OracleArgumentError, evaluate_oracle
from pidfactory.pipeline import prepare_graph_geometry
from pidfactory.validate import validate_graph, validate_oracle


def test_new_motifs_are_valid_and_have_expected_structure() -> None:
    for builder, pattern in (
        (build_multi_stage, PatternId.MULTI_STAGE),
        (build_parallel_equipment, PatternId.PARALLEL_EQUIPMENT),
    ):
        graph = builder(200, random.Random(1))
        assert graph.pattern_id is pattern
        assert validate_graph(graph).ok
        assert reachable(
            graph,
            next(c.id for c in graph.components if c.type.value == "inlet"),
            next(c.id for c in graph.components if c.type.value == "outlet"),
        )
        assert reachable_by_enumeration(
            graph,
            next(c.id for c in graph.components if c.type.value == "inlet"),
            next(c.id for c in graph.components if c.type.value == "outlet"),
        )

    multi = build_multi_stage(200, random.Random(1))
    parallel = build_parallel_equipment(200, random.Random(1))
    assert compute_complexity(parallel).path_multiplicity == 2
    assert compute_complexity(multi).path_multiplicity == 1
    assert len(parallel.junctions) == 2
    simple_split = build_split_merge(200, random.Random(1))
    assert topology_classes([parallel, simple_split]) == [[0], [1]]
    overlap = compare_topology_splits(
        {"dev": [multi], "holdout": [multi.model_copy(update={"id": "renamed"})]}
    )
    assert overlap["cross_split_overlap_count"] == 1


@pytest.mark.parametrize("depth", (2, 4, 6, 8))
def test_serial_chain_constructor_hits_requested_process_edge_depth(depth: int) -> None:
    graph = build_serial_chain(450, random.Random(5), route_length_edges=depth)
    source = next(item for item in graph.components if item.type.value == "inlet")
    target = next(item for item in graph.components if item.type.value == "outlet")
    path = find_process_path(graph, source.id, target.id)
    assert path is not None
    assert len(path[1]) == depth
    assert graph.metadata["requested_route_length_edges"] == depth
    assert validate_graph(graph).ok


def test_crossing_and_junction_cases_are_constructible_and_oracle_verified() -> None:
    cases = (
        (build_crossing(410, random.Random(0)), False),
        (build_split_merge(410, random.Random(0)), True),
    )
    for graph, expected in cases:
        graph, status = prepare_graph_geometry(graph, svg_width=1200, svg_height=750, font_size=14)
        assert status == "unchanged"
        spec = make_crossing(graph, random.Random(3))
        assert spec is not None
        assert spec.answer is expected
        result = evaluate_oracle(graph, spec.program, spec.arguments)
        assert result.answer is expected
        assert validate_oracle(graph, spec).ok


def test_crossing_question_honors_requested_boolean_class() -> None:
    unconnected, _ = prepare_graph_geometry(
        build_crossing(411, random.Random(0)), svg_width=1200, svg_height=750, font_size=14
    )
    connected, _ = prepare_graph_geometry(
        build_split_merge(411, random.Random(0)), svg_width=1200, svg_height=750, font_size=14
    )
    assert make_crossing(unconnected, random.Random(1), target_answer=False).answer is False
    assert make_crossing(connected, random.Random(1), target_answer=True).answer is True
    assert make_crossing(unconnected, random.Random(1), target_answer=True) is None
    assert make_crossing(connected, random.Random(1), target_answer=False) is None


def test_allowed_oracle_program_controls_path_question_generation() -> None:
    graph = build_multi_stage(412, random.Random(0))
    spec = generate_question(
        graph,
        (QuestionFamily.PATH,),
        seed=2,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        target_boolean_answers={QuestionFamily.PATH: True},
        allowed_programs=("shortest_process_route_length",),
    )
    assert spec is not None
    assert spec.program == "shortest_process_route_length"
    assert spec.answer_type is AnswerType.INTEGER


def test_equipment_stage_rewrite_is_valid_reproducible_and_changes_topology() -> None:
    base = build_multi_stage(300, random.Random(2))
    kwargs = {"seed": 42, "attempt_index": 3, "rewrite_index": 0}
    first = insert_equipment_stage(base, rng=random.Random(9), **kwargs)
    second = insert_equipment_stage(base, rng=random.Random(9), **kwargs)
    assert first.graph is not None
    assert second.graph is not None
    assert semantic_graph_hash(first.graph) == semantic_graph_hash(second.graph)
    assert validate_graph(first.graph).ok
    assert len(first.record.removed_connection_ids) == 1
    assert len(first.record.added_component_ids) == 1
    assert len(first.record.added_connection_ids) == 2
    assert (
        compute_complexity(first.graph).longest_process_path_edges
        == compute_complexity(base).longest_process_path_edges + 1
    )


def test_equipment_stage_rewrite_reports_missing_compatible_route() -> None:
    base = build_parallel_equipment(301, random.Random(3))
    no_direct_component_edge = base.model_copy(
        update={
            "connections": tuple(
                edge
                for edge in base.connections
                if not (edge.source.kind == "port" and edge.target.kind == "port")
            )
        }
    ).with_computed_occupancy()
    outcome = insert_equipment_stage(
        no_direct_component_edge,
        rng=random.Random(2),
        seed=7,
        attempt_index=0,
        rewrite_index=0,
    )
    assert outcome.graph is None
    assert outcome.rejection_reason == "no_compatible_component_to_component_process_edge"


def test_expanded_rewrite_scheduler_never_exceeds_component_limit() -> None:
    base = build_multi_stage(302, random.Random(4))
    result = apply_rewrites(
        base,
        seed=42,
        attempt_index=0,
        steps=8,
        max_components=len(base.components) + 1,
        operators=EXPANDED_OPERATORS,
    )
    assert len(result.graph.components) <= len(base.components) + 1


def test_expanded_path_question_can_ask_shortest_route_segment_count() -> None:
    graph = build_multi_stage(303, random.Random(5))
    spec = make_shortest_route_length(graph, random.Random(1))
    assert spec is not None
    assert spec.program == "shortest_process_route_length"
    result = evaluate_oracle(graph, spec.program, spec.arguments)
    assert result.answer_type is AnswerType.INTEGER
    assert result.answer == len(result.edge_ids) == spec.answer
    assert validate_oracle(graph, spec).ok


def test_parallel_graph_supports_existing_route_avoidance_question() -> None:
    graph = build_parallel_equipment(304, random.Random(6))
    spec = generate_question(
        graph,
        (QuestionFamily.BYPASS,),
        seed=9,
        sample_index=0,
        grammar_profile="expanded_v2",
    )
    assert spec is not None
    result = evaluate_oracle(graph, spec.program, spec.arguments)
    assert result.answer == spec.answer
    assert validate_oracle(graph, spec).ok


def test_parallel_branch_comparison_oracle_has_true_and_false_cases() -> None:
    graph = build_parallel_equipment(306, random.Random(9))
    spec = make_branch_route_comparison(graph, random.Random(2))
    assert spec is not None
    assert spec.program == "compare_branch_route_lengths"
    result = evaluate_oracle(graph, spec.program, spec.arguments)
    assert result.answer == spec.answer is True
    assert len(result.edge_ids) == 5
    assert validate_oracle(graph, spec).ok

    reversed_arguments = dict(spec.arguments)
    reversed_arguments["branch_a_id"], reversed_arguments["branch_b_id"] = (
        reversed_arguments["branch_b_id"],
        reversed_arguments["branch_a_id"],
    )
    assert evaluate_oracle(graph, spec.program, reversed_arguments).answer is False

    generated = [
        generate_question(
            graph,
            (QuestionFamily.BRANCH,),
            seed=22,
            sample_index=index,
            grammar_profile="expanded_v2",
        )
        for index in range(12)
    ]
    assert any(
        item is not None and item.program == "compare_branch_route_lengths" for item in generated
    )


def test_branch_comparison_oracle_rejects_more_than_two_routes() -> None:
    graph = build_parallel_equipment(307, random.Random(10))
    duplicate = graph.connections[1].model_copy(update={"id": "L999"})
    graph = graph.model_copy(
        update={"connections": (*graph.connections, duplicate)}
    ).with_computed_occupancy()
    spec = make_branch_route_comparison(graph, random.Random(1))
    assert spec is None
    with pytest.raises(OracleArgumentError, match="exactly two"):
        evaluate_oracle(
            graph,
            "compare_branch_route_lengths",
            {
                "split_id": graph.junctions[0].id,
                "merge_id": graph.junctions[1].id,
                "branch_a_id": graph.components[1].id,
                "branch_b_id": graph.components[3].id,
            },
        )


def test_shortest_route_template_abstains_when_there_is_no_route() -> None:
    graph = build_multi_stage(305, random.Random(7)).model_copy(update={"connections": ()})
    assert make_shortest_route_length(graph, random.Random(8)) is None
