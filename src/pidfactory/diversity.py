"""Rigorous, tag-invariant topology classification for typed P&ID graphs.

Two counts are reported and must not be confused:

``tag_distinct_graph_count``
    Number of distinct semantic graph hashes (tags, IDs and layout included).

``topology_distinct_graph_count``
    Number of exact typed-isomorphism classes. Component/junction IDs, tags,
    edge IDs, layout hints, coordinates and free-text service captions are
    ignored. Component types, component port interfaces, junction kinds, edge
    kinds, port roles/mediums, connection direction and parallel-edge
    multiplicities are preserved.

NetworkX ``MultiDiGraph`` passes ``edge_match`` a mapping of the form
``{edge_key: attribute_dict}``. A matcher that calls ``first.get("kind")`` on
that mapping silently compares ``None`` to ``None`` and therefore treats every
edge as equivalent. ``multi_edge_match`` below compares multisets of complete
attribute tuples instead, which is both correct for parallel edges and
invariant to edge insertion order.

Weisfeiler-Lehman hashing is used **only** as a prefilter. Its projection uses
an insertion-order-invariant multiset of parallel-edge kinds on each pair, so
isomorphic inputs always share a bucket; hash collisions can only add extra
exact checks, never a false distinction.

Scope decision: component *type* (e.g. valve vs control valve) and junction
*kind* are structural and included. Free-text ``service`` strings such as
"main route" are human captions, not topology, and excluded; bypass structure
is already represented by the junction/edge topology.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import Any

import networkx as nx

from pidfactory.domain.schema import DiagramGraph

_EDGE_FIELDS: tuple[str, ...] = (
    "kind",
    "source_role",
    "target_role",
    "source_medium",
    "target_medium",
    "design_direction",
    "circuit_id",
)


def _endpoint_semantics(graph: DiagramGraph, endpoint: Any) -> tuple[str, str]:
    """Return a semantic (role, medium) pair, never a raw node or port ID."""
    if endpoint.kind == "junction":
        junction = graph.junction_map().get(endpoint.id)
        return ("junction", junction.medium.value if junction is not None else "unknown")
    port = graph.port_map().get(endpoint.id)
    if port is None:
        return ("unknown", "unknown")
    return (port.role.value, port.medium.value)


def typed_graph(graph: DiagramGraph) -> nx.MultiDiGraph:
    """Project a graph onto its structural, tag-free, ID-free types."""
    result = nx.MultiDiGraph()
    if graph.schema_version == "2.0":
        # Multi-port semantics cannot be represented by component-owner
        # nodes: doing so merges independent exchanger circuits. Preserve
        # component, port, junction, internal-transition and external-edge
        # relationships for the versioned regional profile.
        normalized_circuits: dict[str, str] = {}
        for component in graph.components:
            result.add_node(
                component.id,
                typ=component.type.value,
                kind="component",
                junction_kind="",
                ports=(),
                role="",
                medium="",
                circuit="",
            )
            circuit_numbers: dict[str, int] = {}
            for port in component.ports:
                if port.circuit_id is not None:
                    circuit_numbers.setdefault(port.circuit_id, len(circuit_numbers))
                    normalized_circuits[port.id] = str(circuit_numbers[port.circuit_id])
                result.add_node(
                    port.id,
                    typ="port",
                    kind="port",
                    junction_kind="",
                    ports=(),
                    role=port.role.value,
                    medium=port.medium.value,
                    circuit=normalized_circuits.get(port.id, ""),
                )
                result.add_edge(
                    component.id,
                    port.id,
                    kind="owns_port",
                    source_role="component",
                    target_role=port.role.value,
                    source_medium="",
                    target_medium=port.medium.value,
                    design_direction=False,
                    circuit_id=None,
                )
        for junction in graph.junctions:
            result.add_node(
                junction.id,
                typ="junction",
                kind="junction",
                junction_kind=junction.kind,
                ports=(),
                role="",
                medium=junction.medium.value,
                circuit="",
            )
        for component in graph.components:
            for transition in component.internal_transitions:
                result.add_edge(
                    transition.source_port_id,
                    transition.target_port_id,
                    kind="internal_transition",
                    source_role="internal",
                    target_role="internal",
                    source_medium=transition.medium.value,
                    target_medium=transition.medium.value,
                    design_direction=True,
                    circuit_id=normalized_circuits.get(transition.source_port_id, ""),
                )
        for connection in graph.connections:
            source_role, source_medium = _endpoint_semantics(graph, connection.source)
            target_role, target_medium = _endpoint_semantics(graph, connection.target)
            result.add_edge(
                connection.source.id,
                connection.target.id,
                kind=connection.kind.value,
                source_role=source_role,
                target_role=target_role,
                source_medium=source_medium,
                target_medium=target_medium,
                design_direction=bool(connection.design_direction),
                circuit_id=normalized_circuits.get(connection.source.id, ""),
            )
        return result

    for component in graph.components:
        result.add_node(
            component.id,
            typ=component.type.value,
            kind="component",
            junction_kind="",
            ports=tuple(sorted((port.role.value, port.medium.value) for port in component.ports)),
            role="",
            medium="",
            circuit="",
        )
    for junction in graph.junctions:
        result.add_node(
            junction.id,
            typ="junction",
            kind="junction",
            junction_kind=junction.kind,
            ports=(),
            role="",
            medium=junction.medium.value,
            circuit="",
        )
    for connection in graph.connections:
        source_role, source_medium = _endpoint_semantics(graph, connection.source)
        target_role, target_medium = _endpoint_semantics(graph, connection.target)
        result.add_edge(
            graph.endpoint_owner_id(connection.source),
            graph.endpoint_owner_id(connection.target),
            kind=connection.kind.value,
            source_role=source_role,
            target_role=target_role,
            source_medium=source_medium,
            target_medium=target_medium,
            design_direction=bool(connection.design_direction),
            circuit_id=None,
        )
    return result


def _node_match(first: Mapping[str, Any], second: Mapping[str, Any]) -> bool:
    return (
        first.get("typ") == second.get("typ")
        and first.get("kind") == second.get("kind")
        and first.get("junction_kind") == second.get("junction_kind")
        and first.get("ports") == second.get("ports")
        and first.get("role") == second.get("role")
        and first.get("medium") == second.get("medium")
        and first.get("circuit") == second.get("circuit")
    )


def _attribute_multiset(edge_map: Mapping[Any, Mapping[str, Any]]) -> Counter[tuple[Any, ...]]:
    """Count complete edge signatures from NetworkX's nested edge mapping."""
    return Counter(
        tuple(attributes.get(field) for field in _EDGE_FIELDS) for attributes in edge_map.values()
    )


