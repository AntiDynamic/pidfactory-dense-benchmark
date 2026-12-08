"""Executable multi-constraint and unique-route reasoning operations."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from pidfactory.domain.composition import (
    CompositionSpec,
    Equipment,
    Parallel,
    Serial,
    compile_process_network,
    composition_depth,
    directed_route_count,
    nested_diagnostic_tree,
    synthesize_composition,
    synthesize_process_network,
)
from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.domain.patterns import (
    build_bypass,
    build_serial_chain,
    build_shared_parallel,
    build_transfer,
)
from pidfactory.domain.rewrites import insert_inline_isolation_valve
from pidfactory.domain.schema import ComponentType, PatternId, QuestionFamily
from pidfactory.oracle import (
    AnswerType,
    answer_matches,
    generate_question,
    make_component_on_all_routes,
    make_constrained_route_count_question,
    make_multi_constraint_route,
    make_multi_constraint_route_question,
    make_required_avoiding,
    make_unique_route_sequence,
    make_unique_route_type_count,
    normalize_answer,
)
from pidfactory.oracle_registry import OracleArgumentError, evaluate_oracle
from pidfactory.validate import validate_graph


def _serial_graph():
    return build_serial_chain(700, random.Random(4), route_length_edges=4)


def test_unique_route_count_and_ordered_sequence_are_executable() -> None:
    graph = _serial_graph()
    count = make_unique_route_type_count(graph, random.Random(8))
    sequence = make_unique_route_sequence(graph, random.Random(9))
    assert count is not None and sequence is not None
    assert evaluate_oracle(graph, count.program, count.arguments).answer == count.answer
    assert evaluate_oracle(graph, sequence.program, sequence.arguments).answer == sequence.answer
    assert sequence.answer_type is AnswerType.TAG_SEQUENCE
    assert normalize_answer(sequence.answer, AnswerType.TAG_SEQUENCE) == sequence.answer
    assert answer_matches(sequence, normalize_answer(sequence.answer, AnswerType.TAG_SEQUENCE))
    assert not answer_matches(
        sequence,
        normalize_answer(
            " > ".join(reversed(str(sequence.answer).split(" > "))), AnswerType.TAG_SEQUENCE
        ),
    )


def test_required_and_avoided_constraints_support_positive_and_negative_cases() -> None:
    positive_graph = build_bypass(900, random.Random(0))
    positive = make_required_avoiding(positive_graph, random.Random(10), target_answer=True)
    assert positive is not None and positive.answer is True
    assert evaluate_oracle(positive_graph, positive.program, positive.arguments).answer is True

    negative_graph = _serial_graph()
    negative = make_required_avoiding(negative_graph, random.Random(10), target_answer=False)
    assert negative is not None and negative.answer is False
    assert evaluate_oracle(negative_graph, negative.program, negative.arguments).answer is False


def test_recursive_composition_constructs_two_nested_levels_and_three_routes() -> None:
    tree = nested_diagnostic_tree()
    assert composition_depth(tree) == 2
    assert directed_route_count(tree) == 3

    graph = compose_graph_detailed(
        PatternId.NESTED_NETWORK,
        seed=482,
        attempt_index=0,
        grammar_profile="diagnostic_v3",
        rewrite_steps=0,
    ).graph
    assert validate_graph(graph).ok
    source = next(item for item in graph.components if item.type is ComponentType.INLET)
    target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
    assert len(enumerate_process_paths(graph, source.id, target.id)) == 3
    contract = graph.metadata["composition_contract"]
    assert contract["branch_nesting_depth"] == 2
    assert contract["directed_route_count"] == 3
    assert contract["component_count"] == len(graph.components)
    assert len(graph.junctions) == 4


def test_nested_diagnostic_production_varies_with_its_seed() -> None:
    graphs = [
        compose_graph_detailed(
            PatternId.NESTED_NETWORK,
            seed=seed,
            attempt_index=0,
            grammar_profile="diagnostic_v3",
            rewrite_steps=0,
        ).graph
        for seed in range(12)
    ]
    signatures = {
        (
            len(graph.components),
            tuple(sorted(component.type.value for component in graph.components)),
            tuple(
                sorted(
                    (
                        str(connection.source.kind),
                        str(connection.target.kind),
                        connection.kind.value,
                    )
                    for connection in graph.connections
                )
            ),
        )
        for graph in graphs
    }
    assert len(signatures) >= 4
    for graph in graphs:
        contract = graph.metadata["composition_contract"]
        assert contract["production"] == "nested_serial_parallel_v2"
        assert contract["directed_route_count"] == 3
        assert contract["branch_nesting_depth"] == 2
        roles = contract["role_ids"]
        assert {"required_exchanger", "branch_exclusion", "shared_exclusion"} <= set(roles)


def test_generic_composition_compiler_supports_three_alternatives() -> None:
    tree = Serial(
        (
            Equipment("common_feed", ComponentType.VESSEL),
            Parallel(
                (
                    Equipment("route_a", ComponentType.PUMP),
                    Serial(
                        (
                            Equipment("route_b_valve", ComponentType.VALVE),
                            Equipment("route_b_pump", ComponentType.PUMP),
                        )
                    ),
                    Equipment("route_c_exchanger", ComponentType.EXCHANGER),
                )
            ),
            Equipment("common_outlet_valve", ComponentType.VALVE),
        )
    )
    graph = compile_process_network(tree, 1800, production="three_alternative_test")
    source = next(item for item in graph.components if item.type is ComponentType.INLET)
    target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
    assert composition_depth(tree) == 1
    assert directed_route_count(tree) == 3
    assert len(enumerate_process_paths(graph, source.id, target.id)) == 3
    assert validate_graph(graph).ok


def _composition_shape(network):
    if isinstance(network, Equipment):
        return "E"
    if isinstance(network, Serial):
        return ("S", tuple(_composition_shape(part) for part in network.parts))
    return (
        "P",
        tuple(sorted((_composition_shape(branch) for branch in network.branches), key=repr)),
    )


def test_route_targeted_synthesizer_constructs_multiple_exact_topologies() -> None:
    spec = CompositionSpec(
        route_count=6,
        min_equipment_count=8,
        max_equipment_count=20,
        min_parallel_depth=1,
        max_parallel_depth=3,
        seed=311,
    )
    first = synthesize_composition(spec)
    replay = synthesize_composition(spec)
    assert first == replay
    assert directed_route_count(first) == 6
    assert 1 <= composition_depth(first) <= 3

    shapes = {
        _composition_shape(synthesize_composition(replace(spec, seed=seed))) for seed in range(16)
    }
    assert len(shapes) >= 2

    graph = synthesize_process_network(2500, spec)
    assert validate_graph(graph).ok
    contract = graph.metadata["composition_contract"]
    assert contract["requested_route_count"] == contract["achieved_route_count"] == 6
    assert contract["requested_equipment_count"] == [8, 20]
    assert 8 <= contract["achieved_equipment_count"] <= 20
    assert contract["requested_parallel_depth"] == [1, 3]

    positive = make_component_on_all_routes(graph, random.Random(8), target_answer=True)
    negative = make_component_on_all_routes(graph, random.Random(9), target_answer=False)
    assert positive is not None and positive.answer is True
    assert negative is not None and negative.answer is False
    assert evaluate_oracle(graph, positive.program, positive.arguments).answer is True

    selected = generate_question(
        graph,
        (QuestionFamily.BRANCH,),
        seed=82,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        target_boolean_answers={QuestionFamily.BRANCH: False},
        allowed_programs=("multi_constraint_route_exists",),
    )
    assert selected is not None and selected.program == "multi_constraint_route_exists"
    assert selected.answer is False
    selected_count = generate_question(
        graph,
        (QuestionFamily.BRANCH,),
        seed=83,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("count_constrained_process_routes",),
    )
    assert selected_count is not None
    assert selected_count.program == "count_constrained_process_routes"
    assert (
        evaluate_oracle(graph, selected_count.program, selected_count.arguments).answer
        == selected_count.answer
    )
    assert evaluate_oracle(graph, negative.program, negative.arguments).answer is False


def test_route_targeted_synthesizer_rejects_infeasible_contracts() -> None:
    with pytest.raises(ValueError, match="one-route composition cannot contain"):
        synthesize_composition(
            CompositionSpec(
                route_count=1,
                min_equipment_count=1,
                max_equipment_count=4,
                min_parallel_depth=1,
                max_parallel_depth=2,
            )
        )


def test_multi_constraint_question_requires_combining_independent_exclusions() -> None:
    graph = compile_process_network(nested_diagnostic_tree(), 3100, production="test")
    roles = graph.metadata["composition_contract"]["role_ids"]
    source = next(item.id for item in graph.components if item.type is ComponentType.INLET)
    target = next(item.id for item in graph.components if item.type is ComponentType.OUTLET)
    arguments = {
        "source_id": source,
        "target_id": target,
        "required_ids": [roles["required_exchanger"]],
        "excluded_ids": [roles["nested_a_vessel"], roles["branch_exclusion"]],
    }
    question = make_multi_constraint_route_question(
        graph,
        source_id=source,
        target_id=target,
        required_ids=(roles["required_exchanger"],),
        excluded_ids=(roles["nested_a_vessel"], roles["branch_exclusion"]),
    )
    assert question.answer is False
    assert question.difficulty["candidate_routes"] == 3
    assert question.difficulty["logical_constraints"] == 3
    assert question.difficulty["relevant_branches"] == 2
    assert question.difficulty["individually_critical_exclusions"] == 2
    assert question.difficulty["permitted_routes"] == 0
    excluded_tags = [graph.component_map()[node_id].tag for node_id in arguments["excluded_ids"]]
    assert f"while avoiding {excluded_tags[0]} and {excluded_tags[1]}" in question.prompt
    assert evaluate_oracle(graph, question.program, question.arguments).answer is False

    for omitted in range(2):
        exclusions = list(arguments["excluded_ids"])
        del exclusions[omitted]
        reduced = evaluate_oracle(
            graph,
            "multi_constraint_route_exists",
            {**arguments, "excluded_ids": exclusions},
        )
        assert reduced.answer is True

    positive = make_multi_constraint_route_question(
        graph,
        source_id=source,
        target_id=target,
        required_ids=(roles["required_exchanger"],),
        excluded_ids=(roles["branch_exclusion"], roles["nested_b_exchanger"]),
    )
    assert positive.answer is True
    assert evaluate_oracle(graph, positive.program, positive.arguments).answer is True

    route_count_ladder = (
        make_constrained_route_count_question(
            graph,
            source_id=source,
            target_id=target,
            required_ids=(roles["required_exchanger"],),
        ),
        make_constrained_route_count_question(
            graph,
            source_id=source,
            target_id=target,
            required_ids=(roles["required_exchanger"],),
            excluded_ids=(roles["nested_a_vessel"],),
        ),
        make_constrained_route_count_question(
            graph,
            source_id=source,
            target_id=target,
            required_ids=(roles["required_exchanger"],),
            excluded_ids=(roles["nested_a_vessel"], roles["branch_exclusion"]),
        ),
    )
    assert [item.answer for item in route_count_ladder] == [2, 1, 0]
    assert all(
        evaluate_oracle(graph, item.program, item.arguments).answer == item.answer
        for item in route_count_ladder
    )

    generated = make_multi_constraint_route(graph, random.Random(81), target_answer=False)
    assert generated is not None and generated.answer is False
    generated_args = generated.arguments
    assert len(generated_args["excluded_ids"]) == 2
    for omitted in range(2):
        exclusions = list(generated_args["excluded_ids"])
        del exclusions[omitted]
        assert (
            evaluate_oracle(
                graph,
                generated.program,
                {**generated_args, "excluded_ids": exclusions},
            ).answer
            is True
        )

    with pytest.raises(ValueError, match="at least one required"):
        make_multi_constraint_route_question(
            graph,
            source_id=source,
            target_id=target,
            required_ids=(),
            excluded_ids=(roles["branch_exclusion"],),
        )
    with pytest.raises(ValueError, match="cannot construct route_count=6"):
        synthesize_composition(
            CompositionSpec(
                route_count=6,
                min_equipment_count=6,
                max_equipment_count=12,
                min_parallel_depth=0,
                max_parallel_depth=0,
            )
        )


def test_composition_compiler_rejects_oversized_trees_before_rendering() -> None:
    oversized = Serial(tuple(Equipment(f"pump_{index}", ComponentType.PUMP) for index in range(39)))
    with pytest.raises(ValueError, match="40-component bound"):
        compile_process_network(oversized, 1900, production="oversized_test")


def test_nested_composition_contract_supports_both_answers_after_tagging() -> None:
    graph = compose_graph_detailed(
        PatternId.NESTED_NETWORK,
        seed=482,
        attempt_index=0,
        grammar_profile="diagnostic_v3",
        rewrite_steps=0,
    ).graph
    role_ids = graph.metadata["composition_contract"]["role_ids"]
    assert all(component_id in graph.component_map() for component_id in role_ids.values())

    positive = make_required_avoiding(graph, random.Random(2), target_answer=True)
    negative = make_required_avoiding(graph, random.Random(2), target_answer=False)
    assert positive is not None and positive.answer is True
    assert negative is not None and negative.answer is False
    assert positive.arguments["required_id"] == role_ids["required_exchanger"]
    assert positive.arguments["avoid_id"] == role_ids["branch_exclusion"]
    assert negative.arguments["required_id"] == role_ids["required_exchanger"]
    assert negative.arguments["avoid_id"] == role_ids["shared_exclusion"]

    for spec in (positive, negative):
        result = evaluate_oracle(graph, spec.program, spec.arguments)
        assert result.answer is spec.answer
        routes = enumerate_process_paths(
            graph, spec.arguments["source_id"], spec.arguments["target_id"]
        )
        independently_checked = any(
            spec.arguments["required_id"] in nodes and spec.arguments["avoid_id"] not in nodes
            for nodes, _edges in routes
        )
        assert independently_checked is spec.answer


def test_every_route_question_checks_all_alternatives() -> None:
    chain = _serial_graph()
    positive = make_component_on_all_routes(chain, random.Random(3), target_answer=True)
    assert positive is not None and positive.answer is True
    assert evaluate_oracle(chain, positive.program, positive.arguments).answer is True

    bypass = build_bypass(900, random.Random(0))
    negative = make_component_on_all_routes(bypass, random.Random(3), target_answer=False)
    assert negative is not None and negative.answer is False
    assert evaluate_oracle(bypass, negative.program, negative.arguments).answer is False

    shared = build_shared_parallel(1500, random.Random(0))
    source = next(item for item in shared.components if item.type is ComponentType.INLET)
    target = next(item for item in shared.components if item.type is ComponentType.OUTLET)
    routes = enumerate_process_paths(shared, source.id, target.id)
    assert len(routes) == 2
    shared_components = set(routes[0][0]) & set(routes[1][0])
    assert any(
        item.id in shared_components and item.type is ComponentType.VESSEL
        for item in shared.components
    )
    positive = make_component_on_all_routes(shared, random.Random(11), target_answer=True)
    assert positive is not None and positive.answer is True
    assert evaluate_oracle(shared, positive.program, positive.arguments).answer is True


def test_unique_route_operations_reject_ambiguous_branching_graphs() -> None:
    graph = build_bypass(1200, random.Random(0))
    source = next(item for item in graph.components if item.type is ComponentType.INLET)
    target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
    with pytest.raises(OracleArgumentError, match="exactly one directed route"):
        evaluate_oracle(
            graph,
            "ordered_equipment_on_unique_process_route",
            {"source_id": source.id, "target_id": target.id},
        )


def test_capability_routing_can_select_new_unique_sequence_operation() -> None:
    spec = generate_question(
        _serial_graph(),
        (QuestionFamily.PATH,),
        seed=21,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("ordered_equipment_on_unique_process_route",),
    )
    assert spec is not None
    assert spec.program == "ordered_equipment_on_unique_process_route"


def test_rewrite_assumption_is_stored_as_one_statement_not_characters() -> None:
    graph = build_transfer(200, random.Random(0)).with_computed_occupancy()
    outcome = insert_inline_isolation_valve(
        graph,
        rng=random.Random(0),
        seed=0,
        attempt_index=0,
        rewrite_index=0,
    )
    assert outcome.graph is not None
    assert outcome.record.engineering_assumptions == (
        "Inline isolation valve inserted on a depicted pipe; no valve state implied.",
    )
    assert outcome.graph.assumptions[-1] == outcome.record.engineering_assumptions[-1]
