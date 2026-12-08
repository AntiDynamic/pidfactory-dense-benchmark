from __future__ import annotations

import random

from pidfactory.diversity import topology_classes
from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.graph import reachable
from pidfactory.domain.port_graph import find_port_process_path, port_process_reachable
from pidfactory.domain.regions import heat_exchange_region, parallel_pump_region
from pidfactory.domain.schema import (
    Component,
    ComponentType,
    Connection,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    InternalTransition,
    PatternId,
    Port,
    PortMedium,
    PortRole,
    QuestionFamily,
)
from pidfactory.layout.geometry import Point, Rect
from pidfactory.oracle import (
    generate_question,
    make_industrial_instrument_question,
    make_port_aware_path,
)
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.validate import validate_graph, validate_oracle


def _port(component_id: str, name: str, role: PortRole, side: str, offset: float = 0.0) -> Port:
    return Port(
        id=f"{component_id}.{name}",
        component_id=component_id,
        role=role,
        medium=PortMedium.PROCESS,
        side=side,  # type: ignore[arg-type]
        offset=offset,
        circuit_id="shell"
        if name.startswith("shell")
        else "tube"
        if name.startswith("tube")
        else None,
    )


def _boundary(tag: str, *, inlet: bool) -> Component:
    component_id = tag.replace("-", "")
    role = PortRole.PROCESS_OUT if inlet else PortRole.PROCESS_IN
    port_name = "out" if inlet else "in"
    return Component(
        id=component_id,
        type=ComponentType.INLET if inlet else ComponentType.OUTLET,
        tag=tag,
        ports=(
            Port(
                id=f"{component_id}.{port_name}",
                component_id=component_id,
                role=role,
                medium=PortMedium.PROCESS,
                side="right" if inlet else "left",
            ),
        ),
    )


def _connection(identifier: str, source: str, target: str) -> Connection:
    return Connection(
        id=identifier,
        kind=EdgeKind.PROCESS_PIPE,
        source=Endpoint(kind="port", id=source),
        target=Endpoint(kind="port", id=target),
    )


def _two_circuit_exchanger_graph() -> DiagramGraph:
    exchanger_id = "E100"
    exchanger = Component(
        id=exchanger_id,
        type=ComponentType.EXCHANGER,
        tag="E-100",
        width=150,
        height=90,
        ports=(
            _port(exchanger_id, "shell_in", PortRole.PROCESS_IN, "left", -0.25),
            _port(exchanger_id, "shell_out", PortRole.PROCESS_OUT, "right", -0.25),
            _port(exchanger_id, "tube_in", PortRole.PROCESS_IN, "left", 0.25),
            _port(exchanger_id, "tube_out", PortRole.PROCESS_OUT, "right", 0.25),
        ),
        internal_transitions=(
            InternalTransition(
                id="IT-E100-SHELL",
                source_port_id="E100.shell_in",
                target_port_id="E100.shell_out",
                medium=PortMedium.PROCESS,
                circuit_id="shell",
            ),
            InternalTransition(
                id="IT-E100-TUBE",
                source_port_id="E100.tube_in",
                target_port_id="E100.tube_out",
                medium=PortMedium.PROCESS,
                circuit_id="tube",
            ),
        ),
    )
    components = (
        _boundary("IN-1", inlet=True),
        _boundary("OUT-1", inlet=False),
        _boundary("IN-2", inlet=True),
        _boundary("OUT-2", inlet=False),
        exchanger,
    )
    connections = (
        _connection("L1", "IN1.out", "E100.shell_in"),
        _connection("L2", "E100.shell_out", "OUT1.in"),
        _connection("L3", "IN2.out", "E100.tube_in"),
        _connection("L4", "E100.tube_out", "OUT2.in"),
    )
    graph = DiagramGraph(
        id="two-circuit-exchanger",
        pattern_id=PatternId.INDUSTRIAL_DENSE,
        schema_version="2.0",
        components=components,
        junctions=(),
        connections=connections,
        assumptions=("Two independent schematic exchanger circuits.",),
        profile="synthetic_schematic_v2",
        legend_version="pidfactory-legend-1.0",
    )
    return graph.with_computed_occupancy()


