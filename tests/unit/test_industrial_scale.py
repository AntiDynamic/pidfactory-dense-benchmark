from __future__ import annotations

from pidfactory.diversity import topology_classes
from pidfactory.domain.industrial_scale import build_industrial_scale_v1
from pidfactory.domain.schema import ComponentType, EdgeKind
from pidfactory.oracle import make_multi_constraint_route_question
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph


def test_industrial_scale_builds_valid_requested_scales() -> None:
    cases = ((3, 6, 26), (5, 8, 52), (8, 10, 98), (12, 11, 158))
    for trains, equipment_per_train, expected_components in cases:
        graph = build_industrial_scale_v1(
            41,
            trains=trains,
            equipment_per_train=equipment_per_train,
        )
        assert len(graph.components) == expected_components
        assert len(graph.junctions) == 2 * trains
        assert sum(edge.kind is EdgeKind.PROCESS_PIPE for edge in graph.connections) > 0
        assert sum(edge.kind is EdgeKind.MEASUREMENT_LINK for edge in graph.connections) == trains
        assert sum(edge.kind is EdgeKind.CONTROL_SIGNAL for edge in graph.connections) == 2 * trains
        assert validate_graph(graph).ok


def test_industrial_scale_architectures_have_different_typed_topologies() -> None:
    architectures = (
        "parallel_headers",
        "independent_trains",
        "dual_feed_groups",
        "dual_product_groups",
    )
    graphs = [
        build_industrial_scale_v1(
            52,
            trains=5,
            equipment_per_train=8,
            architecture=architecture,
        )
        for architecture in architectures
    ]
    assert len(topology_classes(graphs)) == len(architectures)
    assert [
        sum(component.type is ComponentType.INLET for component in graph.components)
        for graph in graphs
    ] == [1, 5, 2, 1]
    assert [
        sum(component.type is ComponentType.OUTLET for component in graph.components)
        for graph in graphs
    ] == [1, 5, 1, 2]
    assert [len(graph.junctions) for graph in graphs] == [10, 0, 10, 10]


def test_industrial_scale_tags_use_an_independent_seeded_stream() -> None:
    first = build_industrial_scale_v1(
        625,
        trains=3,
        equipment_per_train=6,
        architecture="parallel_headers",
    )
    replay = build_industrial_scale_v1(
        625,
        trains=3,
        equipment_per_train=6,
        architecture="parallel_headers",
    )
    other_seed = build_industrial_scale_v1(
        626,
        trains=3,
        equipment_per_train=6,
        architecture="parallel_headers",
    )
    assert first == replay
    assert [item.tag for item in first.components] != [item.tag for item in other_seed.components]


def test_instrument_targets_vary_and_keep_signal_routes_forward() -> None:
    target_x_positions: set[float] = set()
    for seed in range(12):
        graph = build_industrial_scale_v1(
            seed,
            trains=3,
            equipment_per_train=8,
            architecture="distributed",
        )
        hints = graph.metadata["layout_hints"]
        port_map = graph.port_map()
        for connection in graph.connections:
            if not (connection.id.startswith("S") and connection.id.endswith("B")):
                continue
            controller = port_map[connection.source.id].component_id
            target = port_map[connection.target.id].component_id
            controller_x = hints[controller][0]
            target_x = hints[target][0]
            assert controller_x < target_x
            target_x_positions.add(target_x)
    assert len(target_x_positions) > 1


def test_dense_industrial_scale_saved_artifacts_validate() -> None:
    graph = build_industrial_scale_v1(
        910,
        trains=8,
        equipment_per_train=10,
        architecture="dual_feed_groups",
    )
    vessels = [item for item in graph.components if item.type is ComponentType.VESSEL]
    valves = [item for item in graph.components if item.type is ComponentType.CONTROL_VALVE]
    inlet = next(item for item in graph.components if item.type is ComponentType.INLET)
    outlet = next(item for item in graph.components if item.type is ComponentType.OUTLET)
    question = make_multi_constraint_route_question(
        graph,
        source_id=inlet.id,
        target_id=outlet.id,
        required_ids=(vessels[0].id,),
        excluded_ids=(valves[0].id,),
    )
    assert question.answer is False

    svg_width = 3500
    svg_height = 2660
    png_width = 1800
    png_height = round(png_width * svg_height / svg_width)
    artifacts = render_graph(
        graph,
        svg_width=svg_width,
        svg_height=svg_height,
        font_size=14,
        png_width=png_width,
        png_height=png_height,
        profile="industrial_cad",
    )
    reports = validate_artifacts(
        artifacts,
        question,
        png_width=png_width,
        png_height=png_height,
        font_size=14,
    )
    assert all(report.ok for report in reports.values())