def multi_edge_match(
    first: Mapping[Any, Mapping[str, Any]], second: Mapping[Any, Mapping[str, Any]]
) -> bool:
    """Compare parallel directed edges by their full typed attribute multiset."""
    return _attribute_multiset(first) == _attribute_multiset(second)


def _wl_signature(projected: nx.MultiDiGraph) -> str:
    """Invariant WL prefilter bucket; never the final equality decision."""
    simple = nx.Graph()
    for node, data in projected.nodes(data=True):
        simple.add_node(
            node,
            typ=data.get("typ"),
            kind=data.get("kind"),
            junction_kind=data.get("junction_kind"),
            ports=data.get("ports"),
        )
    parallel_kinds: dict[tuple[str, str], list[str]] = defaultdict(list)
    for source, target, data in projected.edges(data=True):
        parallel_kinds[(source, target)].append(str(data.get("kind")))
    for (source, target), kinds in parallel_kinds.items():
        simple.add_edge(source, target, kinds=tuple(sorted(kinds)))
    try:
        return str(
            nx.weisfeiler_lehman_graph_hash(
                simple,
                node_attr="typ",
                edge_attr="kinds",
                iterations=4,
            )
        )
    except (AttributeError, TypeError, ValueError):  # pragma: no cover - version dependent
        return "wl-unavailable"


def topology_classes(graphs: Sequence[DiagramGraph]) -> list[list[int]]:
    """Group indices of exactly typed-isomorphic graphs, deterministically."""
    projections = [typed_graph(graph) for graph in graphs]
    signatures = [_wl_signature(projection) for projection in projections]
    classes: list[list[int]] = []
    representatives: list[int] = []
    for index, projection in enumerate(projections):
        placed = False
        for class_index, representative in enumerate(representatives):
            if signatures[index] != signatures[representative]:
                continue
            if nx.is_isomorphic(
                projections[representative],
                projection,
                node_match=_node_match,
                edge_match=multi_edge_match,
            ):
                classes[class_index].append(index)
                placed = True
                break
        if not placed:
            representatives.append(index)
            classes.append([index])
    return classes