def test_port_graph_does_not_cross_independent_exchanger_circuits() -> None:
    graph = _two_circuit_exchanger_graph()
    assert validate_graph(graph).ok

    # The legacy owner-node projection demonstrates the multi-port failure:
    # it collapses both circuits onto component E100.
    assert reachable(graph, "IN1", "OUT2")

    assert port_process_reachable(graph, "IN1.out", "OUT1.in")
    assert not port_process_reachable(graph, "IN1.out", "OUT2.in")
    path = find_port_process_path(graph, "IN1.out", "OUT1.in")
    assert path is not None
    assert path.connection_ids == ("L1", "L2")
    assert path.transition_ids == ("IT-E100-SHELL",)


def test_open_bypass_module_keeps_exchanger_circuits_separate() -> None:
    region = heat_exchange_region(731, bypass_mode="open")
    assert {component.id for component in region.components} == {"E731"}
    assert any(connection.id == "L-731-BP-OPEN" for connection in region.connections)
    transitions = region.components[0].internal_transitions
    assert {
        (transition.source_port_id, transition.target_port_id) for transition in transitions
    } == {
        ("E731.p_in", "E731.p_out"),
        ("E731.u_in", "E731.u_out"),
    }


def test_industrial_dense_v1_remains_frozen_and_v2_varies_modules() -> None:
    v1 = compose_graph_detailed(
        PatternId.INDUSTRIAL_DENSE,
        seed=620,
        attempt_index=0,
        rewrite_steps=0,
        grammar_profile="industrial_dense_v1",
    ).graph
    assert v1.metadata["parallel_pump_train_count"] == 2
    assert v1.metadata["grammar_profile"] == "industrial_dense_v1"
    assert (
        v1.metadata["topology_variation"]
        == "two parallel pump trains plus randomized control targets"
    )

    variants: set[tuple[int, str]] = set()
    for attempt in range(12):
        graph = compose_graph_detailed(
            PatternId.INDUSTRIAL_DENSE_V2,
            seed=620,
            attempt_index=attempt,
            rewrite_steps=0,
            grammar_profile="industrial_dense_v2",
        ).graph
        variant = graph.metadata["topology_variation"]
        assert isinstance(variant, str)
        variants.add(
            (
                int(graph.metadata["parallel_pump_train_count"]),
                variant.split(";", maxsplit=1)[1].strip(),
            )
        )
        assert graph.metadata["parallel_pump_train_count"] == 2
    assert len(variants) > 1
    assert all("randomized control targets" in item[1] for item in variants)

    v3_variants: set[str] = set()
    for attempt in range(24):
        graph = compose_graph_detailed(
            PatternId.INDUSTRIAL_DENSE_V3,
            seed=620,
            attempt_index=attempt,
            rewrite_steps=0,
            grammar_profile="industrial_dense_v3",
        ).graph
        variant = graph.metadata["topology_variation"]
        assert isinstance(variant, str)
        v3_variants.add(variant)
        v2_graph = compose_graph_detailed(
            PatternId.INDUSTRIAL_DENSE_V2,
            seed=620,
            attempt_index=attempt,
            rewrite_steps=0,
            grammar_profile="industrial_dense_v2",
        ).graph
        assert graph.id == v2_graph.id
    assert any("suction-side pump isolation" in item for item in v3_variants)
    assert any("discharge-side pump isolation" in item for item in v3_variants)


