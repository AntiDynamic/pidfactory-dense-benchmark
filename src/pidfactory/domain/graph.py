"""NetworkX adapters and executable graph queries.

All path queries operate on the process-pipe projection unless explicitly stated.
Signal and measurement edges can never create process reachability.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass

import networkx as nx

from pidfactory.canonical import canonical_hash
from pidfactory.domain.schema import ComponentType, DiagramGraph, EdgeKind

ProcessPath = tuple[list[str], list[str]]


@dataclass(frozen=True, slots=True)
class RouteEnumerationResult:
    """A route listing whose completeness and termination reason are explicit."""

    routes: tuple[ProcessPath, ...]
    complete: bool
    explored_states: int
    termination_reason: str


class RouteEnumerationLimitExceeded(ValueError):
    """Raised by the compatibility list API when its explicit cap truncates."""

    def __init__(self, result: RouteEnumerationResult, max_paths: int) -> None:
        self.result = result
        self.max_paths = max_paths
        super().__init__(
            f"route enumeration exceeded max_paths={max_paths}; "
            f"at least {len(result.routes) + 1} routes exist"
        )


def build_multigraph(graph: DiagramGraph) -> nx.MultiDiGraph:
    """Build a directed multigraph with connections as stable edge keys."""
    result = nx.MultiDiGraph()
    for component in graph.components:
        result.add_node(
            component.id,
            label=component.tag,
            node_type=component.type.value,
            is_junction=False,
        )
    for junction in graph.junctions:
        result.add_node(
            junction.id,
            label=junction.tag,
            node_type=junction.kind,
            is_junction=True,
        )
    for connection in graph.connections:
        result.add_edge(
            graph.endpoint_owner_id(connection.source),
            graph.endpoint_owner_id(connection.target),
            key=connection.id,
            kind=connection.kind.value,
            service=connection.service,
            design_direction=connection.design_direction,
        )
    return result


def process_projection(graph: DiagramGraph) -> nx.DiGraph:
    """Return a simple directed graph containing process-pipe edges only."""
    projection = nx.DiGraph()
    projection.add_nodes_from(build_multigraph(graph).nodes)
    for connection in graph.connections:
        if connection.kind is not EdgeKind.PROCESS_PIPE:
            continue
        projection.add_edge(
            graph.endpoint_owner_id(connection.source),
            graph.endpoint_owner_id(connection.target),
            connection_id=connection.id,
        )
    return projection


def process_neighbors(graph: DiagramGraph, node_id: str) -> set[str]:
    """Return immediate downstream process neighbors of *node_id*."""
    projection = process_projection(graph)
    if node_id not in projection:
        return set()
    return set(projection.successors(node_id))


def process_predecessors(graph: DiagramGraph, node_id: str) -> set[str]:
    """Return immediate upstream process neighbors of *node_id*."""
    projection = process_projection(graph)
    if node_id not in projection:
        return set()
    return set(projection.predecessors(node_id))


def _allowed(node: str, avoid: frozenset[str]) -> bool:
    return node not in avoid


def reachable(
    graph: DiagramGraph,
    source_id: str,
    target_id: str,
    *,
    avoid: Iterable[str] = (),
) -> bool:
    """Return whether a process-pipe route exists from source to target.

    ``avoid`` removes nodes from the route. This is structural reachability under
    the declared design direction; it is not a claim about operating flow.
    """
    blocked = frozenset(avoid)
    projection = process_projection(graph)
    if source_id not in projection or target_id not in projection:
        return False
    if source_id in blocked or target_id in blocked:
        return False
    if source_id == target_id:
        return True
    seen = {source_id}
    queue = deque([source_id])
    while queue:
        current = queue.popleft()
        for neighbor in projection.successors(current):
            if neighbor in seen or not _allowed(neighbor, blocked):
                continue
            if neighbor == target_id:
                return True
            seen.add(neighbor)
            queue.append(neighbor)
    return False


def find_process_path(
    graph: DiagramGraph,
    source_id: str,
    target_id: str,
    *,
    avoid: Iterable[str] = (),
) -> tuple[list[str], list[str]] | None:
    """Return one process route as ``(node_ids, connection_ids)`` or ``None``."""
    blocked = frozenset(avoid)
    projection = process_projection(graph)
    if source_id not in projection or target_id not in projection:
        return None
    if source_id in blocked or target_id in blocked:
        return None
    if source_id == target_id:
        return [source_id], []
    queue: deque[str] = deque([source_id])
    previous: dict[str, tuple[str, str]] = {}
    seen = {source_id}
    while queue:
        current = queue.popleft()
        for neighbor, attrs in projection[current].items():
            connection_id = str(attrs["connection_id"])
            if neighbor in seen or not _allowed(neighbor, blocked):
                continue
            previous[neighbor] = (current, connection_id)
            if neighbor == target_id:
                nodes = [target_id]
                edges: list[str] = []
                cursor = target_id
                while cursor != source_id:
                    before, edge_id = previous[cursor]
                    nodes.append(before)
                    edges.append(edge_id)
                    cursor = before
                nodes.reverse()
                edges.reverse()
                return nodes, edges
            seen.add(neighbor)
            queue.append(neighbor)
    return None


def enumerate_process_paths_bounded(
    graph: DiagramGraph,
    source_id: str,
    target_id: str,
    *,
    avoid: Iterable[str] = (),
    max_paths: int | None = None,
) -> RouteEnumerationResult:
    """Enumerate simple routes and report whether the result is complete.

    When ``max_paths`` is set, a further route is searched for before
    ``complete`` is set false, so a
    graph with exactly ``max_paths`` routes is not mistaken for a truncated
    result. Excluded endpoints invalidate the query, including the source and
    destination themselves. Cyclic graphs use simple-path semantics.
    """
    if max_paths is not None and max_paths < 1:
        raise ValueError("max_paths must be a positive integer")
    blocked = frozenset(avoid)
    projection = process_projection(graph)
    if source_id not in projection or target_id not in projection:
        return RouteEnumerationResult((), True, 0, "endpoint_missing")
    if source_id in blocked or target_id in blocked:
        return RouteEnumerationResult((), True, 0, "endpoint_excluded")
    if source_id == target_id:
        return RouteEnumerationResult((([source_id], []),), True, 0, "exhausted")
    adjacency: dict[str, list[tuple[str, str]]] = {}
    for connection in graph.connections:
        if connection.kind is not EdgeKind.PROCESS_PIPE:
            continue
        source = graph.endpoint_owner_id(connection.source)
        target = graph.endpoint_owner_id(connection.target)
        adjacency.setdefault(source, []).append((target, connection.id))
    results: list[ProcessPath] = []
    explored_states = 0
    overflow = False
    stack: list[tuple[str, list[str], list[str], frozenset[str]]] = [
        (source_id, [source_id], [], frozenset({source_id}))
    ]
    while stack and not overflow:
        current, nodes, edges, visited = stack.pop()
        explored_states += 1
        for neighbor, connection_id in adjacency.get(current, []):
            if neighbor in blocked:
                continue
            if neighbor == target_id:
                results.append(([*nodes, neighbor], [*edges, connection_id]))
                if max_paths is not None and len(results) > max_paths:
                    overflow = True
                    break
            elif neighbor not in visited:
                stack.append(
                    (
                        neighbor,
                        [*nodes, neighbor],
                        [*edges, connection_id],
                        visited | {neighbor},
                    )
                )
    ordered = tuple(sorted(results if max_paths is None else results[:max_paths]))
    return RouteEnumerationResult(
        ordered,
        not overflow and not stack,
        explored_states,
        "path_limit" if overflow else "exhausted",
    )


def enumerate_process_paths(
    graph: DiagramGraph,
    source_id: str,
    target_id: str,
    *,
    avoid: Iterable[str] = (),
    max_paths: int | None = None,
) -> list[ProcessPath]:
    """Enumerate simple process routes, failing closed if an explicit cap truncates.

    With no ``max_paths`` the result is complete. Call
    :func:`enumerate_process_paths_bounded` when a caller can use an explicit
    incomplete result (for example, to establish that at least two routes
    exist).
    """
    if max_paths is None:
        # Finite on a finite graph under simple-path semantics, though callers
        # with large graphs should prefer a bounded query or DAG dynamic
        # programming when they need only a count.
        result = enumerate_process_paths_bounded(graph, source_id, target_id, avoid=avoid)
    else:
        result = enumerate_process_paths_bounded(
            graph, source_id, target_id, avoid=avoid, max_paths=max_paths
        )
    if not result.complete:
        assert max_paths is not None
        raise RouteEnumerationLimitExceeded(result, max_paths)
    return list(result.routes)


def reachable_by_enumeration(
    graph: DiagramGraph,
    source_id: str,
    target_id: str,
    *,
    avoid: Iterable[str] = (),
) -> bool:
    """Second, implementation-independent reachability check."""
    return bool(
        enumerate_process_paths_bounded(
            graph, source_id, target_id, avoid=avoid, max_paths=1
        ).routes
    )


def direct_connection(graph: DiagramGraph, node_a: str, node_b: str) -> list[str]:
    """Return process-pipe connection IDs directly joining two nodes."""
    return [
        connection.id
        for connection in graph.connections
        if connection.kind is EdgeKind.PROCESS_PIPE
        and {graph.endpoint_owner_id(connection.source), graph.endpoint_owner_id(connection.target)}
        == {node_a, node_b}
    ]


def outgoing_process_degree(graph: DiagramGraph, node_id: str) -> int:
    """Return the number of outgoing process connections from a node."""
    return sum(
        1
        for connection in graph.connections
        if connection.kind is EdgeKind.PROCESS_PIPE
        and graph.endpoint_owner_id(connection.source) == node_id
    )


def count_components(graph: DiagramGraph, component_type: ComponentType) -> int:
    """Count graph components of a given type."""
    return sum(1 for component in graph.components if component.type is component_type)


def semantic_graph_hash(graph: DiagramGraph) -> str:
    """Stable hash of the semantic graph, excluding layout and run provenance."""
    return canonical_hash(graph.canonical_dict())
