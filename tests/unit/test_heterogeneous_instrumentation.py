from __future__ import annotations

import random
from xml.etree import ElementTree as ET

import pytest

from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.domain.heterogeneous_interventions import (
    make_control_signal_position_family,
    make_control_valve_tag_reassignment_pair,
)
from pidfactory.domain.instrumentation_contract import (
    instrumentation_evidence_contract,
    instrumentation_strategy_predictions,
)
from pidfactory.domain.patterns import build_competing_instrumentation, build_dense_process_sheet
from pidfactory.domain.schema import ComponentType, QuestionFamily
from pidfactory.oracle import AnswerType, generate_question
from pidfactory.oracle_registry import OracleArgumentError, evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph, validate_oracle
from pidfactory.visual_reconstruction import audit_svg_typed_graph


def test_competing_instrumentation_builds_valid_typed_alternatives() -> None:
    graph = build_competing_instrumentation(900, random.Random(0))

    assert validate_graph(graph).ok
    branch_count = len([c for c in graph.components if c.type is ComponentType.VESSEL])
    assert branch_count == 2
    assert (
        len([c for c in graph.components if c.type is ComponentType.PRESSURE_TRANSMITTER])
        == branch_count
    )
    assert len([c for c in graph.components if c.type is ComponentType.CONTROLLER]) == branch_count
    assert len([c for c in graph.components if c.type is ComponentType.CONTROL_VALVE]) in {6, 8}

    source = next(c for c in graph.components if c.type is ComponentType.INLET)
    target = next(c for c in graph.components if c.type is ComponentType.OUTLET)
    assert len(enumerate_process_paths(graph, source.id, target.id)) == 2


def test_dense_process_sheet_is_a_valid_multitrain_six_route_diagram() -> None:
    graph = build_dense_process_sheet(4000, random.Random(42))
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=18,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("route_instrument_control_valve_v2",),
    )

    assert validate_graph(graph).ok
    assert len(graph.components) >= 30
    assert len(graph.connections) >= 40
    assert len(graph.junctions) == 8
    assert len([item for item in graph.components if item.type is ComponentType.VESSEL]) == 3
    source = next(item for item in graph.components if item.type is ComponentType.INLET)
    target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
    assert len(enumerate_process_paths(graph, source.id, target.id)) == 6
    assert question is not None
    assert question.program == "route_instrument_control_valve_v2"
    assert evaluate_oracle(graph, question.program, question.arguments).answer == question.answer
    assert instrumentation_evidence_contract(graph, question.arguments)["accepted"] is True

    artifacts = render_graph(
        graph,
        svg_width=3000,
        svg_height=2200,
        font_size=16,
        png_width=2400,
        png_height=1800,
    )
    reports = validate_artifacts(
        artifacts,
        question,
        png_width=2400,
        png_height=1800,
        font_size=16,
    )
    assert all(report.ok for report in reports.values())


def test_dense_process_sheet_varies_train_count_and_bypass_order_by_seed() -> None:
    observed_train_counts: set[int] = set()
    observed_route_signatures: set[tuple[tuple[str, ...], ...]] = set()
    for seed in range(16):
        graph = build_dense_process_sheet(6000 + seed * 100, random.Random(seed))
        source = next(item for item in graph.components if item.type is ComponentType.INLET)
        target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
        train_count = len([item for item in graph.components if item.type is ComponentType.VESSEL])
        observed_train_counts.add(train_count)
        routes = enumerate_process_paths(graph, source.id, target.id)
        assert len(routes) == 2 * train_count
        component_map = graph.component_map()
        observed_route_signatures.add(
            tuple(
                sorted(
                    tuple(component_map[node].type.value for node in nodes if node in component_map)
                    for nodes, _ in routes
                )
            )
        )
        assert validate_graph(graph).ok

    assert observed_train_counts == {2, 3}
    assert len(observed_route_signatures) > 1


def test_controlled_valve_positions_are_not_forced_to_the_middle() -> None:
    observed_positions: set[int] = set()
    for seed in range(32):
        graph = build_competing_instrumentation(20_000 + seed * 100, random.Random(seed))
        source = next(item for item in graph.components if item.type is ComponentType.INLET)
        target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
        component_map = graph.component_map()
        for route, _ in enumerate_process_paths(graph, source.id, target.id):
            route_valves = [
                node
                for node in route
                if node in component_map and component_map[node].type is ComponentType.CONTROL_VALVE
            ]
            route_vessel = next(
                node
                for node in route
                if node in component_map and component_map[node].type is ComponentType.VESSEL
            )
            transmitter = next(
                graph.endpoint_owner_id(edge.target)
                for edge in graph.connections
                if edge.kind.value == "measurement_link"
                and graph.endpoint_owner_id(edge.source) == route_vessel
            )
            controller = next(
                graph.endpoint_owner_id(edge.target)
                for edge in graph.connections
                if edge.kind.value == "control_signal"
                and graph.endpoint_owner_id(edge.source) == transmitter
            )
            target_valve = next(
                graph.endpoint_owner_id(edge.target)
                for edge in graph.connections
                if edge.kind.value == "control_signal"
                and graph.endpoint_owner_id(edge.source) == controller
            )
            observed_positions.add(route_valves.index(target_valve))
    assert 0 in observed_positions
    assert len(observed_positions) >= 3


