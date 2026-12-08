"""Fail-closed registry of executable reference-answer programs.

Every question family has exactly one typed oracle implementation. Validation
recomputes the answer from the saved graph; an unknown program or malformed
argument is an error, never a silent pass. These functions are independent of
question phrasing and never use a language model or OCR.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pidfactory.domain.graph import (
    direct_connection,
    enumerate_process_paths_bounded,
    find_process_path,
    outgoing_process_degree,
    process_predecessors,
    reachable,
    reachable_by_enumeration,
)
from pidfactory.domain.port_graph import (
    enumerate_port_process_paths,
    find_port_process_path,
)
from pidfactory.domain.schema import (
    ComponentType,
    DiagramGraph,
    EdgeKind,
    PortMedium,
    PortRole,
    QuestionFamily,
)
from pidfactory.oracle import AnswerType, ScalarAnswer


class UnknownOracleProgram(ValueError):
    """Raised when a task names a program that is not in the registry."""


class OracleArgumentError(ValueError):
    """Raised when oracle arguments are missing, mistyped or ambiguous."""


@dataclass(frozen=True)
class OracleResult:
    """The independently recomputed answer and its visible evidence IDs."""

    answer: ScalarAnswer
    answer_type: AnswerType
    component_ids: tuple[str, ...]
    edge_ids: tuple[str, ...]
    detail: str = ""


@dataclass(frozen=True)
class OracleImpl:
    """Typed registry entry for one program."""

    family: QuestionFamily
    answer_type: AnswerType
    compute: Callable[[DiagramGraph, dict[str, Any]], OracleResult]


def _str_arg(arguments: dict[str, Any], name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str) or not value:
        raise OracleArgumentError(f"{name} must be a non-empty string; got {value!r}")
    return value


def _str_list_arg(
    arguments: dict[str, Any], name: str, *, allow_empty: bool = False
) -> tuple[str, ...]:
    value = arguments.get(name)
    if (
        not isinstance(value, list)
        or (not value and not allow_empty)
        or any(not isinstance(item, str) or not item for item in value)
        or len(value) != len(set(value))
    ):
        raise OracleArgumentError(f"{name} must be a non-empty list of unique strings")
    return tuple(value)


def _resolve_node(graph: DiagramGraph, node_id: str) -> str:
    if node_id not in graph.component_map() and node_id not in graph.junction_map():
        raise OracleArgumentError(f"unknown referenced node: {node_id}")
    return node_id


def _resolve_component(graph: DiagramGraph, node_id: str, expected: ComponentType) -> str:
    _resolve_node(graph, node_id)
    component = graph.component_map().get(node_id)
    if component is None or component.type is not expected:
        raise OracleArgumentError(f"{node_id} is not a {expected.value}")
    return node_id


def _count_components(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    raw = _str_arg(arguments, "component_type")
    try:
        component_type = ComponentType(raw)
    except ValueError as exc:
        raise OracleArgumentError(f"unknown component_type: {raw}") from exc
    ids = tuple(
        sorted(component.id for component in graph.components if component.type is component_type)
    )
    return OracleResult(len(ids), AnswerType.INTEGER, ids, (), f"counted {component_type.value}")


def _tag_of_process_predecessor(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    pump_id = _resolve_component(graph, _str_arg(arguments, "pump_id"), ComponentType.PUMP)
    predecessors = sorted(
        node_id
        for node_id in process_predecessors(graph, pump_id)
        if node_id in graph.component_map()
    )
    if not predecessors:
        raise OracleArgumentError(f"no process predecessor for {pump_id}")
    source = graph.component_map()[predecessors[0]]
    return OracleResult(source.tag, AnswerType.TAG, (pump_id, source.id), ())


def _direct_process_connection(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    node_a = _resolve_node(graph, _str_arg(arguments, "node_a"))
    node_b = _resolve_node(graph, _str_arg(arguments, "node_b"))
    edge_ids = tuple(direct_connection(graph, node_a, node_b))
    return OracleResult(bool(edge_ids), AnswerType.BOOLEAN, (node_a, node_b), edge_ids)


def _process_arrow_points_from_to(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    """Check the depicted arrow orientation for one adjacent component pair."""
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    candidates = [
        connection
        for connection in graph.connections
        if connection.kind is EdgeKind.PROCESS_PIPE
        and {
            graph.endpoint_owner_id(connection.source),
            graph.endpoint_owner_id(connection.target),
        }
        == {source, target}
    ]
    if len(candidates) != 1:
        raise OracleArgumentError(
            "arrow-direction query requires exactly one direct process pipe between the components"
        )
    connection = candidates[0]
    points_from_to = (
        graph.endpoint_owner_id(connection.source) == source
        and graph.endpoint_owner_id(connection.target) == target
    )
    return OracleResult(points_from_to, AnswerType.BOOLEAN, (source, target), (connection.id,))


def _reachability(graph: DiagramGraph, arguments: dict[str, Any], *, avoid: bool) -> OracleResult:
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    avoid_ids: tuple[str, ...] = ()
    if avoid and arguments.get("avoid_id") is not None:
        avoid_ids = (_resolve_node(graph, _str_arg(arguments, "avoid_id")),)
    primary = reachable(graph, source, target, avoid=avoid_ids)
    independent = reachable_by_enumeration(graph, source, target, avoid=avoid_ids)
    if primary != independent:
        raise OracleArgumentError("independent reachability algorithms disagree")
    return OracleResult(
        primary,
        AnswerType.BOOLEAN,
        (source, target, *avoid_ids),
        (),
        "bfs and bounded path enumeration agree",
    )


def _reachable_process(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    return _reachability(graph, arguments, avoid=False)


def _shortest_process_route_length(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    path = find_process_path(graph, source, target)
    if path is None:
        raise OracleArgumentError("no depicted directed process route exists")
    node_ids, edge_ids = path
    # Independent check using a separately constructed, breadth-first edge
    # frontier. The reference is edge count, not operating flow.
    adjacency: dict[str, list[tuple[str, str]]] = {}
    for connection in graph.connections:
        if connection.kind is EdgeKind.PROCESS_PIPE:
            a = graph.endpoint_owner_id(connection.source)
            b = graph.endpoint_owner_id(connection.target)
            adjacency.setdefault(a, []).append((b, connection.id))
    frontier = [(source, 0)]
    distances = {source: 0}
    while frontier:
        current, distance = frontier.pop(0)
        for neighbor, _ in adjacency.get(current, []):
            if neighbor not in distances:
                distances[neighbor] = distance + 1
                frontier.append((neighbor, distance + 1))
    if distances.get(target) != len(edge_ids):
        raise OracleArgumentError("independent shortest-route algorithms disagree")
    return OracleResult(len(edge_ids), AnswerType.INTEGER, tuple(node_ids), tuple(edge_ids))


def _exists_path_avoiding(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    return _reachability(graph, arguments, avoid=True)


def _port_aware_process_reachable(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    """Answer directed reachability between explicit process ports."""
    source_id = _str_arg(arguments, "source_port_id")
    target_id = _str_arg(arguments, "target_port_id")
    ports = graph.port_map()
    source, target = ports.get(source_id), ports.get(target_id)
    if (
        source is None
        or target is None
        or source.medium is not PortMedium.PROCESS
        or target.medium is not PortMedium.PROCESS
        or source.role is not PortRole.PROCESS_OUT
        or target.role is not PortRole.PROCESS_IN
    ):
        raise OracleArgumentError("reachability endpoints must be process output/input ports")
    path = find_port_process_path(graph, source_id, target_id)
    if path is None:
        return OracleResult(
            False,
            AnswerType.BOOLEAN,
            tuple(sorted({source.component_id, target.component_id})),
            (),
            "no port-level directed route exists",
        )
    components = {ports[node].component_id for node in path.nodes if node in ports}
    return OracleResult(
        True,
        AnswerType.BOOLEAN,
        tuple(sorted(components)),
        path.connection_ids,
        "port-level route uses internal transitions " + ",".join(path.transition_ids),
    )


def _bounded_inlet_outlet_routes(
    graph: DiagramGraph, source: str, target: str, *, limit: int = 4096
) -> list[tuple[list[str], list[str]]]:
    """Enumerate a bounded route set; fail closed rather than truncate answers."""
    enumeration = enumerate_process_paths_bounded(graph, source, target, max_paths=limit)
    if not enumeration.complete:
        raise OracleArgumentError(f"route set exceeds the supported bound of {limit}")
    return list(enumeration.routes)


def _reachable_requiring_avoiding(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    required = _resolve_node(graph, _str_arg(arguments, "required_id"))
    avoid = _resolve_node(graph, _str_arg(arguments, "avoid_id"))
    # The requirement may be any depicted process component, not only a pump.
    required_component = graph.component_map().get(required)
    if required_component is None or avoid not in graph.component_map():
        raise OracleArgumentError("required_id and avoid_id must name process components")
    if (
        required in {source, target}
        or avoid in {source, target}
        or required == avoid
        or source == target
    ):
        raise OracleArgumentError("required, avoided, source, and target roles must be distinct")
    routes = _bounded_inlet_outlet_routes(graph, source, target)
    answer = any(required in nodes and avoid not in nodes for nodes, _ in routes)

    # Independently search the directed process projection with a visited-node
    # state that tracks whether the required item has been encountered.
    adjacency: dict[str, list[tuple[str, str]]] = {}
    for connection in graph.connections:
        if connection.kind is EdgeKind.PROCESS_PIPE:
            a, b = (
                graph.endpoint_owner_id(connection.source),
                graph.endpoint_owner_id(connection.target),
            )
            adjacency.setdefault(a, []).append((b, connection.id))
    stack = [(source, source == required, frozenset({source}))]
    independent = False
    while stack:
        current, seen_required, visited = stack.pop()
        if current == avoid:
            continue
        if current == target and seen_required:
            independent = True
            break
        for neighbor, _ in adjacency.get(current, []):
            if neighbor not in visited and neighbor != avoid:
                stack.append(
                    (neighbor, seen_required or neighbor == required, visited | {neighbor})
                )
    if answer != independent:
        raise OracleArgumentError("route enumeration and constrained search disagree")
    edge_ids = tuple(sorted({edge for _, edges in routes for edge in edges}))
    component_ids = tuple(sorted({node for nodes, _ in routes for node in nodes}))
    return OracleResult(
        answer,
        AnswerType.BOOLEAN,
        (*component_ids, required, avoid),
        edge_ids,
        "bounded simple-route enumeration and stateful DFS agree",
    )


def _multi_constraint_route_exists(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    """Check whether one directed process route satisfies all route constraints."""
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    required = _str_list_arg(arguments, "required_ids")
    excluded = _str_list_arg(arguments, "excluded_ids", allow_empty=True)
    if (
        source == target
        or source in required
        or source in excluded
        or target in required
        or target in excluded
    ):
        raise OracleArgumentError("route endpoints must be distinct from constrained entities")
    if set(required) & set(excluded):
        raise OracleArgumentError("an entity cannot be both required and excluded")
    for node_id in (*required, *excluded):
        if node_id not in graph.component_map():
            raise OracleArgumentError(f"route constraint must name a process component: {node_id}")

    routes = _bounded_inlet_outlet_routes(graph, source, target)
    required_set = set(required)
    excluded_set = set(excluded)
    answer = any(
        required_set.issubset(nodes) and not excluded_set.intersection(nodes) for nodes, _ in routes
    )

    # Independent finite-state search tracks required entities encountered.
    # Simple paths suffice for reachability in this directed process graph.
    required_bit = {node_id: 1 << index for index, node_id in enumerate(required)}
    adjacency: dict[str, list[str]] = {}
    for connection in graph.connections:
        if connection.kind is EdgeKind.PROCESS_PIPE:
            adjacency.setdefault(graph.endpoint_owner_id(connection.source), []).append(
                graph.endpoint_owner_id(connection.target)
            )
    full_mask = (1 << len(required)) - 1
    stack = [(source, 0, frozenset({source}))]
    independent = False
    while stack:
        current, mask, visited = stack.pop()
        if current == target and mask == full_mask:
            independent = True
            break
        for neighbor in adjacency.get(current, []):
            if neighbor in excluded_set or neighbor in visited:
                continue
            stack.append((neighbor, mask | required_bit.get(neighbor, 0), visited | {neighbor}))
    if answer != independent:
        raise OracleArgumentError("route enumeration and independent constrained search disagree")

    evidence_nodes = {source, target, *required, *excluded}
    evidence_edges: set[str] = set()
    for nodes, edges in routes:
        evidence_nodes.update(nodes)
        evidence_edges.update(edges)
    return OracleResult(
        answer,
        AnswerType.BOOLEAN,
        tuple(sorted(evidence_nodes)),
        tuple(sorted(evidence_edges)),
        f"checked {len(routes)} directed routes against {len(required)} required and "
        f"{len(excluded)} excluded components",
    )


def _count_constrained_process_routes(
    graph: DiagramGraph, arguments: dict[str, Any]
) -> OracleResult:
    """Count all bounded simple directed routes satisfying entity constraints."""
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    required = _str_list_arg(arguments, "required_ids", allow_empty=True)
    excluded = _str_list_arg(arguments, "excluded_ids", allow_empty=True)
    if (
        source == target
        or source in required
        or source in excluded
        or target in required
        or target in excluded
    ):
        raise OracleArgumentError("route endpoints must be distinct from constrained entities")
    if set(required) & set(excluded):
        raise OracleArgumentError("an entity cannot be both required and excluded")
    for node_id in (*required, *excluded):
        if node_id not in graph.component_map():
            raise OracleArgumentError(f"route constraint must name a process component: {node_id}")

    routes = _bounded_inlet_outlet_routes(graph, source, target)
    required_set = set(required)
    excluded_set = set(excluded)
    accepted = [
        (nodes, edges)
        for nodes, edges in routes
        if required_set.issubset(nodes) and not excluded_set.intersection(nodes)
    ]

    # Independent exhaustive simple-path DFS with the same predicate applied
    # at the terminal. This deliberately does not reuse the route enumerator.
    adjacency: dict[str, list[str]] = {}
    for connection in graph.connections:
        if connection.kind is EdgeKind.PROCESS_PIPE:
            adjacency.setdefault(graph.endpoint_owner_id(connection.source), []).append(
                graph.endpoint_owner_id(connection.target)
            )
    stack: list[tuple[str, frozenset[str]]] = [(source, frozenset({source}))]
    independent_count = 0
    while stack:
        current, visited = stack.pop()
        if current == target:
            if required_set.issubset(visited) and not excluded_set.intersection(visited):
                independent_count += 1
            continue
        for neighbor in adjacency.get(current, []):
            if neighbor in excluded_set or neighbor in visited:
                continue
            stack.append((neighbor, visited | {neighbor}))
    if len(accepted) != independent_count:
        raise OracleArgumentError("route enumeration and independent route count disagree")
    evidence_nodes = {source, target, *required, *excluded}
    evidence_edges: set[str] = set()
    for nodes, edges in routes:
        evidence_nodes.update(nodes)
        evidence_edges.update(edges)
    return OracleResult(
        len(accepted),
        AnswerType.INTEGER,
        tuple(sorted(evidence_nodes)),
        tuple(sorted(evidence_edges)),
        f"counted {len(accepted)} of {len(routes)} directed routes after constraints",
    )


def _component_on_every_route(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    component_id = _resolve_node(graph, _str_arg(arguments, "component_id"))
    if component_id not in graph.component_map():
        raise OracleArgumentError("component_id must name a depicted component")
    if component_id in {source, target} or source == target:
        raise OracleArgumentError("component_id must be distinct from the route endpoints")
    routes = _bounded_inlet_outlet_routes(graph, source, target)
    if not routes:
        raise OracleArgumentError("all-route questions require at least one directed route")
    answer = all(component_id in nodes for nodes, _ in routes)
    # Independent check: removing the candidate must disconnect endpoints for
    # a true answer, while one explicit avoiding route disproves it.
    avoids = reachable_by_enumeration(graph, source, target, avoid=(component_id,))
    independent = not avoids
    if answer != independent:
        raise OracleArgumentError("all-route enumeration and removal check disagree")
    return OracleResult(
        answer,
        AnswerType.BOOLEAN,
        tuple(sorted({node for nodes, _ in routes for node in nodes})),
        tuple(sorted({edge for _, edges in routes for edge in edges})),
        "route enumeration and component-removal check agree",
    )


def _unique_route(
    graph: DiagramGraph, arguments: dict[str, Any]
) -> tuple[str, str, list[str], list[str]]:
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    routes = _bounded_inlet_outlet_routes(graph, source, target, limit=2)
    if len(routes) != 1:
        raise OracleArgumentError(
            f"operation requires exactly one directed route; observed {len(routes)}"
        )
    return source, target, routes[0][0], routes[0][1]


def _count_type_on_unique_route(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    source, target, node_ids, edge_ids = _unique_route(graph, arguments)
    raw_type = _str_arg(arguments, "component_type")
    try:
        component_type = ComponentType(raw_type)
    except ValueError as exc:
        raise OracleArgumentError(f"unknown component_type: {raw_type}") from exc
    count = sum(
        1
        for node_id in node_ids
        if node_id in graph.component_map()
        and graph.component_map()[node_id].type is component_type
    )
    independent = enumerate_process_paths_bounded(graph, source, target, max_paths=1)
    if not independent.routes or not independent.complete:
        raise OracleArgumentError("unique route cannot be independently verified")
    independent_nodes, independent_edges = independent.routes[0]
    independent_count = sum(
        1
        for node_id in independent_nodes
        if node_id in graph.component_map()
        and graph.component_map()[node_id].type is component_type
    )
    if (node_ids, edge_ids) != (independent_nodes, independent_edges) or count != independent_count:
        raise OracleArgumentError("unique-route count independent check disagrees")
    return OracleResult(count, AnswerType.INTEGER, tuple(node_ids), tuple(edge_ids))


def _ordered_equipment_on_unique_route(
    graph: DiagramGraph, arguments: dict[str, Any]
) -> OracleResult:
    source, target, node_ids, edge_ids = _unique_route(graph, arguments)
    tags = [
        graph.component_map()[node_id].tag
        for node_id in node_ids
        if node_id in graph.component_map()
        and graph.component_map()[node_id].type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    if not tags:
        raise OracleArgumentError("unique route contains no equipment tags to list")
    answer = " > ".join(tags)
    independent = enumerate_process_paths_bounded(graph, source, target, max_paths=1)
    if not independent.routes or not independent.complete:
        raise OracleArgumentError("unique route cannot be independently verified")
    independent_nodes, _ = independent.routes[0]
    independent_text = " > ".join(
        graph.component_map()[node_id].tag
        for node_id in independent_nodes
        if node_id in graph.component_map()
        and graph.component_map()[node_id].type not in {ComponentType.INLET, ComponentType.OUTLET}
    )
    if answer != independent_text:
        raise OracleArgumentError("ordered-route sequence independent check disagrees")
    return OracleResult(answer, AnswerType.TAG_SEQUENCE, tuple(node_ids), tuple(edge_ids))


def _outgoing_process_degree(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    junction_id = _str_arg(arguments, "junction_id")
    if junction_id not in graph.junction_map():
        raise OracleArgumentError(f"unknown junction: {junction_id}")
    return OracleResult(
        outgoing_process_degree(graph, junction_id), AnswerType.INTEGER, (junction_id,), ()
    )


def _compare_branch_route_lengths(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    split_id = _resolve_node(graph, _str_arg(arguments, "split_id"))
    merge_id = _resolve_node(graph, _str_arg(arguments, "merge_id"))
    branch_a = _resolve_node(graph, _str_arg(arguments, "branch_a_id"))
    branch_b = _resolve_node(graph, _str_arg(arguments, "branch_b_id"))
    if split_id not in graph.junction_map() or merge_id not in graph.junction_map():
        raise OracleArgumentError("split_id and merge_id must name explicit junctions")
    if branch_a not in graph.component_map() or branch_b not in graph.component_map():
        raise OracleArgumentError("branch markers must name components")
    if branch_a == branch_b:
        raise OracleArgumentError("branch markers must identify different components")
    enumeration = enumerate_process_paths_bounded(graph, split_id, merge_id, max_paths=2)
    routes = enumeration.routes
    if not enumeration.complete or len(routes) != 2:
        raise OracleArgumentError("branch comparison requires exactly two unambiguous routes")
    route_a = [route for route in routes if branch_a in route[0]]
    route_b = [route for route in routes if branch_b in route[0]]
    if len(route_a) != 1 or len(route_b) != 1 or route_a[0] == route_b[0]:
        raise OracleArgumentError("branch marker does not identify one distinct route")
    result = len(route_a[0][1]) > len(route_b[0][1])
    nodes = tuple(sorted(set(route_a[0][0]) | set(route_b[0][0])))
    edges = tuple(sorted(set(route_a[0][1]) | set(route_b[0][1])))
    return OracleResult(result, AnswerType.BOOLEAN, nodes, edges)


def _measurement_target(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    vessel_id = _resolve_component(graph, _str_arg(arguments, "vessel_id"), ComponentType.VESSEL)
    links = [
        connection
        for connection in graph.connections
        if connection.kind is EdgeKind.MEASUREMENT_LINK
        and graph.endpoint_owner_id(connection.source) == vessel_id
    ]
    transmitter_ids = {graph.endpoint_owner_id(connection.target) for connection in links}
    if len(transmitter_ids) != 1:
        raise OracleArgumentError(
            f"measurement target for {vessel_id} is ambiguous: {sorted(transmitter_ids)}"
        )
    transmitter_id = next(iter(transmitter_ids))
    transmitter = graph.component_map().get(transmitter_id)
    if transmitter is None or transmitter.type is not ComponentType.PRESSURE_TRANSMITTER:
        raise OracleArgumentError(f"{transmitter_id} is not a pressure transmitter")
    return OracleResult(
        transmitter.tag,
        AnswerType.TAG,
        (vessel_id, transmitter_id),
        tuple(sorted(connection.id for connection in links)),
    )


def _control_signal_source(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    valve_id = _resolve_component(
        graph, _str_arg(arguments, "valve_id"), ComponentType.CONTROL_VALVE
    )
    signals = [
        connection
        for connection in graph.connections
        if connection.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(connection.target) == valve_id
    ]
    controller_ids = {graph.endpoint_owner_id(connection.source) for connection in signals}
    if len(controller_ids) != 1:
        raise OracleArgumentError(
            f"control source for {valve_id} is ambiguous: {sorted(controller_ids)}"
        )
    controller_id = next(iter(controller_ids))
    controller = graph.component_map().get(controller_id)
    if controller is None or controller.type is not ComponentType.CONTROLLER:
        raise OracleArgumentError(f"{controller_id} is not a controller")
    return OracleResult(
        controller.tag,
        AnswerType.TAG,
        (controller_id, valve_id),
        tuple(sorted(connection.id for connection in signals)),
    )


def _route_instrument_control_valve(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    """Trace a constrained process route into its typed measurement/control chain."""
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    vessel_id = _resolve_component(graph, _str_arg(arguments, "vessel_id"), ComponentType.VESSEL)
    required = _str_list_arg(arguments, "required_ids", allow_empty=True)
    excluded = _str_list_arg(arguments, "excluded_ids", allow_empty=True)
    if set(required) & set(excluded):
        raise OracleArgumentError("a route entity cannot be both required and excluded")
    for node_id in (*required, *excluded):
        if node_id not in graph.component_map():
            raise OracleArgumentError(f"route constraint must name a component: {node_id}")

    routes = _bounded_inlet_outlet_routes(graph, source, target)
    required_set, excluded_set = set(required), set(excluded)
    constrained_routes = [
        (nodes, edges)
        for nodes, edges in routes
        if required_set.issubset(nodes) and not excluded_set.intersection(nodes)
    ]
    independent_count = _count_constrained_process_routes(
        graph,
        {
            "source_id": source,
            "target_id": target,
            "required_ids": list(required),
            "excluded_ids": list(excluded),
        },
    ).answer
    if independent_count != len(constrained_routes):
        raise OracleArgumentError("constrained route enumeration and independent count disagree")
    selected_routes = [(nodes, edges) for nodes, edges in constrained_routes if vessel_id in nodes]
    if not selected_routes:
        raise OracleArgumentError(
            "no directed process route satisfies the constraints and contains vessel_id"
        )

    measurement_links = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.MEASUREMENT_LINK
        and graph.endpoint_owner_id(edge.source) == vessel_id
    ]
    transmitter_ids = {graph.endpoint_owner_id(edge.target) for edge in measurement_links}
    if len(transmitter_ids) != 1:
        raise OracleArgumentError("vessel must have exactly one visible measurement transmitter")
    transmitter_id = next(iter(transmitter_ids))
    transmitter = graph.component_map().get(transmitter_id)
    if transmitter is None or transmitter.type is not ComponentType.PRESSURE_TRANSMITTER:
        raise OracleArgumentError("measurement relationship does not terminate at a transmitter")

    first_signals = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(edge.source) == transmitter_id
    ]
    controller_ids = {graph.endpoint_owner_id(edge.target) for edge in first_signals}
    if len(controller_ids) != 1:
        raise OracleArgumentError("transmitter must connect to exactly one controller")
    controller_id = next(iter(controller_ids))
    controller = graph.component_map().get(controller_id)
    if controller is None or controller.type is not ComponentType.CONTROLLER:
        raise OracleArgumentError("signal relationship does not terminate at a controller")

    second_signals = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(edge.source) == controller_id
    ]
    valve_ids = {graph.endpoint_owner_id(edge.target) for edge in second_signals}
    if len(valve_ids) != 1:
        raise OracleArgumentError("controller must signal exactly one control valve")
    valve_id = next(iter(valve_ids))
    valve = graph.component_map().get(valve_id)
    if valve is None or valve.type is not ComponentType.CONTROL_VALVE:
        raise OracleArgumentError("control signal does not terminate at a control valve")

    if not any(valve_id in nodes for nodes, _ in selected_routes):
        raise OracleArgumentError(
            "the instrumented control valve is not on any process route satisfying the constraints"
        )

    evidence_nodes = {source, target, vessel_id, transmitter_id, controller_id, valve_id}
    evidence_edges = {edge.id for edge in (*measurement_links, *first_signals, *second_signals)}
    for nodes, edges in selected_routes:
        evidence_nodes.update(nodes)
        evidence_edges.update(edges)
    return OracleResult(
        valve.tag,
        AnswerType.TAG,
        tuple(sorted(evidence_nodes)),
        tuple(sorted(evidence_edges)),
        f"checked {len(selected_routes)} constrained route(s) and a measurement-controller-valve chain",
    )


def _route_instrument_control_valve_v2(
    graph: DiagramGraph, arguments: dict[str, Any]
) -> OracleResult:
    """Derive the unique measured vessel from route constraints, then trace its instruments.

    Unlike the historical v1 program, this operation accepts no vessel ID.
    It finds vessels on all process routes satisfying the visible constraints
    and fails closed unless exactly one vessel is selected.
    """
    if "vessel_id" in arguments:
        raise OracleArgumentError(
            "v2 derives vessel identity; vessel_id is not an accepted argument"
        )
    source = _resolve_node(graph, _str_arg(arguments, "source_id"))
    target = _resolve_node(graph, _str_arg(arguments, "target_id"))
    required = _str_list_arg(arguments, "required_ids", allow_empty=True)
    excluded = _str_list_arg(arguments, "excluded_ids", allow_empty=True)
    if (
        source == target
        or source in required
        or source in excluded
        or target in required
        or target in excluded
    ):
        raise OracleArgumentError("route endpoints must be distinct from route constraints")
    if set(required) & set(excluded):
        raise OracleArgumentError("a route entity cannot be both required and excluded")
    for node_id in (*required, *excluded):
        component = graph.component_map().get(node_id)
        if component is None or component.type not in {
            ComponentType.VESSEL,
            ComponentType.PUMP,
            ComponentType.CONTROL_VALVE,
            ComponentType.EXCHANGER,
        }:
            raise OracleArgumentError(f"route constraint must name process equipment: {node_id}")

    routes = _bounded_inlet_outlet_routes(graph, source, target)
    required_set, excluded_set = set(required), set(excluded)
    eligible_routes = [
        (nodes, edges)
        for nodes, edges in routes
        if required_set.issubset(nodes) and not excluded_set.intersection(nodes)
    ]
    vessel_ids = {
        component.id for component in graph.components if component.type is ComponentType.VESSEL
    }
    selected_vessels = {
        node_id for nodes, _ in eligible_routes for node_id in nodes if node_id in vessel_ids
    }
    if not eligible_routes:
        raise OracleArgumentError("no directed process route satisfies the route constraints")
    if len(selected_vessels) != 1:
        raise OracleArgumentError(
            "route constraints must select exactly one measured vessel; "
            f"found {len(selected_vessels)}"
        )
    vessel_id = next(iter(selected_vessels))
    traced = _route_instrument_control_valve(
        graph,
        {
            **arguments,
            "vessel_id": vessel_id,
        },
    )
    return OracleResult(
        traced.answer,
        traced.answer_type,
        traced.component_ids,
        traced.edge_ids,
        f"derived vessel {vessel_id} from {len(eligible_routes)} constrained route(s); "
        + traced.detail,
    )


def _port_aware_route_instrument_control_valve(
    graph: DiagramGraph, arguments: dict[str, Any]
) -> OracleResult:
    """Select a vessel through constrained port routes, then trace its controls.

    The controlled valve need not be physically on the selected process route.
    This keeps process-only evidence from directly revealing the tag answer.
    Route enumeration is complete up to a declared bound and fails closed if
    the graph exceeds it.
    """
    if "vessel_id" in arguments:
        raise OracleArgumentError("the selected vessel is derived; vessel_id is not accepted")
    source_port_id = _str_arg(arguments, "source_port_id")
    target_port_id = _str_arg(arguments, "target_port_id")
    port_map = graph.port_map()
    source_port = port_map.get(source_port_id)
    target_port = port_map.get(target_port_id)
    if (
        source_port is None
        or target_port is None
        or source_port.medium is not PortMedium.PROCESS
        or source_port.role is not PortRole.PROCESS_OUT
        or target_port.medium is not PortMedium.PROCESS
        or target_port.role is not PortRole.PROCESS_IN
    ):
        raise OracleArgumentError("route endpoints must be process output/input ports")
    required = _str_list_arg(arguments, "required_ids", allow_empty=True)
    excluded = _str_list_arg(arguments, "excluded_ids", allow_empty=True)
    vessel_after_id = _str_arg(arguments, "vessel_after_id")
    if set(required) & set(excluded):
        raise OracleArgumentError("a component cannot be both required and excluded")
    if vessel_after_id not in required:
        raise OracleArgumentError("vessel_after_id must be one of the required route components")
    allowed_types = {
        ComponentType.COLUMN,
        ComponentType.VESSEL,
        ComponentType.PUMP,
        ComponentType.VALVE,
        ComponentType.CONTROL_VALVE,
        ComponentType.EXCHANGER,
    }
    for component_id in (*required, *excluded):
        component = graph.component_map().get(component_id)
        if component is None or component.type not in allowed_types:
            raise OracleArgumentError(
                f"route condition must name process equipment: {component_id}"
            )

    enumeration = enumerate_port_process_paths(
        graph, source_port_id, target_port_id, max_paths=4096
    )
    if not enumeration.complete:
        raise OracleArgumentError(
            "port route enumeration is incomplete: " + enumeration.termination_reason
        )
    required_set, excluded_set = set(required), set(excluded)
    eligible: list[tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = []
    for path in enumeration.paths:
        owners = tuple(
            port_map[node].component_id if node in port_map else node for node in path.nodes
        )
        owner_set = set(owners)
        if required_set.issubset(owner_set) and not excluded_set.intersection(owner_set):
            eligible.append((owners, path.connection_ids, path.transition_ids))
    if not eligible:
        raise OracleArgumentError("no port-aware route satisfies the visible conditions")
    vessel_ids = {
        component.id for component in graph.components if component.type is ComponentType.VESSEL
    }
    selected_vessels: set[str] = set()
    for owners, _, _ in eligible:
        anchor_positions = [index for index, owner in enumerate(owners) if owner == vessel_after_id]
        if not anchor_positions:
            continue
        # If a route revisits the required region, use its last occurrence so
        # the following vessel is unambiguously downstream of that region.
        anchor_position = anchor_positions[-1]
        first_downstream_vessel = next(
            (owner for owner in owners[anchor_position + 1 :] if owner in vessel_ids), None
        )
        if first_downstream_vessel is not None:
            selected_vessels.add(first_downstream_vessel)
    if len(selected_vessels) != 1:
        raise OracleArgumentError(
            "route conditions must select exactly one measured vessel; "
            f"found {len(selected_vessels)}"
        )
    vessel_id = next(iter(selected_vessels))

    measurement_links = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.MEASUREMENT_LINK
        and graph.endpoint_owner_id(edge.source) == vessel_id
    ]
    if len(measurement_links) != 1:
        raise OracleArgumentError("selected vessel must have exactly one visible transmitter link")
    transmitter_id = graph.endpoint_owner_id(measurement_links[0].target)
    first_signals = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(edge.source) == transmitter_id
    ]
    if len(first_signals) != 1:
        raise OracleArgumentError("selected transmitter must signal exactly one controller")
    controller_id = graph.endpoint_owner_id(first_signals[0].target)
    controller = graph.component_map().get(controller_id)
    if controller is None or controller.type is not ComponentType.CONTROLLER:
        raise OracleArgumentError("transmitter signal does not terminate at a controller")
    second_signals = [
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(edge.source) == controller_id
    ]
    if len(second_signals) != 1:
        raise OracleArgumentError("selected controller must signal exactly one control valve")
    valve_id = graph.endpoint_owner_id(second_signals[0].target)
    valve = graph.component_map().get(valve_id)
    if valve is None or valve.type is not ComponentType.CONTROL_VALVE:
        raise OracleArgumentError("controller signal does not terminate at a control valve")

    evidence_components = {source_port.component_id, target_port.component_id, *required, *excluded}
    evidence_components.update(component for owners, _, _ in eligible for component in owners)
    evidence_components.update((vessel_id, transmitter_id, controller_id, valve_id))
    evidence_edges = {edge_id for _, connection_ids, _ in eligible for edge_id in connection_ids}
    evidence_edges.update(
        edge.id for edge in (measurement_links[0], first_signals[0], second_signals[0])
    )
    transition_ids = sorted({item for _, _, items in eligible for item in items})
    return OracleResult(
        valve.tag,
        AnswerType.TAG,
        tuple(sorted(evidence_components)),
        tuple(sorted(evidence_edges)),
        f"selected first downstream vessel {vessel_id} after {vessel_after_id} across "
        f"{len(eligible)} constrained port route(s); "
        f"followed measurement and control chain; internal transitions={transition_ids}",
    )


def _marker_has_junction(graph: DiagramGraph, arguments: dict[str, Any]) -> OracleResult:
    marker_id = _str_arg(arguments, "marker_id")
    if marker_id in graph.junction_map():
        return OracleResult(True, AnswerType.BOOLEAN, (marker_id,), ())
    declared = graph.metadata.get("crossing_ids", [])
    if isinstance(declared, list) and marker_id in declared:
        return OracleResult(False, AnswerType.BOOLEAN, (marker_id,), ())
    raise OracleArgumentError(f"unknown marker: {marker_id}")


ORACLE_PROGRAMS: dict[str, OracleImpl] = {
    "count_components": OracleImpl(QuestionFamily.COUNT, AnswerType.INTEGER, _count_components),
    "tag_of_process_predecessor": OracleImpl(
        QuestionFamily.TAG, AnswerType.TAG, _tag_of_process_predecessor
    ),
    "direct_process_connection": OracleImpl(
        QuestionFamily.DIRECT, AnswerType.BOOLEAN, _direct_process_connection
    ),
    "process_arrow_points_from_to": OracleImpl(
        QuestionFamily.DIRECT, AnswerType.BOOLEAN, _process_arrow_points_from_to
    ),
    "reachable_process": OracleImpl(QuestionFamily.PATH, AnswerType.BOOLEAN, _reachable_process),
    "port_aware_process_reachable": OracleImpl(
        QuestionFamily.PATH, AnswerType.BOOLEAN, _port_aware_process_reachable
    ),
    "shortest_process_route_length": OracleImpl(
        QuestionFamily.PATH, AnswerType.INTEGER, _shortest_process_route_length
    ),
    "exists_path_avoiding": OracleImpl(
        QuestionFamily.BYPASS, AnswerType.BOOLEAN, _exists_path_avoiding
    ),
    "reachable_requiring_avoiding": OracleImpl(
        QuestionFamily.BRANCH, AnswerType.BOOLEAN, _reachable_requiring_avoiding
    ),
    "multi_constraint_route_exists": OracleImpl(
        QuestionFamily.BRANCH, AnswerType.BOOLEAN, _multi_constraint_route_exists
    ),
    "count_constrained_process_routes": OracleImpl(
        QuestionFamily.BRANCH, AnswerType.INTEGER, _count_constrained_process_routes
    ),
    "component_on_every_process_route": OracleImpl(
        QuestionFamily.BRANCH, AnswerType.BOOLEAN, _component_on_every_route
    ),
    "count_type_on_unique_process_route": OracleImpl(
        QuestionFamily.PATH, AnswerType.INTEGER, _count_type_on_unique_route
    ),
    "ordered_equipment_on_unique_process_route": OracleImpl(
        QuestionFamily.PATH, AnswerType.TAG_SEQUENCE, _ordered_equipment_on_unique_route
    ),
    "outgoing_process_degree": OracleImpl(
        QuestionFamily.BRANCH, AnswerType.INTEGER, _outgoing_process_degree
    ),
    "compare_branch_route_lengths": OracleImpl(
        QuestionFamily.BRANCH, AnswerType.BOOLEAN, _compare_branch_route_lengths
    ),
    "measurement_target": OracleImpl(
        QuestionFamily.INSTRUMENT, AnswerType.TAG, _measurement_target
    ),
    "control_signal_source": OracleImpl(
        QuestionFamily.CONTROL, AnswerType.TAG, _control_signal_source
    ),
    "route_instrument_control_valve": OracleImpl(
        QuestionFamily.INSTRUMENT, AnswerType.TAG, _route_instrument_control_valve
    ),
    "route_instrument_control_valve_v2": OracleImpl(
        QuestionFamily.INSTRUMENT, AnswerType.TAG, _route_instrument_control_valve_v2
    ),
    "port_aware_route_instrument_control_valve": OracleImpl(
        QuestionFamily.INSTRUMENT,
        AnswerType.TAG,
        _port_aware_route_instrument_control_valve,
    ),
    "marker_has_junction": OracleImpl(
        QuestionFamily.CROSSING, AnswerType.BOOLEAN, _marker_has_junction
    ),
}


def evaluate_oracle(graph: DiagramGraph, program: str, arguments: dict[str, Any]) -> OracleResult:
    """Recompute a reference answer, failing closed on unknown programs."""
    implementation = ORACLE_PROGRAMS.get(program)
    if implementation is None:
        raise UnknownOracleProgram(f"unsupported oracle program: {program!r}")
    if not isinstance(arguments, dict):
        raise OracleArgumentError("oracle arguments must be a mapping")
    result = implementation.compute(graph, dict(arguments))
    if result.answer_type is not implementation.answer_type:
        raise OracleArgumentError(f"{program} returned the wrong answer type")
    return result


def oracle_family(program: str) -> QuestionFamily | None:
    """Return the declared family for a program, or None if unsupported."""
    implementation = ORACLE_PROGRAMS.get(program)
    return implementation.family if implementation else None


__all__ = [
    "ORACLE_PROGRAMS",
    "OracleArgumentError",
    "OracleImpl",
    "OracleResult",
    "UnknownOracleProgram",
    "evaluate_oracle",
    "oracle_family",
]
