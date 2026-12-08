"""Unit tests for the typed semantic graph and process-only queries."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.graph import (
    count_components,
    direct_connection,
    enumerate_process_paths,
    enumerate_process_paths_bounded,
    process_projection,
    reachable,
    reachable_by_enumeration,
    semantic_graph_hash,
)
from pidfactory.domain.schema import (
    Component,
    ComponentType,
    Connection,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    Junction,
    PatternId,
    Port,
    PortMedium,
    PortRole,
)
from pidfactory.validate import validate_graph


def _signal_only_graph() -> DiagramGraph:
    inlet = Component(
        id="IN",
        type=ComponentType.INLET,
        tag="IN-1",
        ports=(
            Port(
                id="IN.p", component_id="IN", role=PortRole.PROCESS_OUT, medium=PortMedium.PROCESS
            ),
            Port(id="IN.s", component_id="IN", role=PortRole.SIGNAL_OUT, medium=PortMedium.SIGNAL),
        ),
    )
    outlet = Component(
        id="OUT",
        type=ComponentType.OUTLET,
        tag="OUT-1",
        ports=(
            Port(
                id="OUT.p", component_id="OUT", role=PortRole.PROCESS_IN, medium=PortMedium.PROCESS
            ),
            Port(id="OUT.s", component_id="OUT", role=PortRole.SIGNAL_IN, medium=PortMedium.SIGNAL),
        ),
    )
    signal = Connection(
        id="S1",
        kind=EdgeKind.CONTROL_SIGNAL,
        source=Endpoint(kind="port", id="IN.s"),
        target=Endpoint(kind="port", id="OUT.s"),
    )
    return DiagramGraph(
        id="signal-only",
        pattern_id=PatternId.TRANSFER,
        components=(inlet, outlet),
        junctions=(),
        connections=(signal,),
        assumptions=("Test fixture only; no process connection exists.",),
        profile="unit-test",
        legend_version="pidfactory-legend-1.0",
    )


def test_all_patterns_have_internally_consistent_semantic_graphs() -> None:
    from pidfactory.domain.patterns import BUILDERS

    for pattern in BUILDERS:
        graph = BUILDERS[pattern](13, random.Random(1))
        report = validate_graph(graph)
        assert report.ok, (pattern.value, report.failed_codes())


def test_grammar_profiles_keep_legacy_default_and_opt_in_expansion() -> None:
    from pidfactory.config import GeneratorConfig, load_config
    from pidfactory.domain.patterns import EXPANDED_PATTERNS, LEGACY_PATTERNS
    from pidfactory.domain.rewrites import EXPANDED_OPERATORS, LEGACY_OPERATORS

    legacy = GeneratorConfig()
    expanded = load_config(None, grammar_profile="expanded_v2")
    example = load_config(Path("examples/expanded_v2.yaml"))
    explicit = load_config(None, grammar_profile="expanded_v2", patterns=["transfer"])
    direct_explicit = GeneratorConfig(grammar_profile="expanded_v2", patterns=(PatternId.TRANSFER,))
    assert legacy.patterns == LEGACY_PATTERNS
    assert legacy.rewrite_operators == LEGACY_OPERATORS
    assert expanded.patterns == EXPANDED_PATTERNS
    assert expanded.rewrite_operators == EXPANDED_OPERATORS
    assert example.grammar_profile == "expanded_v2"
    assert example.patterns == EXPANDED_PATTERNS
    assert explicit.patterns == (PatternId.TRANSFER,)
    assert explicit.rewrite_operators == EXPANDED_OPERATORS
    assert direct_explicit.patterns == (PatternId.TRANSFER,)
    try:
        compose_graph(PatternId.MULTI_STAGE, seed=42, attempt_index=0)
    except ValueError as exc:
        assert "expanded_v2" in str(exc)
    else:
        raise AssertionError("expanded pattern must require explicit profile opt-in")
    expanded_graph = compose_graph(
        PatternId.MULTI_STAGE,
        seed=42,
        attempt_index=0,
        grammar_profile="expanded_v2",
    )
    assert expanded_graph.metadata["grammar_profile"] == "expanded_v2"


def test_diagnostic_profile_defaults_to_diagnostic_patterns_and_priority_capabilities() -> None:
    from pidfactory.capabilities import PRIORITY_CAPABILITIES
    from pidfactory.config import GeneratorConfig, load_config
    from pidfactory.domain.patterns import DIAGNOSTIC_PATTERNS
    from pidfactory.domain.rewrites import EXPANDED_OPERATORS

    config = GeneratorConfig(grammar_profile="diagnostic_v3")
    no_targets = GeneratorConfig(grammar_profile="diagnostic_v3", target_capabilities=())
    example = load_config(Path("examples/diagnostic_v3.yaml"))
    assert config.patterns == DIAGNOSTIC_PATTERNS
    assert config.rewrite_operators == EXPANDED_OPERATORS
    assert config.target_capabilities == PRIORITY_CAPABILITIES
    assert no_targets.target_capabilities == ()
    assert example.grammar_profile == "diagnostic_v3"
    assert example.balance_families is False


def test_diagnostic_capability_and_family_quotas_are_not_silently_combined() -> None:
    from pidfactory.config import GeneratorConfig

    with pytest.raises(ValueError, match="separate sampling controls"):
        GeneratorConfig(
            grammar_profile="diagnostic_v3",
            target_capabilities=("multi_hop_connectivity",),
            balance_families=True,
        )


def test_bfs_and_path_enumeration_agree_for_all_component_pairs() -> None:
    from pidfactory.domain.patterns import EXPANDED_PATTERNS, LEGACY_PATTERNS

    for pattern in EXPANDED_PATTERNS:
        graph = compose_graph(
            pattern,
            seed=42,
            attempt_index=0,
            grammar_profile="expanded_v2" if pattern not in LEGACY_PATTERNS else "legacy_v1",
        )
        ids = [component.id for component in graph.components]
        for source in ids:
            for target in ids:
                assert reachable(graph, source, target) == reachable_by_enumeration(
                    graph, source, target
                ), (pattern.value, source, target)


def test_signal_edges_never_create_process_reachability() -> None:
    graph = _signal_only_graph()
    projection = process_projection(graph)
    assert projection.number_of_edges() == 0
    assert not reachable(graph, "IN", "OUT")
    assert not reachable_by_enumeration(graph, "IN", "OUT")
    assert enumerate_process_paths(graph, "IN", "OUT") == []


def test_excluded_source_and_destination_are_never_enumerated() -> None:
    graph = compose_graph(PatternId.SPLIT_MERGE, seed=42, attempt_index=0)
    route = enumerate_process_paths(
        graph,
        next(item.id for item in graph.components if item.type is ComponentType.INLET),
        next(item.id for item in graph.components if item.type is ComponentType.OUTLET),
    )[0][0]
    source, target = route[0], route[-1]
    middle = route[1]

    assert enumerate_process_paths(graph, source, target, avoid={source}) == []
    assert enumerate_process_paths(graph, source, target, avoid={target}) == []
    assert enumerate_process_paths(graph, source, target, avoid={middle}) == []
    assert reachable(graph, source, target, avoid={source}) is False
    assert reachable(graph, source, target, avoid={target}) is False
    assert reachable(graph, source, target, avoid={middle}) is False


def test_zero_length_route_requires_an_existing_unexcluded_node() -> None:
    graph = compose_graph(PatternId.SPLIT_MERGE, seed=42, attempt_index=0)
    node = graph.components[0].id

    assert enumerate_process_paths(graph, node, node) == [([node], [])]
    assert enumerate_process_paths(graph, node, node, avoid={node}) == []
    assert enumerate_process_paths(graph, "missing", "missing") == []
    assert reachable(graph, "missing", "missing") is False


def _layered_binary_route_graph(layer_count: int) -> DiagramGraph:
    """Build a simple layered diamond network with exactly 2**layer_count routes."""
    components: list[Component] = []

    def make_component(identifier: str, component_type: ComponentType) -> Component:
        port_defs = (
            Port(
                id=f"{identifier}.in",
                component_id=identifier,
                role=PortRole.PROCESS_IN,
                medium=PortMedium.PROCESS,
                side="left",
            ),
            Port(
                id=f"{identifier}.out",
                component_id=identifier,
                role=PortRole.PROCESS_OUT,
                medium=PortMedium.PROCESS,
                side="right",
            ),
        )
        component = Component(
            id=identifier,
            type=component_type,
            tag=f"{component_type.value}-{identifier}",
            ports=port_defs,
        )
        components.append(component)
        return component

    source = make_component("SOURCE", ComponentType.INLET)
    target = make_component("TARGET", ComponentType.OUTLET)
    junctions: list[Junction] = []
    connections: list[Connection] = []

    def connect(index: int, left: Endpoint, right: Endpoint) -> None:
        connections.append(
            Connection(
                id=f"E{index:03d}",
                kind=EdgeKind.PROCESS_PIPE,
                source=left,
                target=right,
            )
        )

    previous: Endpoint = Endpoint(kind="port", id=f"{source.id}.out")
    edge_index = 0
    for stage in range(layer_count):
        split_id, merge_id = f"SPLIT{stage}", f"MERGE{stage}"
        junctions.extend(
            (
                Junction(id=split_id, tag=f"J-{split_id}"),
                Junction(id=merge_id, tag=f"J-{merge_id}", kind="merge"),
            )
        )
        connect(edge_index, previous, Endpoint(kind="junction", id=split_id))
        edge_index += 1
        for branch in range(2):
            component = make_component(f"C{stage}_{branch}", ComponentType.VESSEL)
            connect(
                edge_index,
                Endpoint(kind="junction", id=split_id),
                Endpoint(kind="port", id=f"{component.id}.in"),
            )
            edge_index += 1
            connect(
                edge_index,
                Endpoint(kind="port", id=f"{component.id}.out"),
                Endpoint(kind="junction", id=merge_id),
            )
            edge_index += 1
        previous = Endpoint(kind="junction", id=merge_id)
    connect(edge_index, previous, Endpoint(kind="port", id=f"{target.id}.in"))

    return DiagramGraph(
        id="layered-binary-test",
        pattern_id=PatternId.SPLIT_MERGE,
        components=tuple(components),
        junctions=tuple(junctions),
        connections=tuple(connections),
        assumptions=("Unit-test graph with binary route layers.",),
        profile="unit-test",
        legend_version="pidfactory-legend-1.0",
    )


def test_bounded_path_enumeration_discloses_truncation_and_full_api_is_exact() -> None:
    graph = _layered_binary_route_graph(layer_count=7)
    result = enumerate_process_paths_bounded(graph, "SOURCE", "TARGET", max_paths=64)
    exact_limit_result = enumerate_process_paths_bounded(graph, "SOURCE", "TARGET", max_paths=128)

    assert len(result.routes) == 64
    assert result.complete is False
    assert result.termination_reason == "path_limit"
    assert len(exact_limit_result.routes) == 128
    assert exact_limit_result.complete is True
    assert enumerate_process_paths(graph, "SOURCE", "TARGET") == list(exact_limit_result.routes)
    with pytest.raises(ValueError, match="exceeded max_paths=64"):
        enumerate_process_paths(graph, "SOURCE", "TARGET", max_paths=64)


def test_simple_route_enumeration_terminates_on_cycles_without_reusing_nodes() -> None:
    graph = _layered_binary_route_graph(layer_count=3)
    cycle = Connection(
        id="BACKEDGE",
        kind=EdgeKind.PROCESS_PIPE,
        source=Endpoint(kind="junction", id="MERGE0"),
        target=Endpoint(kind="junction", id="SPLIT0"),
    )
    cyclic_graph = graph.model_copy(update={"connections": (*graph.connections, cycle)})

    routes = enumerate_process_paths(cyclic_graph, "SOURCE", "TARGET")

    assert len(routes) == 8
    assert all(len(nodes) == len(set(nodes)) for nodes, _ in routes)


def test_direct_connection_is_not_confused_with_indirect_route() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    direct_edges = [
        connection
        for connection in graph.connections
        if connection.kind is EdgeKind.PROCESS_PIPE
        and graph.endpoint_owner_id(connection.source) in graph.component_map()
        and graph.endpoint_owner_id(connection.target) in graph.component_map()
    ]
    assert direct_edges
    edge = direct_edges[0]
    source = graph.endpoint_owner_id(edge.source)
    target = graph.endpoint_owner_id(edge.target)
    assert edge.id in direct_connection(graph, source, target)
    assert count_components(graph, ComponentType.VESSEL) == 1


def test_semantic_hash_ignores_component_tuple_order() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=7, attempt_index=0)
    shuffled = graph.model_copy(update={"components": tuple(reversed(graph.components))})
    assert semantic_graph_hash(graph) == semantic_graph_hash(shuffled)