def test_route_instrument_question_combines_constraints_and_typed_signal_trace() -> None:
    graph = build_competing_instrumentation(1200, random.Random(7))
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=18,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("route_instrument_control_valve_v2",),
    )

    assert question is not None
    assert question.program == "route_instrument_control_valve_v2"
    assert question.answer_type is AnswerType.TAG
    assert len(question.arguments["required_ids"]) == 1
    marker = graph.component_map()[question.arguments["required_ids"][0]]
    assert marker.tag in question.prompt
    assert "vessel_id" not in question.arguments
    selected_routes = [
        nodes
        for nodes, _ in enumerate_process_paths(
            graph,
            str(question.arguments["source_id"]),
            str(question.arguments["target_id"]),
        )
        if set(question.arguments["required_ids"]).issubset(nodes)
        and not set(question.arguments["excluded_ids"]).intersection(nodes)
    ]
    selected_vessels = {
        node
        for nodes in selected_routes
        for node in nodes
        if node in graph.component_map()
        and graph.component_map()[node].type is ComponentType.VESSEL
    }
    assert len(selected_vessels) == 1
    assert graph.component_map()[next(iter(selected_vessels))].tag not in question.prompt
    assert (
        len(question.arguments["excluded_ids"])
        == len(
            [component for component in graph.components if component.type is ComponentType.VESSEL]
        )
        - 1
    )
    assert evaluate_oracle(graph, question.program, question.arguments).answer == question.answer
    assert validate_oracle(graph, question).ok


def test_v2_oracle_discovers_vessel_and_rejects_ambiguous_constraints() -> None:
    graph = build_competing_instrumentation(1300, random.Random(13))
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=183,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("route_instrument_control_valve_v2",),
    )
    assert question is not None
    assert "vessel_id" not in question.arguments
    ambiguous = {
        **question.arguments,
        "required_ids": [],
        "excluded_ids": [],
    }
    with pytest.raises(OracleArgumentError, match="select exactly one measured vessel"):
        evaluate_oracle(graph, question.program, ambiguous)
    with pytest.raises(OracleArgumentError, match="vessel_id is not an accepted argument"):
        evaluate_oracle(
            graph,
            question.program,
            {**question.arguments, "vessel_id": "hidden-vessel"},
        )
    selected_routes = [
        nodes
        for nodes, _ in enumerate_process_paths(
            graph,
            str(question.arguments["source_id"]),
            str(question.arguments["target_id"]),
        )
    ]
    vessel_ids = {
        component.id for component in graph.components if component.type is ComponentType.VESSEL
    }
    branch_answers = []
    for route in selected_routes:
        vessel_id = next(node for node in route if node in vessel_ids)
        route_marker = next(
            node
            for node in route
            if node in graph.component_map()
            and graph.component_map()[node].type is ComponentType.CONTROL_VALVE
        )
        arguments = {
            **question.arguments,
            "required_ids": [route_marker],
            "excluded_ids": sorted(vessel_ids - {vessel_id}),
        }
        v2 = evaluate_oracle(graph, "route_instrument_control_valve_v2", arguments)
        v1 = evaluate_oracle(
            graph,
            "route_instrument_control_valve",
            {**arguments, "vessel_id": vessel_id},
        )
        assert v2.answer == v1.answer
        assert vessel_id in v2.component_ids
        branch_answers.append((vessel_id, v2.answer))
    assert len({vessel for vessel, _ in branch_answers}) == 2
    assert len({answer for _, answer in branch_answers}) == 2
    assert len(question.edge_ids) >= 5
    contract = instrumentation_evidence_contract(graph, question.arguments)
    assert contract["accepted"]
    assert contract["process_only_is_ambiguous"]
    assert contract["route_conditions_select_one_vessel"]
    assert contract["typed_instrument_chain_complete"]