_TAG_SUFFIX = re.compile(r"^(.*?)(\d+)$")


def _tag_regularity(graphs: Sequence[DiagramGraph]) -> dict[str, Any]:
    """Audit numeric tag sequences that could support a text-only shortcut."""
    by_prefix: dict[str, set[int]] = defaultdict(set)
    numeric = 0
    total = 0
    for graph in graphs:
        tags = [component.tag for component in graph.components]
        tags.extend(junction.tag for junction in graph.junctions)
        for tag in tags:
            total += 1
            match = _TAG_SUFFIX.match(tag)
            if match is None:
                continue
            numeric += 1
            by_prefix[match.group(1)].add(int(match.group(2)))
    sequences: list[dict[str, Any]] = []
    for prefix, values in sorted(by_prefix.items()):
        if len(values) < 3:
            continue
        ordered = sorted(values)
        steps = {second - first for first, second in pairwise(ordered)}
        if len(steps) == 1 and next(iter(steps)) > 0:
            sequences.append(
                {
                    "prefix": prefix,
                    "count": len(ordered),
                    "step": next(iter(steps)),
                    "values": ordered[:8],
                }
            )
    return {
        "tags_total": total,
        "tags_with_numeric_suffix": numeric,
        "numeric_suffix_fraction": round(numeric / total, 6) if total else 0.0,
        "arithmetic_sequences": sequences,
        "limitation": (
            "No arithmetic sequence is evidence that tag numbers cannot encode "
            "other nonvisual cues; this is a deterministic screen, not a VLM test."
        ),
    }


def _structural_distributions(graphs: Sequence[DiagramGraph]) -> dict[str, Any]:
    """Report graph-derived distribution proxies with explicit scope limits."""
    degrees: Counter[int] = Counter()
    path_depths: Counter[int] = Counter()
    branches: Counter[int] = Counter()
    cycles: Counter[int] = Counter()
    crossings: Counter[int] = Counter()
    for graph in graphs:
        projected = typed_graph(graph)
        degrees.update(degree for _, degree in projected.degree())
        branches.update({sum(1 for _, degree in projected.out_degree() if degree > 1): 1})
        cycle_nodes = {node for cycle in nx.simple_cycles(projected) for node in cycle}
        cycles.update({len(cycle_nodes): 1})
        if nx.is_directed_acyclic_graph(projected):
            path_depths.update({nx.dag_longest_path_length(projected): 1})
        raw_crossings = graph.metadata.get("crossing_ids", [])
        crossing_count = len(raw_crossings) if isinstance(raw_crossings, list) else 0
        crossings.update({crossing_count: 1})
    return {
        "degree_histogram": dict(sorted(degrees.items())),
        "longest_path_depth_histogram": dict(sorted(path_depths.items())),
        "branch_node_count_histogram": dict(sorted(branches.items())),
        "cycle_node_count_histogram": dict(sorted(cycles.items())),
        "declared_crossing_count_histogram": dict(sorted(crossings.items())),
        "limitation": (
            "Typed graph proxies only; path depth is undefined for cyclic projections "
            "and is not calibrated to VLM difficulty."
        ),
    }


