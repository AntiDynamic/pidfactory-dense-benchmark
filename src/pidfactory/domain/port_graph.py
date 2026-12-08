"""Port-aware process traversal for versioned multi-circuit equipment.

Legacy two-port components retain their established input-to-output behavior.
Multi-port components conduct only through explicitly declared transitions;
process, utility, measurement and control relationships are never collapsed
into one component node by this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

import networkx as nx

from pidfactory.domain.schema import DiagramGraph, EdgeKind, PortMedium, PortRole


@dataclass(frozen=True)
class PortPath:
    """A port-level route, including external pipes and internal transitions."""

    nodes: tuple[str, ...]
    connection_ids: tuple[str, ...]
    transition_ids: tuple[str, ...]


@dataclass(frozen=True)
class PortPathEnumerationResult:
    """Bounded, explicit path enumeration over visible process ports."""

    paths: tuple[PortPath, ...]
    complete: bool
    explored_paths: int
    termination_reason: str


def process_port_projection(graph: DiagramGraph) -> nx.DiGraph:
    """Build a directed process network over ports and explicit junctions.

    External process pipes connect their declared ports. Inside a component,
    `internal_transitions` declare permitted movement between ports. For
    backward compatibility only, a legacy component with exactly one process
    input and one process output receives the historical implicit transition.
    A multi-port component without transitions is a closed boundary.
    """
    result = nx.DiGraph()
    for port in graph.port_map().values():
        if port.medium is PortMedium.PROCESS:
            result.add_node(port.id, node_kind="port", component_id=port.component_id)
    for junction in graph.junctions:
        if junction.medium is PortMedium.PROCESS:
            result.add_node(junction.id, node_kind="junction")

    for connection in graph.connections:
        if connection.kind is not EdgeKind.PROCESS_PIPE:
            continue
        source = connection.source.id
        target = connection.target.id
        if source not in result or target not in result:
            continue
        result.add_edge(
            source,
            target,
            edge_kind="process_pipe",
            connection_id=connection.id,
            transition_id=None,
        )

    for component in graph.components:
        process_ports = tuple(port for port in component.ports if port.medium is PortMedium.PROCESS)
        transitions = tuple(
            item for item in component.internal_transitions if item.medium is PortMedium.PROCESS
        )
        if transitions:
            for transition in transitions:
                if transition.source_port_id in result and transition.target_port_id in result:
                    result.add_edge(
                        transition.source_port_id,
                        transition.target_port_id,
                        edge_kind="internal_transition",
                        connection_id=None,
                        transition_id=transition.id,
                    )
        elif len(process_ports) == 2:
            inputs = [port for port in process_ports if port.role is PortRole.PROCESS_IN]
            outputs = [port for port in process_ports if port.role is PortRole.PROCESS_OUT]
            if len(inputs) == len(outputs) == 1:
                result.add_edge(
                    inputs[0].id,
                    outputs[0].id,
                    edge_kind="legacy_two_port_transition",
                    connection_id=None,
                    transition_id=None,
                )
    return result


def find_port_process_path(
    graph: DiagramGraph, source_port_id: str, target_port_id: str
) -> PortPath | None:
    """Return one directed port route, or ``None`` if the ports are disconnected."""
    port_map = graph.port_map()
    source = port_map.get(source_port_id)
    target = port_map.get(target_port_id)
    if (
        source is None
        or target is None
        or source.medium is not PortMedium.PROCESS
        or target.medium is not PortMedium.PROCESS
    ):
        return None
    projection = process_port_projection(graph)
    if source_port_id not in projection or target_port_id not in projection:
        return None
    try:
        nodes = tuple(nx.shortest_path(projection, source_port_id, target_port_id))
    except nx.NetworkXNoPath:
        return None
    connection_ids: list[str] = []
    transition_ids: list[str] = []
    for left, right in pairwise(nodes):
        edge = projection[left][right]
        connection_id = edge.get("connection_id")
        transition_id = edge.get("transition_id")
        if isinstance(connection_id, str):
            connection_ids.append(connection_id)
        if isinstance(transition_id, str):
            transition_ids.append(transition_id)
    return PortPath(nodes, tuple(connection_ids), tuple(transition_ids))


def enumerate_port_process_paths(
    graph: DiagramGraph,
    source_port_id: str,
    target_port_id: str,
    *,
    max_paths: int = 4096,
) -> PortPathEnumerationResult:
    """Enumerate simple port-aware routes, reporting any configured truncation."""
    if max_paths < 1:
        raise ValueError("max_paths must be at least 1")
    projection = process_port_projection(graph)
    if (
        source_port_id not in projection
        or target_port_id not in projection
        or graph.port_map().get(source_port_id) is None
        or graph.port_map().get(target_port_id) is None
    ):
        return PortPathEnumerationResult((), True, 0, "invalid_or_nonprocess_endpoint")
    iterator = iter(nx.all_simple_paths(projection, source_port_id, target_port_id))
    paths: list[PortPath] = []
    for nodes in iterator:
        if len(paths) == max_paths:
            return PortPathEnumerationResult(
                tuple(paths), False, len(paths) + 1, "max_paths_exceeded"
            )
        connection_ids: list[str] = []
        transition_ids: list[str] = []
        for left, right in pairwise(nodes):
            edge = projection[left][right]
            connection_id = edge.get("connection_id")
            transition_id = edge.get("transition_id")
            if isinstance(connection_id, str):
                connection_ids.append(connection_id)
            if isinstance(transition_id, str):
                transition_ids.append(transition_id)
        paths.append(PortPath(tuple(nodes), tuple(connection_ids), tuple(transition_ids)))
    return PortPathEnumerationResult(tuple(paths), True, len(paths), "exhausted")


def port_process_reachable(graph: DiagramGraph, source_port_id: str, target_port_id: str) -> bool:
    """Check exact directed reachability without collapsing equipment ports."""
    port_map = graph.port_map()
    source = port_map.get(source_port_id)
    target = port_map.get(target_port_id)
    if (
        source is None
        or target is None
        or source.medium is not PortMedium.PROCESS
        or target.medium is not PortMedium.PROCESS
    ):
        return False
    projection = process_port_projection(graph)
    return (
        source_port_id in projection
        and target_port_id in projection
        and nx.has_path(projection, source_port_id, target_port_id)
    )


def edge_kind_is_allowed_on_port(graph: DiagramGraph, port_id: str, edge_kind: EdgeKind) -> bool:
    """Check a port's declared medium against an external connection class."""
    port = graph.port_map().get(port_id)
    if port is None:
        return False
    expected = {
        EdgeKind.PROCESS_PIPE: PortMedium.PROCESS,
        EdgeKind.UTILITY_PIPE: PortMedium.UTILITY,
        EdgeKind.MEASUREMENT_LINK: PortMedium.SIGNAL,
        EdgeKind.CONTROL_SIGNAL: PortMedium.SIGNAL,
    }[edge_kind]
    return port.medium is expected
