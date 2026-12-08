"""Computed graph and drawing difficulty metrics.

Difficulty is measured from the final semantic graph and geometry, not asserted
by question templates. These metrics are diagnostics: they guide balanced
sampling and reporting, and they never change an oracle answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

from pidfactory.domain.graph import enumerate_process_paths_bounded, process_projection
from pidfactory.domain.schema import ComponentType, DiagramGraph, EdgeKind
from pidfactory.layout.geometry import GeometryIR


@dataclass(frozen=True)
class ComplexityMetrics:
    """Structural and visual complexity features for one graph/layout."""

    component_count: int
    junction_count: int
    connection_count: int
    process_edge_count: int
    signal_edge_count: int
    instrument_count: int
    max_process_out_degree: int
    path_multiplicity: int
    path_multiplicity_truncated: bool
    longest_process_path_edges: int
    longest_path_truncated: bool
    crossing_count: int
    label_density: int
    route_length: float
    score: int
    band: str

    def as_dict(self) -> dict[str, object]:
        return {
            "component_count": self.component_count,
            "junction_count": self.junction_count,
            "connection_count": self.connection_count,
            "process_edge_count": self.process_edge_count,
            "signal_edge_count": self.signal_edge_count,
            "instrument_count": self.instrument_count,
            "max_process_out_degree": self.max_process_out_degree,
            "path_multiplicity": self.path_multiplicity,
            "path_multiplicity_truncated": self.path_multiplicity_truncated,
            "longest_process_path_edges": self.longest_process_path_edges,
            "longest_path_truncated": self.longest_path_truncated,
            "crossing_count": self.crossing_count,
            "label_density": self.label_density,
            "route_length": round(self.route_length, 2),
            "score": self.score,
            "band": self.band,
        }


def _band(score: int) -> str:
    if score <= 8:
        return "easy"
    if score <= 16:
        return "moderate"
    return "hard"


def compute_complexity(
    graph: DiagramGraph, geometry: GeometryIR | None = None
) -> ComplexityMetrics:
    """Compute structural complexity and an optional layout-based route length."""
    process_edges = [
        connection for connection in graph.connections if connection.kind is EdgeKind.PROCESS_PIPE
    ]
    signal_edges = [
        connection
        for connection in graph.connections
        if connection.kind in {EdgeKind.CONTROL_SIGNAL, EdgeKind.MEASUREMENT_LINK}
    ]
    instruments = [
        component
        for component in graph.components
        if component.type
        in {
            ComponentType.PRESSURE_TRANSMITTER,
            ComponentType.CONTROLLER,
            ComponentType.CONTROL_VALVE,
        }
    ]
    out_degree: dict[str, int] = {}
    for connection in process_edges:
        owner = graph.endpoint_owner_id(connection.source)
        out_degree[owner] = out_degree.get(owner, 0) + 1
    inlets = [item for item in graph.components if item.type is ComponentType.INLET]
    outlets = [item for item in graph.components if item.type is ComponentType.OUTLET]
    paths: list[tuple[list[str], list[str]]] = []
    path_multiplicity_truncated = False
    path_limit = 32
    if inlets and outlets:
        for source in inlets:
            for target in outlets:
                remaining = path_limit - len(paths)
                if remaining <= 0:
                    path_multiplicity_truncated = True
                    break
                path_result = enumerate_process_paths_bounded(
                    graph, source.id, target.id, max_paths=remaining
                )
                pair_paths = list(path_result.routes)
                if not path_result.complete:
                    path_multiplicity_truncated = True
                paths.extend(pair_paths)
            if path_multiplicity_truncated:
                break
    projection = process_projection(graph)
    longest_path_edges = 0
    longest_path_truncated = False
    visited_states = 0
    state_limit = 10_000
    # Generated process graphs are bounded and expected to be acyclic. Compute
    # a longest simple path defensively, returning the exact max for this small
    # graph and avoiding a false DAG assumption on corrupted artifacts.
    if projection.number_of_nodes() <= 40:

        def visit(current: str, visited: frozenset[str]) -> None:
            nonlocal longest_path_edges, longest_path_truncated, visited_states
            if visited_states >= state_limit:
                longest_path_truncated = True
                return
            visited_states += 1
            longest_path_edges = max(longest_path_edges, len(visited) - 1)
            for neighbor in projection.successors(current):
                if neighbor not in visited:
                    visit(neighbor, visited | {neighbor})

        for source in projection.nodes:
            visit(source, frozenset({source}))
    else:
        longest_path_truncated = True
    raw_crossings = graph.metadata.get("crossing_ids", [])
    crossing_count = len(raw_crossings) if isinstance(raw_crossings, list) else 0
    if geometry is not None:
        crossing_count = max(crossing_count, len(geometry.crossings))
        route_length = sum(
            abs(point_b.x - point_a.x) + abs(point_b.y - point_a.y)
            for points in geometry.routes.values()
            for point_a, point_b in pairwise(points)
        )
    else:
        route_length = 0.0
    label_density = len(graph.components) + len(graph.junctions)
    score = (
        len(graph.components)
        + len(graph.junctions)
        + len(process_edges)
        + max(out_degree.values(), default=0)
        + min(len(paths), 8)
        + crossing_count
        + len(instruments)
    )
    return ComplexityMetrics(
        component_count=len(graph.components),
        junction_count=len(graph.junctions),
        connection_count=len(graph.connections),
        process_edge_count=len(process_edges),
        signal_edge_count=len(signal_edges),
        instrument_count=len(instruments),
        max_process_out_degree=max(out_degree.values(), default=0),
        path_multiplicity=len(paths),
        path_multiplicity_truncated=path_multiplicity_truncated,
        longest_process_path_edges=longest_path_edges,
        longest_path_truncated=longest_path_truncated,
        crossing_count=crossing_count,
        label_density=label_density,
        route_length=route_length,
        score=score,
        band=_band(score),
    )


__all__ = ["ComplexityMetrics", "compute_complexity"]
