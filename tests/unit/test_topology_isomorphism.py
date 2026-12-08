"""Adversarial typed-multigraph topology classification tests.

These specifically cover the NetworkX MultiDiGraph edge-match contract: the
matcher receives ``{edge_key: attribute_dict}`` mappings, not plain attribute
dicts. A naive ``first.get("kind")`` check silently compares None to None and
makes every edge kind equivalent.
"""

from __future__ import annotations

import networkx as nx

from pidfactory.diversity import (
    diversity_summary,
    multi_edge_match,
    topology_classes,
    typed_graph,
)
from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.schema import (
    ComponentType,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    PatternId,
)


def _relabel(graph: DiagramGraph, prefix: str = "R") -> DiagramGraph:
    """Rewrite every ID and tag while preserving all semantic relationships."""
    component_map = {
        component.id: f"{prefix}C{index:03d}" for index, component in enumerate(graph.components)
    }
    junction_map = {
        junction.id: f"{prefix}J{index:03d}" for index, junction in enumerate(graph.junctions)
    }
    connection_map = {
        connection.id: f"{prefix}E{index:03d}" for index, connection in enumerate(graph.connections)
    }

    components = tuple(
        component.model_copy(
            update={
                "id": component_map[component.id],
                "tag": f"{prefix}-TAG-{index:03d}",
                "ports": tuple(
                    port.model_copy(
                        update={
                            "id": f"{component_map[component.id]}.p{pindex:02d}",
                            "component_id": component_map[component.id],
                        }
                    )
                    for pindex, port in enumerate(component.ports)
                ),
            }
        )
        for index, component in enumerate(graph.components)
    )
    junctions = tuple(
        junction.model_copy(
            update={"id": junction_map[junction.id], "tag": f"{prefix}-JTAG-{index:03d}"}
        )
        for index, junction in enumerate(graph.junctions)
    )

    def remap(endpoint: Endpoint) -> Endpoint:
        if endpoint.kind == "junction":
            return endpoint.model_copy(update={"id": junction_map[endpoint.id]})
        port = graph.port_map()[endpoint.id]
        new_component = component_map[port.component_id]
        # Preserve the port's semantic position in its owner.
        owner = graph.component_map()[port.component_id]
        position = [item.id for item in owner.ports].index(port.id)
        return endpoint.model_copy(update={"id": f"{new_component}.p{position:02d}"})

    connections = tuple(
        connection.model_copy(
            update={
                "id": connection_map[connection.id],
                "source": remap(connection.source),
                "target": remap(connection.target),
            }
        )
        for connection in graph.connections
    )
    return graph.model_copy(
        update={
            "id": f"{prefix}-graph",
            "components": components,
            "junctions": junctions,
            "connections": connections,
        }
    )


def _reordered(graph: DiagramGraph) -> DiagramGraph:
    reversed_components = tuple(reversed(graph.components))
    reversed_junctions = tuple(reversed(graph.junctions))
    reversed_connections = tuple(reversed(graph.connections))
    return graph.model_copy(
        update={
            "components": reversed_components,
            "junctions": reversed_junctions,
            "connections": reversed_connections,
        }
    )


def _classes(*graphs: DiagramGraph) -> list[list[int]]:
    return topology_classes(list(graphs))


def test_relabeled_ids_tags_and_junctions_are_one_class() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    assert graph.junctions, "bypass must contain junctions"
    assert _classes(graph, _relabel(graph, "A"), _relabel(graph, "B")) == [[0, 1, 2]]


def test_reordered_insertion_is_one_class() -> None:
    graph = compose_graph(PatternId.MEASUREMENT_CONTROL, seed=42, attempt_index=0)
    assert _classes(graph, _reordered(graph)) == [[0, 1]]


def test_editorial_metadata_and_layout_are_ignored() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    changed = graph.model_copy(
        update={
            "layout_key": "top-bottom",
            "metadata": {
                **graph.metadata,
                "layout_hints": {
                    key: [999.0, 999.0] for key in graph.metadata.get("layout_hints", {})
                },
                "render_size": [768, 480],
            },
        }
    )
    assert _classes(graph, changed) == [[0, 1]]


def test_edge_kind_change_is_a_distinct_class_even_with_parallel_edges() -> None:
    graph = compose_graph(PatternId.SPLIT_MERGE, seed=42, attempt_index=0)
    changed = graph.model_copy(
        update={
            "connections": tuple(
                connection.model_copy(update={"kind": EdgeKind.CONTROL_SIGNAL})
                if connection.id == graph.connections[1].id
                else connection
                for connection in graph.connections
            )
        }
    )
    first, second = typed_graph(graph), typed_graph(changed)
    # Direct check of the corrected nested edge matcher.
    assert not nx.is_isomorphic(first, second, edge_match=multi_edge_match)
    assert _classes(graph, changed) == [[0], [1]]


def test_parallel_edge_kind_multiset_change_is_detected() -> None:
    graph = compose_graph(PatternId.SPLIT_MERGE, seed=42, attempt_index=0)
    # Add a parallel process edge between the same component/junction pair.
    original = graph.connections[0]
    parallel = original.model_copy(update={"id": "L900"})
    with_parallel = graph.model_copy(update={"connections": (*graph.connections, parallel)})
    pipe_to_signal = with_parallel.model_copy(
        update={
            "connections": tuple(
                connection.model_copy(update={"kind": EdgeKind.CONTROL_SIGNAL})
                if connection.id == parallel.id
                else connection
                for connection in with_parallel.connections
            )
        }
    )
    assert _classes(with_parallel, pipe_to_signal) == [[0], [1]]


def test_component_type_change_is_a_distinct_class() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    valve = next(item for item in graph.components if item.type is ComponentType.VALVE)
    changed = graph.model_copy(
        update={
            "components": tuple(
                component.model_copy(update={"type": ComponentType.EXCHANGER})
                if component.id == valve.id
                else component
                for component in graph.components
            )
        }
    )
    assert _classes(graph, changed) == [[0], [1]]


def test_connectivity_rewrite_is_a_distinct_class() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    first_pipe = graph.connections[0]
    changed = graph.model_copy(
        update={
            "connections": tuple(item for item in graph.connections if item.id != first_pipe.id)
        }
    )
    assert _classes(graph, changed) == [[0], [1]]


def test_junction_kind_is_semantic_but_id_is_not() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    junction = graph.junctions[0]
    changed_junction_kind = graph.model_copy(
        update={
            "junctions": tuple(
                item.model_copy(update={"kind": "merge"}) if item.id == junction.id else item
                for item in graph.junctions
            )
        }
    )
    # tee -> merge is a documented semantic difference in the drawing grammar
    assert _classes(graph, changed_junction_kind) == [[0], [1]]


def test_summary_reports_class_membership() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    summary = diversity_summary(
        [graph, _relabel(graph, "X"), _relabel(graph, "Y")],
        graph_hashes=["a", "a", "b"],
        representative_ids=["id-0", "id-1", "id-2"],
    )
    assert summary["tag_distinct_graph_count"] == 2
    assert summary["topology_distinct_graph_count"] == 1
    assert summary["topology_classes"][0]["representative_id"] == "id-0"
    assert summary["topology_classes"][0]["member_ids"] == ["id-0", "id-1", "id-2"]