def test_pump_region_supports_distinct_suction_and_discharge_isolation_topologies() -> None:
    suction = parallel_pump_region(810, valve_position="suction")
    discharge = parallel_pump_region(810, valve_position="discharge")

    suction_first = next(edge for edge in suction.connections if edge.id == "L-810-P1-A")
    discharge_first = next(edge for edge in discharge.connections if edge.id == "L-810-P1-A")
    assert suction_first.target.id == "XV821.in"
    assert discharge_first.target.id == "P811.in"

    suction_chain = next(edge for edge in suction.connections if edge.id == "L-810-P1-B")
    discharge_chain = next(edge for edge in discharge.connections if edge.id == "L-810-P1-B")
    assert (suction_chain.source.id, suction_chain.target.id) == ("XV821.out", "P811.in")
    assert (discharge_chain.source.id, discharge_chain.target.id) == ("P811.out", "XV821.in")


def test_port_aware_topology_classes_preserve_internal_circuit_transitions() -> None:
    graph = _two_circuit_exchanger_graph()
    exchanger = graph.component_map()["E100"]
    single_circuit = graph.model_copy(
        update={
            "components": tuple(
                component.model_copy(
                    update={"internal_transitions": component.internal_transitions[:1]}
                )
                if component.id == exchanger.id
                else component
                for component in graph.components
            )
        }
    )
    assert topology_classes([graph, single_circuit]) == [[0], [1]]


def test_port_aware_oracle_and_question_use_circuit_level_truth() -> None:
    graph = _two_circuit_exchanger_graph()
    arguments = {"source_port_id": "IN1.out", "target_port_id": "OUT2.in"}
    assert evaluate_oracle(graph, "port_aware_process_reachable", arguments).answer is False

    question = make_port_aware_path(graph, random.Random(3), target_answer=False)
    assert question is not None
    assert question.answer is False
    assert validate_oracle(graph, question).ok


def test_industrial_tag_randomization_preserves_internal_port_transitions() -> None:
    observed_pump_counts: set[int] = set()
    for seed in range(8):
        graph = compose_graph_detailed(
            PatternId.INDUSTRIAL_DENSE,
            seed=seed,
            attempt_index=0,
            rewrite_steps=0,
            grammar_profile="industrial_dense_v1",
        ).graph
        port_ids = set(graph.port_map())
        assert graph.schema_version == "2.0"
        assert all(
            transition.source_port_id in port_ids and transition.target_port_id in port_ids
            for component in graph.components
            for transition in component.internal_transitions
        )
        assert validate_graph(graph).ok

        inlet = next(item for item in graph.components if item.type is ComponentType.INLET)
        outlets = [item for item in graph.components if item.type is ComponentType.OUTLET]
        source = next(port for port in inlet.ports if port.role is PortRole.PROCESS_OUT)
        assert len(outlets) == 2
        assert all(
            port_process_reachable(
                graph,
                source.id,
                next(port for port in outlet.ports if port.role is PortRole.PROCESS_IN).id,
            )
            for outlet in outlets
        )
        observed_pump_counts.add(int(graph.metadata["parallel_pump_train_count"]))

    assert observed_pump_counts == {2}


def test_industrial_instrument_question_derives_vessel_and_requires_both_evidence_types() -> None:
    graph = compose_graph_detailed(
        PatternId.INDUSTRIAL_DENSE,
        seed=17,
        attempt_index=0,
        rewrite_steps=0,
        grammar_profile="industrial_dense_v1",
    ).graph
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=17,
        sample_index=0,
        grammar_profile="industrial_dense_v1",
    )

    assert question is not None
    assert question.program == "port_aware_route_instrument_control_valve"
    assert "vessel_id" not in question.arguments
    assert question.arguments["vessel_after_id"] in question.arguments["required_ids"]
    assert question.difficulty["route_control_valve_candidates"] >= 2
    assert question.difficulty["logical_constraints"] == 2
    assert question.difficulty["instrument_steps"] == 3
    assert question.difficulty["eligible_route_count"] >= 1
    assert validate_oracle(graph, question).ok