def test_signal_assignment_family_changes_only_the_control_signal_endpoint() -> None:
    graph = build_competing_instrumentation(1230, random.Random(7))
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=181,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("route_instrument_control_valve_v2",),
    )
    assert question is not None
    family = make_control_signal_position_family(graph, question)

    assert [state.position for state in family.states] == ["first", "middle", "last"]
    assert len({state.answer for state in family.states}) == 3
    assert all(state.question.prompt == question.prompt for state in family.states)
    assert all(
        [(component.id, component.tag, component.type) for component in state.graph.components]
        == [(component.id, component.tag, component.type) for component in graph.components]
        for state in family.states
    )
    assert all(state.graph.metadata == graph.metadata for state in family.states)
    for state in family.states:
        predictions = instrumentation_strategy_predictions(state.graph, state.question.arguments)
        contract = instrumentation_evidence_contract(state.graph, state.question.arguments)
        assert contract["accepted"]
        assert contract["typed_instrument_chain_complete"]
        assert isinstance(predictions["process_only"], tuple)
        if state.position == "first":
            assert predictions["first_valve_on_route"] == state.answer
        elif state.position == "middle":
            assert predictions["middle_valve_on_route"] == state.answer
        else:
            assert predictions["last_valve_on_route"] == state.answer
    process_edges = [edge for edge in graph.connections if edge.kind.value == "process_pipe"]
    measurements = [edge for edge in graph.connections if edge.kind.value == "measurement_link"]
    for state in family.states:
        assert [
            edge for edge in state.graph.connections if edge.kind.value == "process_pipe"
        ] == process_edges
        assert [
            edge for edge in state.graph.connections if edge.kind.value == "measurement_link"
        ] == measurements
        assert validate_graph(state.graph, spec=state.question).ok
        assert validate_oracle(state.graph, state.question).ok


def test_typed_svg_reconstruction_recovers_instrument_links_without_graph_metadata() -> None:
    graph = build_competing_instrumentation(1350, random.Random(3))
    artifacts = render_graph(
        graph,
        svg_width=2200,
        svg_height=1300,
        font_size=18,
        png_width=1600,
        png_height=950,
    )
    recovered, matches = audit_svg_typed_graph(graph, artifacts.svg_text)

    assert recovered.complete, recovered.issues
    assert matches
    branch_count = len(
        [component for component in graph.components if component.type is ComponentType.VESSEL]
    )
    assert sum(edge.kind == "measurement_link" for edge in recovered.edges) == branch_count
    assert sum(edge.kind == "control_signal" for edge in recovered.edges) == branch_count * 2


def test_typed_svg_audit_rejects_removed_control_signal() -> None:
    graph = build_competing_instrumentation(1450, random.Random(8))
    artifacts = render_graph(
        graph,
        svg_width=2700,
        svg_height=2100,
        font_size=18,
        png_width=1800,
        png_height=1400,
    )
    root = ET.fromstring(artifacts.svg_text)
    signal = next(
        element
        for element in root
        if element.tag.rsplit("}", 1)[-1] == "polyline"
        and element.attrib.get("stroke") == "#2563eb"
    )
    root.remove(signal)
    recovered, matches = audit_svg_typed_graph(graph, ET.tostring(root, encoding="unicode"))

    assert recovered.complete
    assert not matches


def test_branch_position_is_randomized_independently_of_tag_order() -> None:
    upper_vessels = []
    for seed in range(8):
        graph = build_competing_instrumentation(1500, random.Random(seed))
        hints = graph.metadata["layout_hints"]
        vessels = [c for c in graph.components if c.type is ComponentType.VESSEL]
        upper_vessels.append(min(vessels, key=lambda c: hints[c.id][1]).tag)

    assert len(set(upper_vessels)) > 1


def test_control_valve_tag_swap_is_pivotal_and_preserves_question_and_topology() -> None:
    graph = build_competing_instrumentation(1800, random.Random(13))
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=21,
        sample_index=0,
        grammar_profile="diagnostic_v3",
        allowed_programs=("route_instrument_control_valve_v2",),
    )
    assert question is not None

    family = make_control_valve_tag_reassignment_pair(graph, question)

    assert family.first.question.prompt == family.second.question.prompt
    assert family.first.question.arguments == family.second.question.arguments
    assert family.first.answer != family.second.answer
    assert family.first.graph.connections == family.second.graph.connections
    assert family.first.graph.junctions == family.second.graph.junctions
    assert family.first.graph.metadata == family.second.graph.metadata
    assert validate_graph(family.second.graph, spec=family.second.question).ok
    assert validate_oracle(family.first.graph, family.first.question).ok
    assert validate_oracle(family.second.graph, family.second.question).ok
