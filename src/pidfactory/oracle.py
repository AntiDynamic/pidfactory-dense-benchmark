"""Graph-grounded question generation and typed answer derivation.

Every question is produced from the semantic graph and answered by an executable
program over typed process/signal projections. No language model and no OCR is
used as an answer source.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from enum import StrEnum
from functools import partial
from itertools import combinations
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pidfactory.domain.graph import (
    count_components,
    direct_connection,
    enumerate_process_paths,
    enumerate_process_paths_bounded,
    find_process_path,
    outgoing_process_degree,
    process_predecessors,
    reachable,
    reachable_by_enumeration,
)
from pidfactory.domain.schema import (
    Component,
    ComponentType,
    DiagramGraph,
    EdgeKind,
    PatternId,
    QuestionFamily,
)
from pidfactory.domain.seeding import stage_rng

QUESTION_TEMPLATE_VERSION = "m19_3_neutral_crossing_v2"


class AnswerType(StrEnum):
    BOOLEAN = "boolean"
    INTEGER = "integer"
    TAG = "tag"
    TAG_SEQUENCE = "tag_sequence"


ScalarAnswer = bool | int | str


class QuestionSpec(BaseModel):
    """A fully grounded question with an executable oracle program."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    family: QuestionFamily
    prompt: str
    answer: ScalarAnswer
    answer_type: AnswerType
    accepted_answers: tuple[ScalarAnswer, ...]
    solution: str
    program: str
    arguments: dict[str, object] = Field(default_factory=dict)
    component_ids: tuple[str, ...] = ()
    edge_ids: tuple[str, ...] = ()
    difficulty: dict[str, int] = Field(default_factory=dict)

    def grounding_dict(self) -> dict[str, object]:
        """Return the serializable oracle/evidence portion of the question."""
        return {
            "family": self.family.value,
            "program": self.program,
            "arguments": self.arguments,
            "component_ids": list(self.component_ids),
            "edge_ids": list(self.edge_ids),
            "difficulty": dict(self.difficulty),
        }


def _components_of(graph: DiagramGraph, component_type: ComponentType) -> list[Component]:
    return sorted(
        (component for component in graph.components if component.type is component_type),
        key=lambda item: item.id,
    )


def _component_by_id(graph: DiagramGraph, component_id: str) -> Component | None:
    return graph.component_map().get(component_id)


def _difficulty(
    graph: DiagramGraph,
    *,
    hops: int = 1,
    instrument_steps: int = 0,
    crossings: int | None = None,
) -> dict[str, int]:
    raw_crossings = graph.metadata.get("crossing_ids", [])
    crossing_count = (
        crossings
        if crossings is not None
        else len(raw_crossings)
        if isinstance(raw_crossings, list)
        else 0
    )
    process_edges = [
        connection for connection in graph.connections if connection.kind is EdgeKind.PROCESS_PIPE
    ]
    owner_out_degree: dict[str, int] = {}
    for connection in process_edges:
        owner = graph.endpoint_owner_id(connection.source)
        owner_out_degree[owner] = owner_out_degree.get(owner, 0) + 1
    structural_complexity = 1 + len(graph.junctions) + max(owner_out_degree.values(), default=0)
    return {
        "hops": hops,
        "relevant_branches": sum(
            1
            for connection in process_edges
            if connection.service in {"upper branch", "lower branch", "main route", "bypass route"}
        ),
        "crossings": crossing_count,
        "label_density": len(graph.components) + len(graph.junctions),
        "instrument_steps": instrument_steps,
        "number_of_candidate_answers": len(graph.components),
        "structural_complexity": structural_complexity,
    }


def _spec(
    *,
    family: QuestionFamily,
    prompt: str,
    answer: ScalarAnswer,
    answer_type: AnswerType,
    solution: str,
    program: str,
    arguments: dict[str, object],
    component_ids: tuple[str, ...] = (),
    edge_ids: tuple[str, ...] = (),
    difficulty: dict[str, int] | None = None,
) -> QuestionSpec:
    return QuestionSpec(
        family=family,
        prompt=prompt,
        answer=answer,
        answer_type=answer_type,
        accepted_answers=(answer,),
        solution=solution,
        program=program,
        arguments=arguments,
        component_ids=component_ids,
        edge_ids=edge_ids,
        difficulty=difficulty or {},
    )