def diversity_summary(
    graphs: Sequence[DiagramGraph],
    *,
    graph_hashes: Sequence[str],
    representative_ids: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Compute both diversity counts plus per-class membership evidence."""
    if len(graphs) != len(graph_hashes):
        raise ValueError("graphs and graph_hashes must have equal length")
    if representative_ids is not None and len(representative_ids) != len(graphs):
        raise ValueError("representative_ids must have the same length as graphs")
    classes = topology_classes(graphs)
    sizes = sorted((len(group) for group in classes), reverse=True)
    layout_groups: dict[tuple[object, ...], list[int]] = defaultdict(list)
    for index, graph in enumerate(graphs):
        raw_hints = graph.metadata.get("layout_hints", {})
        quantized: list[tuple[str, int, int]] = []
        if isinstance(raw_hints, dict):
            for key, value in raw_hints.items():
                if isinstance(key, str) and isinstance(value, (list, tuple)) and len(value) == 2:
                    try:
                        quantized.append(
                            (key, round(float(value[0]) / 20), round(float(value[1]) / 20))
                        )
                    except (TypeError, ValueError):
                        continue
        layout_groups[(graph.layout_key, tuple(sorted(quantized)))].append(index)
    layout_sizes = sorted((len(group) for group in layout_groups.values()), reverse=True)
    combined: set[tuple[int, tuple[object, ...]]] = set()
    for topology_index, group in enumerate(classes):
        for member in group:
            signature = next(key for key, members in layout_groups.items() if member in members)
            combined.add((topology_index, signature))
    signatures: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for index, graph in enumerate(graphs):
        signatures[(len(graph.components), len(graph.junctions), len(graph.connections))].append(
            index
        )
    hard_negatives: list[dict[str, Any]] = []
    for signature, indices in sorted(signatures.items()):
        for position, first in enumerate(indices):
            for second in indices[position + 1 :]:
                if any(first in group and second in group for group in classes):
                    continue
                hard_negatives.append(
                    {
                        "first": representative_ids[first] if representative_ids else str(first),
                        "second": representative_ids[second] if representative_ids else str(second),
                        "signature": list(signature),
                    }
                )
    details = []
    for group in classes:
        member_ids = (
            [representative_ids[index] for index in group]
            if representative_ids
            else [str(index) for index in group]
        )
        details.append(
            {
                "representative_id": member_ids[0],
                "member_ids": member_ids,
                "size": len(group),
            }
        )
    return {
        "tag_distinct_graph_count": len(set(graph_hashes)),
        "topology_distinct_graph_count": len(classes),
        "topology_class_sizes": sizes,
        "layout_distinct_graph_count": len(layout_groups),
        "layout_class_sizes": layout_sizes,
        "topology_and_layout_distinct_count": len(combined),
        "layout_signature_method": (
            "20px-quantized layout_hints plus layout_key; visual arrangement proxy, "
            "not an isomorphism proof or a VLM-difficulty measurement"
        ),
        "topology_classes": details,
        "hard_negative_pairs": len(hard_negatives),
        "hard_negative_examples": hard_negatives[:12],
        "tag_regularity": _tag_regularity(graphs),
        "structural_distributions": _structural_distributions(graphs),
        "tag_distinct_is_topology_distinct": len(set(graph_hashes)) == len(classes),
        "method": (
            "invariant WL-4 prefilter + exact NetworkX typed MultiDiGraph isomorphism "
            "with parallel-edge attribute multiset matching"
        ),
    }


def compare_topology_splits(
    splits: Mapping[str, Sequence[DiagramGraph]],
) -> dict[str, Any]:
    """Report exact typed-topology overlap across named graph splits."""
    names = sorted(splits)
    per_split: dict[str, dict[str, Any]] = {}
    for name in names:
        graphs = list(splits[name])
        classes = topology_classes(graphs)
        per_split[name] = {
            "graph_count": len(graphs),
            "topology_class_count": len(classes),
            "class_sizes": sorted((len(group) for group in classes), reverse=True),
        }
    overlaps: list[dict[str, Any]] = []
    representatives: list[tuple[str, DiagramGraph, set[str]]] = []
    for name in names:
        for graph in splits[name]:
            projected = typed_graph(graph)
            matched = False
            for _, representative, member_splits in representatives:
                candidate = typed_graph(representative)
                if nx.is_isomorphic(
                    candidate, projected, node_match=_node_match, edge_match=multi_edge_match
                ):
                    member_splits.add(name)
                    matched = True
                    break
            if not matched:
                representatives.append((name, graph, {name}))
    for index, (_, graph, member_splits) in enumerate(representatives):
        if len(member_splits) > 1:
            overlaps.append(
                {
                    "topology_class": index,
                    "split_names": sorted(member_splits),
                    "node_count": len(graph.components) + len(graph.junctions),
                }
            )
    return {
        "per_split": per_split,
        "cross_split_overlap_count": len(overlaps),
        "cross_split_overlaps": overlaps,
        "method": "exact typed MultiDiGraph isomorphism; IDs, tags, layout, and service captions ignored",
    }


__all__ = [
    "compare_topology_splits",
    "diversity_summary",
    "multi_edge_match",
    "topology_classes",
    "typed_graph",
]
