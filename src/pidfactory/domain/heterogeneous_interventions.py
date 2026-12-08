"""Controlled interventions for mixed process and instrument diagrams."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pidfactory.domain.graph import enumerate_process_paths, semantic_graph_hash
from pidfactory.domain.schema import ComponentType, DiagramGraph, EdgeKind, Endpoint
from pidfactory.oracle import AnswerType, QuestionSpec
from pidfactory.oracle_registry import evaluate_oracle


def _argument_ids(value: object) -> set[str]:
    if not isinstance(value, list | tuple):
        return set()
    return {str(item) for item in value}


@dataclass(frozen=True)
class TagReassignmentState:
    """One valid state of a control-valve tag reassignment intervention."""

    swapped: bool
    graph: DiagramGraph
    question: QuestionSpec
    answer: str
    graph_hash: str


@dataclass(frozen=True)
class TagReassignmentPair:
    """Matched answer-changing states with an identical question and topology."""

    first: TagReassignmentState
    second: TagReassignmentState
    reassigned_component_ids: tuple[str, str]


@dataclass(frozen=True)
class SignalAssignmentState:
    """One answer state in a controlled instrument-signal position family."""

    position: Literal["first", "middle", "last"]
    graph: DiagramGraph
    question: QuestionSpec
    answer: str
    graph_hash: str


@dataclass(frozen=True)
class SignalAssignmentFamily:
    """Matched signal reassignment states with identical process drawing and query."""

    states: tuple[SignalAssignmentState, ...]
    changed_signal_id: str
    route_valve_ids: tuple[str, ...]


def make_control_valve_tag_reassignment_pair(
    graph: DiagramGraph, question: QuestionSpec
) -> TagReassignmentPair:
    """Swap two visible control-valve tags while preserving the question text.

    This intervention changes only label-to-symbol assignments. The semantic
    process/instrument relationships, coordinates and question program remain
    fixed. It is suited to a model-facing question whose response identifies a
    control valve by its visible tag.
    """
    if question.program not in {
        "route_instrument_control_valve",
        "route_instrument_control_valve_v2",
    }:
        raise ValueError("tag reassignment requires the route_instrument_control_valve question")
    if question.answer_type is not AnswerType.TAG:
        raise ValueError("tag reassignment requires a tag-valued answer")
    valves = sorted(
        (item for item in graph.components if item.type is ComponentType.CONTROL_VALVE),
        key=lambda item: item.id,
    )
    answer_valve = next((item for item in valves if item.tag == question.answer), None)
    if answer_valve is None:
        raise ValueError("the oracle answer must identify a visible control-valve tag")
    source_id = str(question.arguments.get("source_id", ""))
    target_id = str(question.arguments.get("target_id", ""))
    vessel_id = str(question.arguments.get("vessel_id", ""))
    route_components = set()
    from pidfactory.domain.graph import enumerate_process_paths

    required = _argument_ids(question.arguments.get("required_ids", []))
    excluded = _argument_ids(question.arguments.get("excluded_ids", []))
    for nodes, _edges in enumerate_process_paths(graph, source_id, target_id, max_paths=4096):
        node_set = set(nodes)
        route_vessels = {
            node
            for node in nodes
            if node in graph.component_map()
            and graph.component_map()[node].type is ComponentType.VESSEL
        }
        if (
            required.issubset(node_set)
            and not excluded.intersection(node_set)
            and (not vessel_id or vessel_id in node_set)
            and len(route_vessels) == 1
        ):
            route_components.update(nodes)
    alternatives = [
        item for item in valves if item.id != answer_valve.id and item.id in route_components
    ]
    if not alternatives:
        raise ValueError("the selected route must contain a competing control-valve tag")
    decoy_valve = alternatives[0]
    swapped_tags = {
        answer_valve.id: decoy_valve.tag,
        decoy_valve.id: answer_valve.tag,
    }
    swapped_components = tuple(
        component.model_copy(update={"tag": swapped_tags[component.id]})
        if component.id in swapped_tags
        else component
        for component in graph.components
    )
    swapped_graph = graph.model_copy(update={"components": swapped_components})
    result = evaluate_oracle(swapped_graph, question.program, question.arguments)
    if not isinstance(result.answer, str):
        raise ValueError("tag reassignment oracle returned a non-string answer")
    if result.answer == question.answer:
        raise ValueError("tag swap did not change the answer; refusing a non-pivotal family")

    swapped_question = question.model_copy(
        update={
            "answer": result.answer,
            "accepted_answers": (result.answer,),
            "solution": "Follow the same visible process and instrument relationships, then read the reassigned control-valve tag.",
            "component_ids": result.component_ids,
            "edge_ids": result.edge_ids,
        }
    )
    first = TagReassignmentState(
        False, graph, question, str(question.answer), semantic_graph_hash(graph)
    )
    second = TagReassignmentState(
        True, swapped_graph, swapped_question, result.answer, semantic_graph_hash(swapped_graph)
    )
    return TagReassignmentPair(first, second, (answer_valve.id, decoy_valve.id))


def make_control_signal_position_family(
    graph: DiagramGraph, question: QuestionSpec
) -> SignalAssignmentFamily:
    """Move one controller output among first/middle/last valves on its route.

    Component tags, process edges, measurement links, geometry hints, and exact
    question wording remain fixed. The only semantic edit is the target port of
    one controller signal; each answer is recomputed by the executable oracle.
    """
    if (
        question.program
        not in {"route_instrument_control_valve", "route_instrument_control_valve_v2"}
        or question.answer_type is not AnswerType.TAG
    ):
        raise ValueError("signal-position family requires a tag-valued route/instrument question")
    answer_valve = next(
        (
            item
            for item in graph.components
            if item.type is ComponentType.CONTROL_VALVE and item.tag == question.answer
        ),
        None,
    )
    if answer_valve is None:
        raise ValueError("question answer does not name a control valve in the graph")
    arguments = question.arguments
    source_id, target_id = str(arguments["source_id"]), str(arguments["target_id"])
    vessel_id = str(arguments.get("vessel_id", ""))
    required = _argument_ids(arguments.get("required_ids", []))
    excluded = _argument_ids(arguments.get("excluded_ids", []))
    components = graph.component_map()
    selected_routes = [
        nodes
        for nodes, _edges in enumerate_process_paths(graph, source_id, target_id, max_paths=4096)
        if required.issubset(nodes)
        and not excluded.intersection(nodes)
        and (not vessel_id or vessel_id in nodes)
        and sum(
            components[node].type is ComponentType.VESSEL for node in nodes if node in components
        )
        == 1
    ]
    if len(selected_routes) != 1:
        raise ValueError("signal-position family requires one uniquely selected process route")
    route = selected_routes[0]
    route_valves = [
        component_id
        for component_id in route
        if component_id in components
        and components[component_id].type is ComponentType.CONTROL_VALVE
    ]
    if len(route_valves) < 3:
        raise ValueError("at least three control valves are required for first/middle/last states")
    if answer_valve.id not in route_valves:
        raise ValueError("oracle answer valve is not on the selected route")

    positions = {
        "first": route_valves[0],
        "middle": route_valves[(len(route_valves) - 1) // 2],
        "last": route_valves[-1],
    }
    if len(set(positions.values())) != 3:
        raise ValueError("selected route does not have three distinct first/middle/last valves")
    signal_edges = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(edge.target) == answer_valve.id
    ]
    if len(signal_edges) != 1:
        raise ValueError("answer valve must have exactly one visible controller signal")
    signal = signal_edges[0]
    states: list[SignalAssignmentState] = []
    for position in ("first", "middle", "last"):
        valve_id = positions[position]
        target_port = next(
            (
                port
                for port in graph.component_map()[valve_id].ports
                if port.role.value == "signal_in"
            ),
            None,
        )
        if target_port is None:
            raise ValueError(f"{valve_id} has no visible signal input port")
        new_signal = signal.model_copy(update={"target": Endpoint(kind="port", id=target_port.id)})
        changed_graph = graph.model_copy(
            update={
                "connections": tuple(
                    new_signal if edge.id == signal.id else edge for edge in graph.connections
                )
            }
        ).with_computed_occupancy()
        result = evaluate_oracle(changed_graph, question.program, question.arguments)
        if not isinstance(result.answer, str):
            raise ValueError("instrument oracle returned a non-tag response")
        changed_question = question.model_copy(
            update={
                "answer": result.answer,
                "accepted_answers": (result.answer,),
                "component_ids": result.component_ids,
                "edge_ids": result.edge_ids,
                "solution": "Follow the visible measurement and control-signal relationships to identify the associated valve.",
            }
        )
        states.append(
            SignalAssignmentState(
                position=position,
                graph=changed_graph,
                question=changed_question,
                answer=result.answer,
                graph_hash=semantic_graph_hash(changed_graph),
            )
        )
    if len({state.answer for state in states}) != 3:
        raise ValueError(
            "first/middle/last signal interventions must produce three distinct answers"
        )
    if any(state.question.prompt != question.prompt for state in states):
        raise ValueError("signal intervention changed the question wording")
    return SignalAssignmentFamily(tuple(states), signal.id, tuple(route_valves))