def make_count(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Generate an object-count question for a visible component type."""
    choices = [
        (ComponentType.PUMP, "pumps"),
        (ComponentType.VALVE, "plain valves"),
        (ComponentType.VESSEL, "vessels"),
        (ComponentType.EXCHANGER, "exchangers"),
        (ComponentType.CONTROL_VALVE, "control valves"),
    ]
    candidates = [
        (component_type, label)
        for component_type, label in choices
        if count_components(graph, component_type) > 0
    ]
    if not candidates:
        return None
    component_type, label = rng.choice(candidates)
    count = count_components(graph, component_type)
    ids = tuple(component.id for component in _components_of(graph, component_type))
    return _spec(
        family=QuestionFamily.COUNT,
        prompt=f"How many {label} are drawn on this schematic?",
        answer=count,
        answer_type=AnswerType.INTEGER,
        solution=f"The drawing contains {count} depicted {label}.",
        program="count_components",
        arguments={"component_type": component_type.value},
        component_ids=ids,
        difficulty=_difficulty(graph),
    )


def make_tag(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Generate a tag-grounding question from a process predecessor."""
    pumps = _components_of(graph, ComponentType.PUMP)
    if not pumps:
        return None
    pump = rng.choice(pumps)
    predecessors = sorted(
        (
            node_id
            for node_id in process_predecessors(graph, pump.id)
            if node_id in graph.component_map()
        ),
        key=str,
    )
    if not predecessors:
        return None
    source = _component_by_id(graph, predecessors[0])
    if source is None:
        return None
    return _spec(
        family=QuestionFamily.TAG,
        prompt=(
            f"What tag is printed on the component directly upstream of pump "
            f"{pump.tag} along the depicted process pipe?"
        ),
        answer=source.tag,
        answer_type=AnswerType.TAG,
        solution=f"The process pipe immediately feeding {pump.tag} leaves {source.tag}.",
        program="tag_of_process_predecessor",
        arguments={"pump_id": pump.id},
        component_ids=(pump.id, source.id),
        difficulty=_difficulty(graph, hops=1),
    )


def make_direct(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Generate a directly-connected question (positive or negative)."""
    components = sorted(graph.components, key=lambda item: item.id)
    if len(components) < 2:
        return None
    want_positive = target_answer if target_answer is not None else rng.random() < 0.5
    pipes = [
        connection for connection in graph.connections if connection.kind is EdgeKind.PROCESS_PIPE
    ]
    positive_pairs = [
        (
            graph.endpoint_owner_id(connection.source),
            graph.endpoint_owner_id(connection.target),
            connection.id,
        )
        for connection in pipes
        if graph.endpoint_owner_id(connection.source) in graph.component_map()
        and graph.endpoint_owner_id(connection.target) in graph.component_map()
    ]
    if want_positive and not positive_pairs:
        return None
    if want_positive:
        source_id, target_id, edge_id = rng.choice(positive_pairs)
        answer = True
        solution = (
            f"A single depicted process pipe ({edge_id}) joins {source_id} and {target_id} "
            "directly, without an intermediate component."
        )
    else:
        all_ids = [component.id for component in components]
        negative_pairs = [
            (source_id, target_id)
            for index, source_id in enumerate(all_ids)
            for target_id in all_ids[index + 1 :]
            if not direct_connection(graph, source_id, target_id)
        ]
        if not negative_pairs:
            return None
        source_id, target_id = rng.choice(negative_pairs)
        answer = False
        edge_id = ""
        solution = (
            f"No single depicted process pipe joins {source_id} and {target_id} directly; "
            "they are separated by other components or junctions."
        )
    source = graph.component_map()[source_id]
    target = graph.component_map()[target_id]
    edge_ids = (edge_id,) if edge_id else ()
    return _spec(
        family=QuestionFamily.DIRECT,
        prompt=(
            f"Is {source.tag} directly joined to {target.tag} by a single drawn "
            "process pipe (with no component in between)?"
        ),
        answer=answer,
        answer_type=AnswerType.BOOLEAN,
        solution=solution,
        program="direct_process_connection",
        arguments={"node_a": source_id, "node_b": target_id},
        component_ids=(source_id, target_id),
        edge_ids=edge_ids,
        difficulty=_difficulty(graph),
    )


def make_path(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Generate a directed process-reachability question."""
    inlets = _components_of(graph, ComponentType.INLET)
    outlets = _components_of(graph, ComponentType.OUTLET)
    if not inlets or not outlets:
        return None
    want_positive = target_answer if target_answer is not None else rng.random() < 0.5
    if want_positive:
        source = rng.choice(inlets)
        targets = [outlet for outlet in outlets if reachable(graph, source.id, outlet.id)]
        if not targets:
            return None
        target = rng.choice(targets)
        answer = True
    else:
        pairs = [
            (source, target)
            for source in inlets
            for target in outlets
            if not reachable(graph, source.id, target.id)
        ]
        if not pairs:
            return None
        source, target = rng.choice(pairs)
        answer = False
    if reachable(graph, source.id, target.id) != reachable_by_enumeration(
        graph, source.id, target.id
    ):
        return None
    return _spec(
        family=QuestionFamily.PATH,
        prompt=(
            f"Following the drawn design-direction arrows, does a process-piping route "
            f"exist from {source.tag} to {target.tag}?"
        ),
        answer=answer,
        answer_type=AnswerType.BOOLEAN,
        solution=(
            f"The depicted solid process-pipe network {'does' if answer else 'does not'} "
            f"provide a directed route from {source.tag} to {target.tag}. "
            "Signal and measurement lines are not process pipes."
        ),
        program="reachable_process",
        arguments={"source_id": source.id, "target_id": target.id},
        component_ids=(source.id, target.id),
        difficulty=_difficulty(graph, hops=3),
    )


def make_port_aware_path(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Ask about reachability using exact boundary ports and internal circuits."""
    from pidfactory.domain.schema import PortMedium, PortRole
    from pidfactory.oracle_registry import evaluate_oracle

    inlets = sorted(
        (item for item in graph.components if item.type is ComponentType.INLET),
        key=lambda item: item.id,
    )
    outlets = sorted(
        (item for item in graph.components if item.type is ComponentType.OUTLET),
        key=lambda item: item.id,
    )
    pairs = [
        (source, source_port, target, target_port)
        for source in inlets
        for source_port in source.ports
        if source_port.medium is PortMedium.PROCESS and source_port.role is PortRole.PROCESS_OUT
        for target in outlets
        for target_port in target.ports
        if target_port.medium is PortMedium.PROCESS and target_port.role is PortRole.PROCESS_IN
    ]
    if not pairs:
        return None
    rng.shuffle(pairs)
    candidates: list[tuple[Component, str, Component, str, bool, Any]] = []
    for source, source_port, target, target_port in pairs:
        arguments = {
            "source_port_id": source_port.id,
            "target_port_id": target_port.id,
        }
        result = evaluate_oracle(graph, "port_aware_process_reachable", arguments)
        if isinstance(result.answer, bool) and (
            target_answer is None or result.answer is target_answer
        ):
            candidates.append(
                (source, source_port.id, target, target_port.id, result.answer, result)
            )
    if not candidates:
        return None
    source_component, source_port_id, target_component, target_port_id, answer, result = rng.choice(
        candidates
    )
    return _spec(
        family=QuestionFamily.PATH,
        prompt=(
            f"Following the solid process lines and the equipment's depicted circuit connections, "
            f"can the route from boundary {source_component.tag} reach boundary {target_component.tag}?"
        ),
        answer=answer,
        answer_type=AnswerType.BOOLEAN,
        solution=(
            f"The port-aware process network {'does' if answer else 'does not'} connect "
            f"{source_component.tag} to {target_component.tag}. Utility, measurement and control relationships "
            "are not process-route edges."
        ),
        program="port_aware_process_reachable",
        arguments={"source_port_id": source_port_id, "target_port_id": target_port_id},
        component_ids=result.component_ids,
        edge_ids=result.edge_ids,
        difficulty=_difficulty(graph, hops=max(1, len(result.edge_ids))),
    )


def make_industrial_instrument_question(
    graph: DiagramGraph, rng: random.Random
) -> QuestionSpec | None:
    """Build a hard route-plus-instrument question with plausible valve distractors."""
    from pidfactory.domain.port_graph import enumerate_port_process_paths
    from pidfactory.oracle_registry import OracleArgumentError, evaluate_oracle

    inlets = [item for item in graph.components if item.type is ComponentType.INLET]
    outlets = [item for item in graph.components if item.type is ComponentType.OUTLET]
    exchangers = [item for item in graph.components if item.type is ComponentType.EXCHANGER]
    pumps = [item for item in graph.components if item.type is ComponentType.PUMP]
    candidates: list[dict[str, Any]] = []
    for source in inlets:
        source_port = next(
            (
                port
                for port in source.ports
                if port.medium.value == "process" and port.role.value == "process_out"
            ),
            None,
        )
        if source_port is None:
            continue
        for target in outlets:
            target_port = next(
                (
                    port
                    for port in target.ports
                    if port.medium.value == "process" and port.role.value == "process_in"
                ),
                None,
            )
            if target_port is None:
                continue
            routes = enumerate_port_process_paths(graph, source_port.id, target_port.id)
            if not routes.complete or not routes.paths:
                continue
            for required in exchangers:
                for excluded in pumps:
                    arguments: dict[str, object] = {
                        "source_port_id": source_port.id,
                        "target_port_id": target_port.id,
                        "required_ids": [required.id],
                        "excluded_ids": [excluded.id],
                        "vessel_after_id": required.id,
                    }
                    try:
                        result = evaluate_oracle(
                            graph,
                            "port_aware_route_instrument_control_valve",
                            arguments,
                        )
                    except OracleArgumentError:
                        continue
                    if not isinstance(result.answer, str):
                        continue
                    required_set, excluded_set = {required.id}, {excluded.id}
                    eligible_paths = []
                    for path in routes.paths:
                        owners = {
                            graph.port_map()[node].component_id
                            if node in graph.port_map()
                            else node
                            for node in path.nodes
                        }
                        if required_set.issubset(owners) and not excluded_set.intersection(owners):
                            eligible_paths.append((path, owners))
                    route_control_valves = {
                        owner
                        for _, owners in eligible_paths
                        for owner in owners
                        if graph.component_map().get(owner) is not None
                        and graph.component_map()[owner].type is ComponentType.CONTROL_VALVE
                    }
                    if len(route_control_valves) < 2:
                        continue
                    # Keep only questions with a real visual choice: at least two
                    # control valves appear on qualifying process routes. Prefer
                    # questions with more qualifying alternatives and distractors.
                    route_hops = max(
                        (
                            len(path.connection_ids) + len(path.transition_ids)
                            for path, _ in eligible_paths
                        ),
                        default=0,
                    )
                    route_nodes = {
                        node
                        for path, owners in eligible_paths
                        for node in (*path.nodes, *owners)
                    }
                    relevant_branches = sum(
                        1
                        for junction_id in graph.junction_map()
                        if junction_id in route_nodes
                        and outgoing_process_degree(graph, junction_id) > 1
                    )
                    all_control_valves = sum(
                        item.type is ComponentType.CONTROL_VALVE for item in graph.components
                    )
                    candidates.append(
                        {
                            "arguments": arguments,
                            "answer": result.answer,
                            "component_ids": result.component_ids,
                            "edge_ids": result.edge_ids,
                            "eligible_route_count": len(eligible_paths),
                            "route_control_valve_candidates": len(route_control_valves),
                            "route_hops": route_hops,
                            "relevant_branches": relevant_branches,
                            "all_control_valves": all_control_valves,
                            "source": source,
                            "target": target,
                            "required": required,
                            "excluded": excluded,
                        }
                    )
    if not candidates:
        return None
    best_rank = max(
        (
            item["eligible_route_count"],
            item["route_control_valve_candidates"],
            item["route_hops"],
            item["all_control_valves"],
        )
        for item in candidates
    )
    hardest = [
        item
        for item in candidates
        if (
            item["eligible_route_count"],
            item["route_control_valve_candidates"],
            item["route_hops"],
            item["all_control_valves"],
        )
        == best_rank
    ]
    selected = rng.choice(hardest)
    source = selected["source"]
    target = selected["target"]
    required = selected["required"]
    excluded = selected["excluded"]
    prompt = rng.choice(
        (
            f"Follow the arrowed process piping from boundary {source.tag} to boundary "
            f"{target.tag}. Consider only routes that pass through {required.tag} and avoid "
            f"{excluded.tag}. On a qualifying route, find the first vessel downstream of "
            f"{required.tag}, then trace its measurement to the controller and that "
            "controller's signal to the control valve. What is the valve tag?",
            f"Restrict the directed process routes from {source.tag} to {target.tag} to those "
            f"that include {required.tag} but exclude {excluded.tag}. Which control valve is "
            f"connected to the controller receiving the measurement from the first vessel "
            f"downstream of {required.tag} on those routes? Give its tag.",
            f"Starting at {source.tag}, trace the solid process route to {target.tag}, keeping "
            f"{required.tag} and avoiding {excluded.tag}. Identify the first downstream vessel "
            "after the required exchanger. Follow its measurement link to the controller and "
            "the control signal to the final valve. Which valve tag do you reach?",
        )
    )
    return _spec(
        family=QuestionFamily.INSTRUMENT,
        prompt=prompt,
        answer=selected["answer"],
        answer_type=AnswerType.TAG,
        solution=(
            "Filter the depicted directed process routes by the required and excluded "
            "equipment, identify the first vessel downstream of the required exchanger "
            "on those routes, then follow its measurement and control-signal connections "
            "to the displayed control-valve tag."
        ),
        program="port_aware_route_instrument_control_valve",
        arguments=selected["arguments"],
        component_ids=selected["component_ids"],
        edge_ids=selected["edge_ids"],
        difficulty={
            "hops": selected["route_hops"],
            "relevant_branches": selected["relevant_branches"],
            "eligible_route_count": selected["eligible_route_count"],
            "crossings": 0,
            "label_density": len(graph.components) + len(graph.junctions),
            "instrument_steps": 3,
            "required_entities": 1,
            "excluded_entities": 1,
            "logical_constraints": 2,
            "number_of_candidate_answers": selected["all_control_valves"],
            "route_control_valve_candidates": selected["route_control_valve_candidates"],
        },
    )


def make_shortest_route_length(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Ask for process-pipe segment count on the shortest depicted route."""
    inlets = _components_of(graph, ComponentType.INLET)
    outlets = _components_of(graph, ComponentType.OUTLET)
    pairs = [
        (source, target)
        for source in inlets
        for target in outlets
        if reachable(graph, source.id, target.id)
    ]
    if not pairs:
        return None
    source, target = rng.choice(pairs)
    route = find_process_path(graph, source.id, target.id)
    if route is None:
        return None
    distance = len(route[1])
    return _spec(
        family=QuestionFamily.PATH,
        prompt=(
            f"On the shortest depicted process-piping route following the arrows, "
            f"how many pipe segments connect {source.tag} to {target.tag}? Give an integer."
        ),
        answer=distance,
        answer_type=AnswerType.INTEGER,
        solution=f"The shortest directed route uses {distance} process-pipe segments.",
        program="shortest_process_route_length",
        arguments={"source_id": source.id, "target_id": target.id},
        component_ids=tuple(route[0]),
        edge_ids=tuple(route[1]),
        difficulty=_difficulty(graph, hops=distance),
    )


def _route_pairs(
    graph: DiagramGraph,
) -> list[tuple[Component, Component, list[tuple[list[str], list[str]]]]]:
    """Return small bounded inlet/outlet route sets for question construction."""
    routes: list[tuple[Component, Component, list[tuple[list[str], list[str]]]]] = []
    for source in _components_of(graph, ComponentType.INLET):
        for target in _components_of(graph, ComponentType.OUTLET):
            enumeration = enumerate_process_paths_bounded(graph, source.id, target.id, max_paths=64)
            if enumeration.routes and enumeration.complete:
                routes.append((source, target, list(enumeration.routes)))
    return routes


def make_required_avoiding(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Ask for a directed process route that requires one item and avoids another."""
    candidates: list[
        tuple[
            Component,
            Component,
            Component,
            Component,
            bool,
            list[tuple[list[str], list[str]]],
        ]
    ] = []
    composition = graph.metadata.get("composition_contract")
    role_ids = composition.get("role_ids") if isinstance(composition, dict) else None
    if isinstance(role_ids, dict):
        required_id = role_ids.get("required_exchanger")
        positive_avoid_id = role_ids.get("branch_exclusion")
        negative_avoid_id = role_ids.get("shared_exclusion")
        components = graph.component_map()
        required = components.get(required_id) if isinstance(required_id, str) else None
        wanted = target_answer if target_answer is not None else rng.choice((True, False))
        excluded_id = positive_avoid_id if wanted else negative_avoid_id
        excluded = components.get(excluded_id) if isinstance(excluded_id, str) else None
        route_pairs = _route_pairs(graph)
        if required is not None and excluded is not None and route_pairs:
            source, target, routes = route_pairs[0]
            result = any(
                required.id in route[0] and excluded.id not in route[0] for route in routes
            )
            if result is wanted:
                candidates.append((source, target, required, excluded, result, routes))
    else:
        for source, target, routes in _route_pairs(graph):
            for required in graph.components:
                if required.type in {ComponentType.INLET, ComponentType.OUTLET}:
                    continue
                for excluded in graph.components:
                    if excluded.id == required.id or excluded.type in {
                        ComponentType.INLET,
                        ComponentType.OUTLET,
                    }:
                        continue
                    if not any(required.id in route[0] for route in routes):
                        continue
                    result = any(
                        required.id in route[0] and excluded.id not in route[0] for route in routes
                    )
                    if target_answer is not None and result is not target_answer:
                        continue
                    candidates.append((source, target, required, excluded, result, routes))
    if not candidates:
        return None
    source, target, required, excluded, answer, routes = rng.choice(candidates)
    node_ids = tuple(sorted({node for route in routes for node in route[0]}))
    edge_ids = tuple(sorted({edge for route in routes for edge in route[1]}))
    return _spec(
        family=QuestionFamily.BRANCH,
        prompt=(
            f"Is there a directed process-piping route from {source.tag} to {target.tag} "
            f"that passes through {required.tag} and avoids {excluded.tag}?"
        ),
        answer=answer,
        answer_type=AnswerType.BOOLEAN,
        solution=(
            f"A directed route {'exists' if answer else 'does not exist'} that passes through "
            f"{required.tag} and avoids {excluded.tag}."
        ),
        program="reachable_requiring_avoiding",
        arguments={
            "source_id": source.id,
            "target_id": target.id,
            "required_id": required.id,
            "avoid_id": excluded.id,
        },
        component_ids=(*node_ids, required.id, excluded.id),
        edge_ids=edge_ids,
        difficulty=_difficulty(graph, hops=max(len(route[1]) for route in routes)),
    )


def make_multi_constraint_route_question(
    graph: DiagramGraph,
    *,
    source_id: str,
    target_id: str,
    required_ids: tuple[str, ...],
    excluded_ids: tuple[str, ...],
) -> QuestionSpec:
    """Build one exact multi-constraint route question from explicit graph entities."""
    from pidfactory.oracle_registry import evaluate_oracle

    components = graph.component_map()
    source = components.get(source_id)
    target = components.get(target_id)
    if source is None or source.type is not ComponentType.INLET:
        raise ValueError("source_id must identify a visible inlet component")
    if target is None or target.type is not ComponentType.OUTLET:
        raise ValueError("target_id must identify a visible outlet component")
    if not required_ids or not excluded_ids:
        raise ValueError("at least one required and one excluded component are required")
    required = [components.get(node_id) for node_id in required_ids]
    excluded = [components.get(node_id) for node_id in excluded_ids]
    if any(item is None for item in (*required, *excluded)):
        raise ValueError("all route constraints must identify visible process components")

    arguments: dict[str, object] = {
        "source_id": source_id,
        "target_id": target_id,
        "required_ids": list(required_ids),
        "excluded_ids": list(excluded_ids),
    }
    result = evaluate_oracle(graph, "multi_constraint_route_exists", arguments)
    route_enumeration = enumerate_process_paths_bounded(graph, source_id, target_id, max_paths=4096)
    if not route_enumeration.complete:
        raise ValueError("route set exceeds the supported question-construction bound")
    routes = list(route_enumeration.routes)
    constrained_tags = [item.tag for item in required if item is not None]
    excluded_tags = [item.tag for item in excluded if item is not None]

    def phrase(items: list[str]) -> str:
        if len(items) == 1:
            return items[0]
        return f"{', '.join(items[:-1])} and {items[-1]}"

    prompt = (
        f"Does any directed process-piping route from {source.tag} to {target.tag} pass through "
        f"{phrase(constrained_tags)} while avoiding {phrase(excluded_tags)}?"
    )
    required_set = set(required_ids)
    excluded_set = set(excluded_ids)
    permitted_routes = [
        (nodes, edges)
        for nodes, edges in routes
        if required_set.issubset(nodes) and not excluded_set.intersection(nodes)
    ]
    answer = bool(permitted_routes)
    route_depth = max((len(edges) for _, edges in routes), default=0)
    route_nodes = {node for nodes, _ in routes for node in nodes}
    relevant_branches = sum(
        1
        for junction_id in graph.junction_map()
        if junction_id in route_nodes and outgoing_process_degree(graph, junction_id) > 1
    )
    critical_exclusions = sum(
        any(
            required_set.issubset(nodes) and not (excluded_set - {removed_id}).intersection(nodes)
            for nodes, _ in routes
        )
        != answer
        for removed_id in excluded_ids
    )
    solution = (
        f"A route {'does' if answer else 'does not'} satisfy all required and excluded-component "
        f"conditions across {len(routes)} depicted directed alternatives."
    )
    return _spec(
        family=QuestionFamily.BRANCH,
        prompt=prompt,
        answer=answer,
        answer_type=AnswerType.BOOLEAN,
        solution=solution,
        program="multi_constraint_route_exists",
        arguments=arguments,
        component_ids=tuple(result.component_ids),
        edge_ids=tuple(result.edge_ids),
        difficulty={
            **_difficulty(graph, hops=route_depth),
            "relevant_branches": relevant_branches,
            "required_entities": len(required_ids),
            "excluded_entities": len(excluded_ids),
            "candidate_routes": len(routes),
            "permitted_routes": len(permitted_routes),
            "logical_constraints": len(required_ids) + len(excluded_ids),
            "individually_critical_exclusions": critical_exclusions,
        },
    )


def make_constrained_route_count_question(
    graph: DiagramGraph,
    *,
    source_id: str,
    target_id: str,
    required_ids: tuple[str, ...] = (),
    excluded_ids: tuple[str, ...] = (),
) -> QuestionSpec:
    """Ask for the exact number of directed routes matching entity constraints."""
    from pidfactory.oracle_registry import evaluate_oracle

    components = graph.component_map()
    source = components.get(source_id)
    target = components.get(target_id)
    if source is None or source.type is not ComponentType.INLET:
        raise ValueError("source_id must identify a visible inlet component")
    if target is None or target.type is not ComponentType.OUTLET:
        raise ValueError("target_id must identify a visible outlet component")
    if set(required_ids) & set(excluded_ids):
        raise ValueError("an entity cannot be both required and excluded")
    required = [components.get(node_id) for node_id in required_ids]
    excluded = [components.get(node_id) for node_id in excluded_ids]
    if any(item is None for item in (*required, *excluded)):
        raise ValueError("all route constraints must identify visible process components")
    arguments: dict[str, object] = {
        "source_id": source_id,
        "target_id": target_id,
        "required_ids": list(required_ids),
        "excluded_ids": list(excluded_ids),
    }
    result = evaluate_oracle(graph, "count_constrained_process_routes", arguments)
    route_enumeration = enumerate_process_paths_bounded(graph, source_id, target_id, max_paths=4096)
    if not route_enumeration.complete:
        raise ValueError("route set exceeds the supported question-construction bound")
    routes = list(route_enumeration.routes)
    required_tags = [item.tag for item in required if item is not None]
    excluded_tags = [item.tag for item in excluded if item is not None]
    prompt = f"How many directed process-piping routes connect {source.tag} to {target.tag}"
    if required_tags:
        prompt += f" and pass through {_join_tags(required_tags)}"
    if excluded_tags:
        prompt += f" while avoiding {_join_tags(excluded_tags)}"
    prompt += "?"
    answer = int(result.answer)
    accepted_count = sum(
        set(required_ids).issubset(nodes) and not set(excluded_ids).intersection(nodes)
        for nodes, _ in routes
    )
    if accepted_count != answer:
        raise ValueError("route count question construction disagrees with its oracle")
    route_nodes = {node for nodes, _ in routes for node in nodes}
    relevant_branches = sum(
        1
        for junction_id in graph.junction_map()
        if junction_id in route_nodes and outgoing_process_degree(graph, junction_id) > 1
    )
    return _spec(
        family=QuestionFamily.BRANCH,
        prompt=prompt,
        answer=answer,
        answer_type=AnswerType.INTEGER,
        solution=f"Exactly {answer} directed routes satisfy the stated component constraints.",
        program="count_constrained_process_routes",
        arguments=arguments,
        component_ids=tuple(result.component_ids),
        edge_ids=tuple(result.edge_ids),
        difficulty={
            **_difficulty(graph, hops=max((len(edges) for _, edges in routes), default=0)),
            "relevant_branches": relevant_branches,
            "candidate_routes": len(routes),
            "permitted_routes": answer,
            "required_entities": len(required_ids),
            "excluded_entities": len(excluded_ids),
            "logical_constraints": len(required_ids) + len(excluded_ids),
        },
    )


def _join_tags(tags: list[str]) -> str:
    if len(tags) == 1:
        return tags[0]
    return f"{', '.join(tags[:-1])} and {tags[-1]}"


def make_constrained_route_count(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Generate a bounded route-count question with up to two exclusions."""
    candidates: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = []
    process_components = [
        item
        for item in graph.components
        if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    for source, target, routes in _route_pairs(graph):
        for required in process_components:
            if not any(required.id in nodes for nodes, _ in routes):
                continue
            pool = [item.id for item in process_components if item.id != required.id]
            exclusion_sets = [(), *((item,) for item in pool)]
            exclusion_sets.extend(combinations(pool, 2))
            candidates.extend(
                (source.id, target.id, (required.id,), tuple(excluded))
                for excluded in exclusion_sets
            )
    if not candidates:
        return None
    source_id, target_id, required_ids, excluded_ids = rng.choice(candidates)
    return make_constrained_route_count_question(
        graph,
        source_id=source_id,
        target_id=target_id,
        required_ids=required_ids,
        excluded_ids=excluded_ids,
    )


def make_multi_constraint_route(
    graph: DiagramGraph,
    rng: random.Random,
    *,
    target_answer: bool | None = None,
) -> QuestionSpec | None:
    """Select a two-exclusion question, preferring jointly necessary negatives."""
    candidates: list[tuple[str, str, str, str, str]] = []
    components = [
        item
        for item in graph.components
        if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    for source, target, routes in _route_pairs(graph):
        for required in components:
            if not any(required.id in nodes for nodes, _ in routes):
                continue
            possible_exclusions = [item for item in components if item.id != required.id]
            for first, second in combinations(possible_exclusions, 2):
                constraints = {first.id, second.id}
                matching_routes = [
                    (nodes, edges)
                    for nodes, edges in routes
                    if required.id in nodes and not constraints.intersection(nodes)
                ]
                answer = bool(matching_routes)
                if target_answer is not None and answer is not target_answer:
                    continue
                if not answer:
                    # A hard negative requires both exclusions: restoring either
                    # one independently admits at least one route.
                    if all(
                        any(
                            required.id in nodes
                            and not (constraints - {removed}).intersection(nodes)
                            for nodes, _ in routes
                        )
                        for removed in (first.id, second.id)
                    ):
                        candidates.append((source.id, target.id, required.id, first.id, second.id))
                else:
                    candidates.append((source.id, target.id, required.id, first.id, second.id))
    if not candidates:
        return None
    source_id, target_id, required_id, first_id, second_id = rng.choice(candidates)
    return make_multi_constraint_route_question(
        graph,
        source_id=source_id,
        target_id=target_id,
        required_ids=(required_id,),
        excluded_ids=(first_id, second_id),
    )


def make_component_on_all_routes(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Ask whether a specified component occurs on every depicted route."""
    candidates: list[
        tuple[Component, Component, Component, bool, list[tuple[list[str], list[str]]]]
    ]
    candidates = []
    for source, target, routes in _route_pairs(graph):
        for component in graph.components:
            if component.type in {ComponentType.INLET, ComponentType.OUTLET}:
                continue
            if not any(component.id in route[0] for route in routes):
                continue
            answer = all(component.id in route[0] for route in routes)
            if target_answer is None or answer is target_answer:
                candidates.append((source, target, component, answer, routes))
    if not candidates:
        return None
    source, target, component, answer, routes = rng.choice(candidates)
    return _spec(
        family=QuestionFamily.BRANCH,
        prompt=(
            f"Does every directed process-piping route from {source.tag} to {target.tag} "
            f"pass through {component.tag}?"
        ),
        answer=answer,
        answer_type=AnswerType.BOOLEAN,
        solution=(
            f"{component.tag} {'appears on every' if answer else 'is absent from at least one'} "
            f"of the {len(routes)} depicted directed routes."
        ),
        program="component_on_every_process_route",
        arguments={"source_id": source.id, "target_id": target.id, "component_id": component.id},
        component_ids=tuple(sorted({node for route in routes for node in route[0]})),
        edge_ids=tuple(sorted({edge for route in routes for edge in route[1]})),
        difficulty=_difficulty(graph, hops=max(len(route[1]) for route in routes)),
    )


def make_unique_route_type_count(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Count a component type on a unique directed inlet-to-outlet route."""
    candidates = [
        (source, target, routes[0])
        for source, target, routes in _route_pairs(graph)
        if len(routes) == 1
    ]
    if not candidates:
        return None
    source, target, route = rng.choice(candidates)
    component_types = [
        ComponentType.PUMP,
        ComponentType.VALVE,
        ComponentType.VESSEL,
        ComponentType.EXCHANGER,
        ComponentType.CONTROL_VALVE,
    ]
    available = [
        component_type
        for component_type in component_types
        if any(
            node in graph.component_map() and graph.component_map()[node].type is component_type
            for node in route[0]
        )
    ]
    if not available:
        return None
    component_type = rng.choice(available)
    count = sum(
        1
        for node in route[0]
        if node in graph.component_map() and graph.component_map()[node].type is component_type
    )
    label = component_type.value.replace("_", " ")
    return _spec(
        family=QuestionFamily.PATH,
        prompt=(
            f"On the unique directed process-piping route from {source.tag} to {target.tag}, "
            f"how many {label} components are encountered? Give an integer."
        ),
        answer=count,
        answer_type=AnswerType.INTEGER,
        solution=f"The unique route contains {count} {label} component(s).",
        program="count_type_on_unique_process_route",
        arguments={
            "source_id": source.id,
            "target_id": target.id,
            "component_type": component_type.value,
        },
        component_ids=tuple(route[0]),
        edge_ids=tuple(route[1]),
        difficulty=_difficulty(graph, hops=len(route[1])),
    )


def make_unique_route_sequence(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Return the ordered equipment tags on a unique directed process route."""
    candidates = [
        (source, target, routes[0])
        for source, target, routes in _route_pairs(graph)
        if len(routes) == 1
    ]
    if not candidates:
        return None
    source, target, route = rng.choice(candidates)
    tags = [
        graph.component_map()[node].tag
        for node in route[0]
        if node in graph.component_map()
        and graph.component_map()[node].type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    if not tags:
        return None
    sequence = " > ".join(tags)
    return _spec(
        family=QuestionFamily.PATH,
        prompt=(
            f"List the equipment tags in order along the unique directed process-piping route "
            f"from {source.tag} to {target.tag}. Separate tags with ' > '."
        ),
        answer=sequence,
        answer_type=AnswerType.TAG_SEQUENCE,
        solution=f"Reading the unique route in arrow direction gives {sequence}.",
        program="ordered_equipment_on_unique_process_route",
        arguments={"source_id": source.id, "target_id": target.id},
        component_ids=tuple(route[0]),
        edge_ids=tuple(route[1]),
        difficulty=_difficulty(graph, hops=len(route[1])),
    )


def make_bypass(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Generate a route-avoidance question for split/bypass patterns."""
    junctions = sorted(graph.junctions, key=lambda item: item.id)
    inlets = _components_of(graph, ComponentType.INLET)
    outlets = _components_of(graph, ComponentType.OUTLET)
    if not junctions or not inlets or not outlets:
        return None
    source = inlets[0]
    targets = [outlet for outlet in outlets if reachable(graph, source.id, outlet.id)]
    if not targets:
        return None
    target = targets[0]

    avoid_candidates: list[tuple[str, str, bool]] = []
    for component in graph.components:
        if component.type in {ComponentType.INLET, ComponentType.OUTLET}:
            continue
        avoids_possible = reachable(graph, source.id, target.id, avoid={component.id})
        avoid_candidates.append((component.id, component.tag, avoids_possible))
    for junction in junctions:
        avoids_possible = reachable(graph, source.id, target.id, avoid={junction.id})
        avoid_candidates.append((junction.id, junction.tag, avoids_possible))

    if not avoid_candidates:
        return None
    true_cases = [item for item in avoid_candidates if item[2]]
    false_cases = [item for item in avoid_candidates if not item[2]]
    want_positive = target_answer if target_answer is not None else rng.random() < 0.5
    if target_answer is not None:
        pool = true_cases if target_answer else false_cases
        if not pool:
            return None
    else:
        pool = true_cases if want_positive and true_cases else false_cases
        if not pool:
            pool = true_cases or false_cases
    avoid_id, avoid_tag, can_avoid = rng.choice(pool)
    if reachable(graph, source.id, target.id, avoid={avoid_id}) != reachable_by_enumeration(
        graph, source.id, target.id, avoid={avoid_id}
    ):
        return None
    return _spec(
        family=QuestionFamily.BYPASS,
        prompt=(
            f"Is there a depicted process-piping route from {source.tag} to {target.tag} "
            f"that does not pass through {avoid_tag}?"
        ),
        answer=can_avoid,
        answer_type=AnswerType.BOOLEAN,
        solution=(
            f"Avoiding {avoid_tag}, a depicted process route "
            f"{'still exists' if can_avoid else 'does not exist'} between {source.tag} "
            f"and {target.tag}. This concerns drawn routes only, not valve states."
        ),
        program="exists_path_avoiding",
        arguments={"source_id": source.id, "target_id": target.id, "avoid_id": avoid_id},
        component_ids=(source.id, target.id, avoid_id),
        difficulty=_difficulty(graph, hops=3),
    )


def make_branch(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Generate a branch-degree question for an explicit junction."""
    junctions = sorted(graph.junctions, key=lambda item: item.id)
    if not junctions:
        return None
    junction = rng.choice(junctions)
    degree = outgoing_process_degree(graph, junction.id)
    if degree < 1:
        return None
    return _spec(
        family=QuestionFamily.BRANCH,
        prompt=f"How many process-pipe branches leave junction {junction.tag} in the drawn direction?",
        answer=degree,
        answer_type=AnswerType.INTEGER,
        solution=(
            f"Junction {junction.tag} has {degree} outgoing drawn process-pipe "
            "connection(s); visual crossings without a dot are not counted."
        ),
        program="outgoing_process_degree",
        arguments={"junction_id": junction.id},
        component_ids=(junction.id,),
        difficulty=_difficulty(graph, hops=1),
    )


def make_branch_route_comparison(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Compare segment counts for two unique routes between a split and merge."""
    split_merge_pairs = [
        (split, merge)
        for split in graph.junctions
        if split.kind == "tee"
        for merge in graph.junctions
        if merge.kind == "merge"
    ]
    for split, merge in split_merge_pairs:
        enumeration = enumerate_process_paths_bounded(graph, split.id, merge.id, max_paths=2)
        routes = enumeration.routes
        if not enumeration.complete or len(routes) != 2:
            continue
        branch_components: list[set[str]] = []
        for nodes, _ in routes:
            branch_components.append(set(nodes) & set(graph.component_map()))
        first_only = branch_components[0] - branch_components[1]
        second_only = branch_components[1] - branch_components[0]
        if not first_only or not second_only or len(routes[0][1]) == len(routes[1][1]):
            continue
        valid_a_indices = [
            index
            for index in (0, 1)
            if (len(routes[index][1]) > len(routes[1 - index][1])) == target_answer
        ]
        route_a_index = (
            rng.choice(valid_a_indices)
            if target_answer is not None and valid_a_indices
            else rng.choice((0, 1))
        )
        if target_answer is not None and not valid_a_indices:
            continue
        route_b_index = 1 - route_a_index
        ids_a = sorted(branch_components[route_a_index] - branch_components[route_b_index])
        ids_b = sorted(branch_components[route_b_index] - branch_components[route_a_index])
        if not ids_a or not ids_b:
            continue
        component_a = graph.component_map()[rng.choice(ids_a)]
        component_b = graph.component_map()[rng.choice(ids_b)]
        longer = len(routes[route_a_index][1]) > len(routes[route_b_index][1])
        all_nodes = tuple(sorted(set(routes[0][0]) | set(routes[1][0])))
        all_edges = tuple(sorted(set(routes[0][1]) | set(routes[1][1])))
        return _spec(
            family=QuestionFamily.BRANCH,
            prompt=(
                f"Between junctions {split.tag} and {merge.tag}, does the depicted route "
                f"through {component_a.tag} use more process-pipe segments than the "
                f"route through {component_b.tag}?"
            ),
            answer=longer,
            answer_type=AnswerType.BOOLEAN,
            solution=(
                f"The route through {component_a.tag} uses {len(routes[route_a_index][1])} "
                f"segments; the route through {component_b.tag} uses "
                f"{len(routes[route_b_index][1])}."
            ),
            program="compare_branch_route_lengths",
            arguments={
                "split_id": split.id,
                "merge_id": merge.id,
                "branch_a_id": component_a.id,
                "branch_b_id": component_b.id,
            },
            component_ids=all_nodes,
            edge_ids=all_edges,
            difficulty=_difficulty(graph, hops=max(len(route[1]) for route in routes)),
        )
    return None


def make_route_instrument_control_valve(
    graph: DiagramGraph, rng: random.Random
) -> QuestionSpec | None:
    """Ask for the control valve reached from a vessel on a constrained route."""
    from pidfactory.domain.instrumentation_contract import instrumentation_evidence_contract
    from pidfactory.oracle_registry import OracleArgumentError, evaluate_oracle

    sources = _components_of(graph, ComponentType.INLET)
    targets = _components_of(graph, ComponentType.OUTLET)
    vessels = _components_of(graph, ComponentType.VESSEL)
    if len(sources) != 1 or len(targets) != 1 or len(vessels) < 2:
        return None

    candidates: list[tuple[Component, Component, Component, tuple[Component, ...], Any]] = []
    process_routes = enumerate_process_paths(graph, sources[0].id, targets[0].id, max_paths=4096)
    component_map = graph.component_map()
    for vessel in vessels:
        excluded = tuple(item for item in vessels if item.id != vessel.id)
        base_arguments: dict[str, Any] = {
            "source_id": sources[0].id,
            "target_id": targets[0].id,
            "required_ids": [],
            "excluded_ids": [item.id for item in excluded],
        }
        try:
            base_result = evaluate_oracle(
                graph, "route_instrument_control_valve_v2", base_arguments
            )
        except OracleArgumentError:
            continue
        selected_routes = [
            nodes
            for nodes, _ in process_routes
            if not set(base_arguments["excluded_ids"]).intersection(nodes) and vessel.id in nodes
        ]
        route_valves = {
            node
            for nodes in selected_routes
            for node in nodes
            if node in component_map and component_map[node].type is ComponentType.CONTROL_VALVE
        }
        answer_valve = next(
            (item for item in graph.components if item.tag == base_result.answer), None
        )
        if answer_valve is None:
            continue
        for marker_id in sorted(route_valves - {answer_valve.id}):
            arguments = {
                **base_arguments,
                "required_ids": [marker_id],
            }
            try:
                result = evaluate_oracle(graph, "route_instrument_control_valve_v2", arguments)
            except OracleArgumentError:
                continue
            if result.answer != base_result.answer:
                continue
            contract = instrumentation_evidence_contract(graph, arguments)
            if contract["accepted"]:
                marker = component_map[marker_id]
                candidates.append((vessel, sources[0], marker, excluded, result))
    if not candidates:
        return None

    vessel, source, route_marker, excluded, result = rng.choice(candidates)
    arguments = {
        "source_id": source.id,
        "target_id": targets[0].id,
        "required_ids": [route_marker.id],
        "excluded_ids": [item.id for item in excluded],
    }
    target = targets[0]
    excluded_text = ", ".join(item.tag for item in excluded)
    return _spec(
        family=QuestionFamily.INSTRUMENT,
        prompt=(
            f"On a directed process route from {source.tag} to {target.tag} that passes "
            f"through {route_marker.tag} and avoids {excluded_text}, which control valve "
            "is connected through the measurement and control-signal lines to the vessel "
            "on that route?"
        ),
        answer=result.answer,
        answer_type=AnswerType.TAG,
        solution=(
            f"The route constraint selects the process branch containing {vessel.tag}. "
            f"Several control valves lie on that route, so process location alone leaves "
            f"more than one candidate. The measurement line associates {vessel.tag} with its "
            "transmitter; follow the typed signal links through the controller to identify "
            "the associated valve."
        ),
        program="route_instrument_control_valve_v2",
        arguments=arguments,
        component_ids=result.component_ids,
        edge_ids=result.edge_ids,
        difficulty=_difficulty(graph, hops=4, instrument_steps=4),
    )


def make_instrument(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Generate a measurement question or a route-to-instrument trace."""
    if graph.pattern_id in {
        PatternId.COMPETING_INSTRUMENTATION,
        PatternId.DENSE_PROCESS_SHEET,
    }:
        return make_route_instrument_control_valve(graph, rng)
    vessels = _components_of(graph, ComponentType.VESSEL)
    transmitters = _components_of(graph, ComponentType.PRESSURE_TRANSMITTER)
    links = [
        connection
        for connection in graph.connections
        if connection.kind is EdgeKind.MEASUREMENT_LINK
    ]
    if not vessels or not transmitters or not links:
        return None
    link = rng.choice(links)
    vessel_id = graph.endpoint_owner_id(link.source)
    transmitter_id = graph.endpoint_owner_id(link.target)
    vessel = _component_by_id(graph, vessel_id)
    transmitter = _component_by_id(graph, transmitter_id)
    if vessel is None or transmitter is None:
        return None
    return _spec(
        family=QuestionFamily.INSTRUMENT,
        prompt=f"Which pressure transmitter is attached to vessel {vessel.tag} by the dotted measurement line?",
        answer=transmitter.tag,
        answer_type=AnswerType.TAG,
        solution=(
            f"The green dotted measurement link runs from {vessel.tag} to transmitter "
            f"{transmitter.tag}."
        ),
        program="measurement_target",
        arguments={"vessel_id": vessel.id},
        component_ids=(vessel.id, transmitter.id),
        edge_ids=(link.id,),
        difficulty=_difficulty(graph, instrument_steps=1),
    )


def make_control(graph: DiagramGraph, rng: random.Random) -> QuestionSpec | None:
    """Generate a control-signal relation question."""
    controllers = _components_of(graph, ComponentType.CONTROLLER)
    control_valves = _components_of(graph, ComponentType.CONTROL_VALVE)
    signals = [
        connection for connection in graph.connections if connection.kind is EdgeKind.CONTROL_SIGNAL
    ]
    if not controllers or not control_valves or not signals:
        return None
    signal = rng.choice(signals)
    source_id = graph.endpoint_owner_id(signal.source)
    controller = _component_by_id(graph, source_id)
    if controller is None or controller.type is not ComponentType.CONTROLLER:
        controllers_signals = [
            item
            for item in signals
            if graph.endpoint_owner_id(item.source) in {c.id for c in controllers}
        ]
        if not controllers_signals:
            return None
        signal = rng.choice(controllers_signals)
        source_id = graph.endpoint_owner_id(signal.source)
        controller = graph.component_map()[source_id]
    target_id = graph.endpoint_owner_id(signal.target)
    target = _component_by_id(graph, target_id)
    if target is None:
        return None
    return _spec(
        family=QuestionFamily.CONTROL,
        prompt=(f"Which controller sends the blue dashed control signal to valve {target.tag}?"),
        answer=controller.tag,
        answer_type=AnswerType.TAG,
        solution=(
            f"The blue dashed control-signal line from controller {controller.tag} "
            f"terminates at {target.tag}."
        ),
        program="control_signal_source",
        arguments={"valve_id": target.id},
        component_ids=(controller.id, target.id),
        edge_ids=(signal.id,),
        difficulty=_difficulty(graph, instrument_steps=2),
    )


def make_crossing(
    graph: DiagramGraph, rng: random.Random, *, target_answer: bool | None = None
) -> QuestionSpec | None:
    """Generate a connected-vs-crossing question using an explicit marker."""
    raw_crossings = graph.metadata.get("crossing_ids", [])
    crossing_ids = (
        [item for item in raw_crossings if isinstance(item, str)]
        if isinstance(raw_crossings, list)
        else []
    )
    if crossing_ids and target_answer is not True:
        marker = rng.choice(crossing_ids)
        answer = False
        solution = (
            f"Marker {marker} is drawn as a small X, which the legend defines as a "
            "non-connected line crossing; there is no junction there."
        )
        return _spec(
            family=QuestionFamily.CROSSING,
            prompt=f"Are the two process lines connected at marker {marker}?",
            answer=answer,
            answer_type=AnswerType.BOOLEAN,
            solution=solution,
            program="marker_has_junction",
            arguments={"marker_id": marker},
            component_ids=(marker,),
            difficulty=_difficulty(graph, crossings=1),
        )
    if graph.junctions and target_answer is not False:
        junction = rng.choice(sorted(graph.junctions, key=lambda item: item.id))
        return _spec(
            family=QuestionFamily.CROSSING,
            prompt=f"Are the two process lines connected at marker {junction.tag}?",
            answer=True,
            answer_type=AnswerType.BOOLEAN,
            solution=f"{junction.tag} is an explicit filled-dot process junction.",
            program="marker_has_junction",
            arguments={"marker_id": junction.id},
            component_ids=(junction.id,),
            difficulty=_difficulty(graph),
        )
    return None


GENERATORS = {
    QuestionFamily.COUNT: make_count,
    QuestionFamily.TAG: make_tag,
    QuestionFamily.DIRECT: make_direct,
    QuestionFamily.PATH: make_path,
    QuestionFamily.BYPASS: make_bypass,
    QuestionFamily.BRANCH: make_branch,
    QuestionFamily.INSTRUMENT: make_instrument,
    QuestionFamily.CONTROL: make_control,
    QuestionFamily.CROSSING: make_crossing,
}


def generate_question(
    graph: DiagramGraph,
    families: tuple[QuestionFamily, ...],
    *,
    seed: int,
    sample_index: int,
    preferred_family: QuestionFamily | None = None,
    grammar_profile: str = "legacy_v1",
    target_boolean_answers: dict[QuestionFamily, bool] | None = None,
    allowed_programs: tuple[str, ...] | None = None,
) -> QuestionSpec | None:
    """Select an applicable family, trying *preferred_family* first when given.

    The fallback order remains deterministic rotated order so a graph that
    cannot answer the quota family still produces a valid, traceable task.
    """
    rng = stage_rng(seed, sample_index, "question")
    ordered = sorted(families, key=lambda item: item.value)
    offset = rng.randrange(len(ordered))
    rotated = ordered[offset:] + ordered[:offset]
    if preferred_family is not None and preferred_family in ordered:
        rotated = [preferred_family, *[item for item in rotated if item != preferred_family]]
    for family in rotated:
        generator = GENERATORS.get(family)
        if generator is None:
            continue
        if (
            grammar_profile in {"industrial_dense_v1", "industrial_dense_v2", "industrial_dense_v3"}
            and family is QuestionFamily.INSTRUMENT
        ):
            spec = make_industrial_instrument_question(graph, rng)
            if spec is not None and (allowed_programs is None or spec.program in allowed_programs):
                return spec
            continue
        if (
            grammar_profile in {"industrial_dense_v1", "industrial_dense_v2", "industrial_dense_v3"}
            and family is QuestionFamily.PATH
        ):
            spec = make_port_aware_path(
                graph,
                rng,
                target_answer=(target_boolean_answers or {}).get(family),
            )
            if spec is not None and (allowed_programs is None or spec.program in allowed_programs):
                return spec
            continue
        if grammar_profile in {"expanded_v2", "diagnostic_v3"} and family is QuestionFamily.PATH:
            target_answer = (target_boolean_answers or {}).get(family)
            path_candidates: list[Callable[[DiagramGraph, random.Random], QuestionSpec | None]] = []
            if allowed_programs is None or "shortest_process_route_length" in allowed_programs:
                path_candidates.append(make_shortest_route_length)
            if allowed_programs is None or "reachable_process" in allowed_programs:
                path_candidates.append(partial(make_path, target_answer=target_answer))
            if allowed_programs is None or "count_type_on_unique_process_route" in allowed_programs:
                path_candidates.append(make_unique_route_type_count)
            if (
                allowed_programs is None
                or "ordered_equipment_on_unique_process_route" in allowed_programs
            ):
                path_candidates.append(make_unique_route_sequence)
            rng.shuffle(path_candidates)
            for candidate in path_candidates:
                spec = candidate(graph, rng)
                if spec is not None and (
                    allowed_programs is None or spec.program in allowed_programs
                ):
                    return spec
            continue
        if grammar_profile in {"expanded_v2", "diagnostic_v3"} and family is QuestionFamily.BRANCH:
            target_answer = (target_boolean_answers or {}).get(family)
            branch_candidates: list[
                Callable[[DiagramGraph, random.Random], QuestionSpec | None]
            ] = []
            if allowed_programs is None or "compare_branch_route_lengths" in allowed_programs:
                branch_candidates.append(
                    partial(make_branch_route_comparison, target_answer=target_answer)
                )
            if allowed_programs is None or "outgoing_process_degree" in allowed_programs:
                branch_candidates.append(make_branch)
            if allowed_programs is None or "reachable_requiring_avoiding" in allowed_programs:
                branch_candidates.append(
                    partial(make_required_avoiding, target_answer=target_answer)
                )
            if allowed_programs is None or "multi_constraint_route_exists" in allowed_programs:
                branch_candidates.append(
                    partial(make_multi_constraint_route, target_answer=target_answer)
                )
            if allowed_programs is None or "count_constrained_process_routes" in allowed_programs:
                branch_candidates.append(make_constrained_route_count)
            if allowed_programs is None or "component_on_every_process_route" in allowed_programs:
                branch_candidates.append(
                    partial(make_component_on_all_routes, target_answer=target_answer)
                )
            rng.shuffle(branch_candidates)
            for candidate in branch_candidates:
                spec = candidate(graph, rng)
                if spec is not None and (
                    allowed_programs is None or spec.program in allowed_programs
                ):
                    return spec
            continue
        target_answer = (target_boolean_answers or {}).get(family)
        if target_answer is not None and family is QuestionFamily.DIRECT:
            spec = make_direct(graph, rng, target_answer=target_answer)
        elif target_answer is not None and family is QuestionFamily.BYPASS:
            spec = make_bypass(graph, rng, target_answer=target_answer)
        elif target_answer is not None and family is QuestionFamily.CROSSING:
            spec = make_crossing(graph, rng, target_answer=target_answer)
        else:
            spec = generator(graph, rng)
        if spec is not None and (allowed_programs is None or spec.program in allowed_programs):
            return spec
    return None


def normalize_answer(value: object, answer_type: AnswerType) -> ScalarAnswer | None:
    """Normalize a model response to the declared typed answer, or return None."""
    if answer_type is AnswerType.BOOLEAN:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            token = value.strip().lower()
            if token in {"yes", "true", "1"}:
                return True
            if token in {"no", "false", "0"}:
                return False
        return None
    if answer_type is AnswerType.INTEGER:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value.strip())
            except ValueError:
                return None
        return None
    if answer_type is AnswerType.TAG_SEQUENCE:
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return " > ".join(" ".join(item.strip().upper().split()) for item in value)
        if isinstance(value, str):
            tags = [item.strip() for item in value.split(">")]
            if not tags or any(not item for item in tags):
                return None
            return " > ".join(" ".join(item.upper().replace("_", "-").split()) for item in tags)
        return None
    if isinstance(value, str):
        return " ".join(value.strip().upper().replace("_", "-").split())
    return None


def answer_matches(spec: QuestionSpec, normalized: ScalarAnswer | None) -> bool:
    """Return whether a normalized answer matches any accepted reference."""
    if normalized is None:
        return False
    expected = {normalize_answer(item, spec.answer_type) for item in spec.accepted_answers}
    return normalized in expected


def question_spec_from_task(task: object) -> QuestionSpec:
    """Reconstruct the stored oracle spec from a serialized task record."""
    from pidfactory.task_schema import BenchmarkTask

    if not isinstance(task, BenchmarkTask):
        task = BenchmarkTask.model_validate(task)
    return QuestionSpec(
        family=QuestionFamily(str(task.question_family)),
        prompt=task.question,
        answer=task.answer,
        answer_type=AnswerType(str(task.answer_type)),
        accepted_answers=tuple(task.accepted_answers),
        solution=task.solution,
        program=str(task.oracle.get("program", "")),
        arguments=dict(task.oracle.get("arguments", {})),
        component_ids=tuple(task.visual_evidence.get("component_ids", ())),
        edge_ids=tuple(task.visual_evidence.get("edge_ids", ())),
        difficulty=dict(task.difficulty),
    )