def test_dense_instrument_questions_are_difficult_and_vary_the_wording() -> None:
    graph = compose_graph_detailed(
        PatternId.INDUSTRIAL_DENSE_V3,
        seed=620,
        attempt_index=0,
        rewrite_steps=0,
        grammar_profile="industrial_dense_v3",
    ).graph
    questions = [
        make_industrial_instrument_question(graph, random.Random(seed))
        for seed in range(12)
    ]
    accepted = [question for question in questions if question is not None]

    assert len(accepted) == len(questions)
    assert len({question.prompt for question in accepted}) >= 2
    assert all(question.difficulty["logical_constraints"] == 2 for question in accepted)
    assert all(question.difficulty["instrument_steps"] == 3 for question in accepted)
    assert all(question.difficulty["route_control_valve_candidates"] >= 2 for question in accepted)
    assert all(validate_oracle(graph, question).ok for question in accepted)


def test_industrial_signal_reassignment_changes_answer_without_changing_process_routes() -> None:
    graph = compose_graph_detailed(
        PatternId.INDUSTRIAL_DENSE,
        seed=23,
        attempt_index=0,
        rewrite_steps=0,
        grammar_profile="industrial_dense_v1",
    ).graph
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=23,
        sample_index=0,
        grammar_profile="industrial_dense_v1",
    )
    assert question is not None

    selected_valve = next(
        item
        for item in graph.components
        if item.type is ComponentType.CONTROL_VALVE and item.tag == question.answer
    )
    controller_signal = next(
        edge
        for edge in graph.connections
        if edge.kind is EdgeKind.CONTROL_SIGNAL
        and graph.endpoint_owner_id(edge.target) == selected_valve.id
    )
    alternative_valve = next(
        item
        for item in graph.components
        if item.type is ComponentType.CONTROL_VALVE and item.id != selected_valve.id
    )
    alternative_signal = next(
        port for port in alternative_valve.ports if port.role is PortRole.SIGNAL_IN
    )
    reassigned = graph.model_copy(
        update={
            "connections": tuple(
                edge.model_copy(
                    update={"target": edge.target.model_copy(update={"id": alternative_signal.id})}
                )
                if edge.id == controller_signal.id
                else edge
                for edge in graph.connections
            )
        }
    )

    changed_result = evaluate_oracle(reassigned, question.program, question.arguments)
    assert changed_result.answer == alternative_valve.tag
    assert changed_result.answer != question.answer
    assert (
        question.prompt
        == generate_question(
            graph,
            (QuestionFamily.INSTRUMENT,),
            seed=23,
            sample_index=0,
            grammar_profile="industrial_dense_v1",
        ).prompt
    )
    assert [
        edge.model_dump() for edge in graph.connections if edge.kind is EdgeKind.PROCESS_PIPE
    ] == [
        edge.model_dump() for edge in reassigned.connections if edge.kind is EdgeKind.PROCESS_PIPE
    ]


def test_duplicate_same_side_ports_are_rejected() -> None:
    graph = _two_circuit_exchanger_graph()
    exchanger = graph.component_map()["E100"]
    ports = list(exchanger.ports)
    ports[1] = ports[1].model_copy(update={"side": "left", "offset": -0.25})
    broken = graph.model_copy(
        update={
            "components": tuple(
                item.model_copy(update={"ports": tuple(ports)}) if item.id == "E100" else item
                for item in graph.components
            )
        }
    )
    report = validate_graph(broken.with_computed_occupancy())
    assert "overlapping_port_offsets" in report.failed_codes()


def test_port_offsets_and_quarter_turns_change_visible_anchor() -> None:
    box = Rect(10, 20, 90, 150)
    port = box.port_point("left", offset=-0.25)
    assert port == Point(10, 57.5)

    rotated = box.port_point("left", offset=-0.25, orientation=90)
    assert rotated == Point(77.5, 20)
