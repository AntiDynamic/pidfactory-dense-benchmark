"""Composable, explicitly port-aware synthetic process regions.

The modules here are deliberately schematic. They provide reusable topology,
port, circuit, and placement contracts for benchmark images; they are not
engineering designs and make no claim of standards compliance.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from pidfactory.domain.schema import (
    Component,
    ComponentType,
    Connection,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    InternalTransition,
    Junction,
    PatternId,
    Port,
    PortMedium,
    PortRole,
)
from pidfactory.domain.symbol_legend import DRAWING_PROFILE, SYMBOL_LEGEND_VERSION


@dataclass(frozen=True)
class RegionModule:
    """A functional region with named external port interfaces."""

    name: str
    components: tuple[Component, ...]
    junctions: tuple[Junction, ...]
    connections: tuple[Connection, ...]
    interfaces: dict[str, Endpoint]
    layout_hints: dict[str, tuple[float, float]]


def _port(
    component_id: str,
    name: str,
    role: PortRole,
    medium: PortMedium,
    side: str,
    *,
    offset: float = 0.0,
    circuit_id: str | None = None,
) -> Port:
    return Port(
        id=f"{component_id}.{name}",
        component_id=component_id,
        role=role,
        medium=medium,
        side=side,  # type: ignore[arg-type]
        offset=offset,
        circuit_id=circuit_id,
    )


def _component(
    component_id: str,
    tag: str,
    kind: ComponentType,
    ports: tuple[Port, ...],
    *,
    role: str,
    width: float | None = None,
    height: float | None = None,
    transitions: tuple[InternalTransition, ...] = (),
) -> Component:
    return Component(
        id=component_id,
        tag=tag,
        type=kind,
        ports=ports,
        role=role,
        width=width,
        height=height,
        internal_transitions=transitions,
    )


def _endpoint(port_id: str) -> Endpoint:
    return Endpoint(kind="port", id=port_id)


def _edge(
    edge_id: str,
    kind: EdgeKind,
    source: str,
    target: str,
    *,
    service: str,
    design_direction: bool = True,
) -> Connection:
    return Connection(
        id=edge_id,
        kind=kind,
        source=_endpoint(source),
        target=_endpoint(target),
        service=service,
        design_direction=design_direction,
    )


def separation_column_region(base: int) -> RegionModule:
    """Feed vessel and a column with separately declared overhead/bottoms paths."""
    process = PortMedium.PROCESS
    vessel_id = f"V{base}"
    column_id = f"C{base}"
    vessel = _component(
        vessel_id,
        f"V-{base}",
        ComponentType.VESSEL,
        (
            _port(vessel_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(vessel_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),
            _port(vessel_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "top"),
        ),
        role="feed vessel",
        width=132,
        height=92,
        transitions=(
            InternalTransition(
                id=f"T-{base}-VESSEL",
                source_port_id=f"{vessel_id}.in",
                target_port_id=f"{vessel_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    column = _component(
        column_id,
        f"C-{base + 1}",
        ComponentType.COLUMN,
        (
            _port(column_id, "feed", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(
                column_id,
                "overhead",
                PortRole.PROCESS_OUT,
                process,
                "right",
                offset=-0.25,
                circuit_id="process",
            ),
            _port(
                column_id,
                "bottoms",
                PortRole.PROCESS_OUT,
                process,
                "right",
                offset=0.25,
                circuit_id="process",
            ),
        ),
        role="multi-nozzle separation column",
        width=136,
        height=264,
        transitions=(
            InternalTransition(
                id=f"T-{base}-COLUMN-OH",
                source_port_id=f"{column_id}.feed",
                target_port_id=f"{column_id}.overhead",
                medium=process,
                circuit_id="process",
            ),
            InternalTransition(
                id=f"T-{base}-COLUMN-BTM",
                source_port_id=f"{column_id}.feed",
                target_port_id=f"{column_id}.bottoms",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    inlet_id = f"IN{base}"
    inlet = _component(
        inlet_id,
        f"IN-{base}",
        ComponentType.INLET,
        (_port(inlet_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),),
        role="feed drawing boundary",
    )
    connections = (
        _edge(
            f"L-{base}-01",
            EdgeKind.PROCESS_PIPE,
            f"{inlet_id}.out",
            f"{vessel_id}.in",
            service="feed",
        ),
        _edge(
            f"L-{base}-02",
            EdgeKind.PROCESS_PIPE,
            f"{vessel_id}.out",
            f"{column_id}.feed",
            service="feed",
        ),
    )
    return RegionModule(
        name="separation",
        components=(inlet, vessel, column),
        junctions=(),
        connections=connections,
        interfaces={
            "feed_boundary": _endpoint(f"{inlet_id}.out"),
            "overhead": _endpoint(f"{column_id}.overhead"),
            "bottoms": _endpoint(f"{column_id}.bottoms"),
            "measured_vessel": _endpoint(f"{vessel_id}.meas"),
        },
        layout_hints={inlet_id: (110, 585), vessel_id: (315, 585), column_id: (590, 585)},
    )


def heat_exchange_region(base: int, *, bypass_mode: str = "valved") -> RegionModule:
    """Two independent exchanger circuits with a valved or open bypass."""
    if bypass_mode not in {"valved", "open"}:
        raise ValueError("bypass_mode must be 'valved' or 'open'")
    process = PortMedium.PROCESS
    utility = PortMedium.UTILITY
    hx_id = f"E{base}"
    bypass_id = f"XV{base + 1}"
    split_id, merge_id = f"J{base}-HX-IN", f"J{base}-HX-OUT"
    exchanger = _component(
        hx_id,
        f"E-{base}",
        ComponentType.EXCHANGER,
        (
            _port(hx_id, "p_in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(hx_id, "p_out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),
            _port(
                hx_id,
                "u_in",
                PortRole.UTILITY_IN,
                utility,
                "bottom",
                offset=-0.25,
                circuit_id="utility",
            ),
            _port(
                hx_id,
                "u_out",
                PortRole.UTILITY_OUT,
                utility,
                "bottom",
                offset=0.25,
                circuit_id="utility",
            ),
        ),
        role="two-circuit heat exchanger; process and utility paths remain isolated",
        width=148,
        height=86,
        transitions=(
            InternalTransition(
                id=f"T-{base}-HX-PROCESS",
                source_port_id=f"{hx_id}.p_in",
                target_port_id=f"{hx_id}.p_out",
                medium=process,
                circuit_id="process",
            ),
            InternalTransition(
                id=f"T-{base}-HX-UTILITY",
                source_port_id=f"{hx_id}.u_in",
                target_port_id=f"{hx_id}.u_out",
                medium=utility,
                circuit_id="utility",
            ),
        ),
    )
    bypass = _component(
        bypass_id,
        f"XV-{base + 1}",
        ComponentType.VALVE,
        (
            _port(bypass_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(bypass_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),
        ),
        role="bypass isolation valve",
        transitions=(
            InternalTransition(
                id=f"T-{base}-BYPASS",
                source_port_id=f"{bypass_id}.in",
                target_port_id=f"{bypass_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    split = Junction(id=split_id, tag=f"J-{base}-A", kind="tee")
    merge = Junction(id=merge_id, tag=f"J-{base}-B", kind="merge")
    # Interface edges are included here so a region can be composed by wiring
    # its input/output to other modules without changing its internal routes.
    bypass_connections = (
        (
            Connection(
                id=f"L-{base}-BP-OPEN",
                kind=EdgeKind.PROCESS_PIPE,
                source=Endpoint(kind="junction", id=split_id),
                target=Endpoint(kind="junction", id=merge_id),
                service="open process bypass",
            ),
        )
        if bypass_mode == "open"
        else (
            Connection(
                id=f"L-{base}-BP-A",
                kind=EdgeKind.PROCESS_PIPE,
                source=Endpoint(kind="junction", id=split_id),
                target=_endpoint(f"{bypass_id}.in"),
                service="process bypass",
            ),
            Connection(
                id=f"L-{base}-BP-B",
                kind=EdgeKind.PROCESS_PIPE,
                source=_endpoint(f"{bypass_id}.out"),
                target=Endpoint(kind="junction", id=merge_id),
                service="process bypass",
            ),
        )
    )
    connections = (
        Connection(
            id=f"L-{base}-HX-A",
            kind=EdgeKind.PROCESS_PIPE,
            source=Endpoint(kind="junction", id=split_id),
            target=_endpoint(f"{hx_id}.p_in"),
            service="exchanger process circuit",
        ),
        *bypass_connections,
    )
    module_hints: dict[str, tuple[float, float]] = {
        hx_id: (1080, 465),
        split_id: (895, 535),
        merge_id: (1275, 535),
    }
    if bypass_mode == "valved":
        module_hints[bypass_id] = (1080, 650)
    return RegionModule(
        name="heat_exchange",
        components=(exchanger,) if bypass_mode == "open" else (exchanger, bypass),
        junctions=(split, merge),
        connections=connections,
        interfaces={
            "process_in": Endpoint(kind="junction", id=split_id),
            "process_out": Endpoint(kind="junction", id=merge_id),
            "utility_in": _endpoint(f"{hx_id}.u_in"),
            "utility_out": _endpoint(f"{hx_id}.u_out"),
        },
        layout_hints=module_hints,
    )


def parallel_pump_region(
    base: int, *, pump_count: int = 2, valve_position: str = "discharge"
) -> RegionModule:
    """Shared suction/discharge headers with configurable train isolation."""
    if pump_count not in {2, 3}:
        raise ValueError("parallel pump module currently supports two or three trains")
    if valve_position not in {"suction", "discharge"}:
        raise ValueError("valve_position must be 'suction' or 'discharge'")
    process = PortMedium.PROCESS
    suction_id, discharge_id = f"J{base}-PS", f"J{base}-PD"
    pumps: list[Component] = []
    valves: list[Component] = []
    connections: list[Connection] = []
    hints: dict[str, tuple[float, float]] = {suction_id: (1450, 535), discharge_id: (1900, 535)}
    rows = (435, 635) if pump_count == 2 else (390, 465, 655)
    for index, y in enumerate(rows, start=1):
        pump_id, valve_id = f"P{base + index}", f"XV{base + index + 10}"
        pump = _component(
            pump_id,
            f"P-{base + index}",
            ComponentType.PUMP,
            (
                _port(pump_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
                _port(pump_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),
            ),
            role="parallel transfer pump",
            width=84,
            height=62,
            transitions=(
                InternalTransition(
                    id=f"T-{base}-P{index}",
                    source_port_id=f"{pump_id}.in",
                    target_port_id=f"{pump_id}.out",
                    medium=process,
                    circuit_id="process",
                ),
            ),
        )
        valve = _component(
            valve_id,
            f"XV-{base + index + 10}",
            ComponentType.VALVE,
            (
                _port(valve_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
                _port(
                    valve_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"
                ),
            ),
            role=f"pump {valve_position} isolation valve",
            transitions=(
                InternalTransition(
                    id=f"T-{base}-XV{index}",
                    source_port_id=f"{valve_id}.in",
                    target_port_id=f"{valve_id}.out",
                    medium=process,
                    circuit_id="process",
                ),
            ),
        )
        pumps.append(pump)
        valves.append(valve)
        first_id, second_id = (
            (pump_id, valve_id) if valve_position == "discharge" else (valve_id, pump_id)
        )
        connections.extend(
            (
                Connection(
                    id=f"L-{base}-P{index}-A",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="junction", id=suction_id),
                    target=_endpoint(f"{first_id}.in"),
                    service="parallel pump suction",
                ),
                _edge(
                    f"L-{base}-P{index}-B",
                    EdgeKind.PROCESS_PIPE,
                    f"{first_id}.out",
                    f"{second_id}.in",
                    service="parallel pump discharge",
                ),
                Connection(
                    id=f"L-{base}-P{index}-C",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=_endpoint(f"{second_id}.out"),
                    target=Endpoint(kind="junction", id=discharge_id),
                    service="parallel pump discharge",
                ),
            )
        )
        if valve_position == "discharge":
            hints[pump_id] = (1655, y)
            hints[valve_id] = (1785, y)
        else:
            hints[valve_id] = (1580, y)
            hints[pump_id] = (1725, y)
    return RegionModule(
        name="parallel_pumps",
        components=tuple([*pumps, *valves]),
        junctions=(
            Junction(id=suction_id, tag=f"J-{base}-C", kind="tee"),
            Junction(id=discharge_id, tag=f"J-{base}-D", kind="merge"),
        ),
        connections=tuple(connections),
        interfaces={
            "suction": Endpoint(kind="junction", id=suction_id),
            "discharge": Endpoint(kind="junction", id=discharge_id),
        },
        layout_hints=hints,
    )


def instrumentation_chain_region(
    base: int,
    index: int,
    vessel: Component,
    control_valve: Component,
    *,
    point_x: float,
    point_y: float,
) -> RegionModule:
    transmitter_id = f"PT{base + index}"
    controller_id = f"PIC{base + index}"
    transmitter = _component(
        transmitter_id,
        f"PT-{base + index}",
        ComponentType.PRESSURE_TRANSMITTER,
        (
            _port(transmitter_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "bottom"),
            _port(transmitter_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "right"),
        ),
        role="pressure transmitter",
        width=62,
        height=48,
    )
    controller = _component(
        controller_id,
        f"PIC-{base + index}",
        ComponentType.CONTROLLER,
        (
            _port(controller_id, "in", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "left"),
            _port(controller_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "right"),
        ),
        role="indicating controller",
        width=72,
        height=48,
    )
    links = (
        _edge(
            f"M-{base}-{index}",
            EdgeKind.MEASUREMENT_LINK,
            f"{vessel.id}.meas",
            f"{transmitter_id}.meas",
            service="measurement",
            design_direction=False,
        ),
        _edge(
            f"S-{base}-{index}-A",
            EdgeKind.CONTROL_SIGNAL,
            f"{transmitter_id}.out",
            f"{controller_id}.in",
            service="measurement signal",
        ),
        _edge(
            f"S-{base}-{index}-B",
            EdgeKind.CONTROL_SIGNAL,
            f"{controller_id}.out",
            f"{control_valve.id}.signal",
            service="control signal",
        ),
    )
    return RegionModule(
        name="measurement_control",
        components=(transmitter, controller),
        junctions=(),
        connections=links,
        interfaces={
            "measurement_source": _endpoint(f"{vessel.id}.meas"),
            "measurement_input": _endpoint(f"{transmitter_id}.meas"),
            "signal_output": _endpoint(f"{controller_id}.out"),
            "control_target": _endpoint(f"{control_valve.id}.signal"),
        },
        layout_hints={
            transmitter_id: (point_x, point_y),
            controller_id: (point_x + 165, point_y),
        },
    )


def _build_industrial_dense(
    base: int,
    rng: random.Random,
    *,
    pump_count: int,
    pump_valve_position: str,
    bypass_mode: str,
    profile: str,
    pattern_id: PatternId,
) -> DiagramGraph:
    """Compose separation, exchanger, parallel-pump and control regions.

    The topology varies in which of two measurement chains controls the shared
    final valve. Equipment identity randomization is applied later by the common
    grammar stage. The process/utility circuit split is structural and does
    not depend on drawing position.
    """
    separation = separation_column_region(base)
    heat = heat_exchange_region(base + 20, bypass_mode=bypass_mode)
    pumps = parallel_pump_region(
        base + 40, pump_count=pump_count, valve_position=pump_valve_position
    )
    components = [*separation.components, *heat.components, *pumps.components]
    junctions = [*separation.junctions, *heat.junctions, *pumps.junctions]
    connections = [*separation.connections, *heat.connections, *pumps.connections]
    hints = {**separation.layout_hints, **heat.layout_hints, **pumps.layout_hints}

    process = PortMedium.PROCESS
    valve_id, final_id, outlet_id = f"CV{base + 60}", f"CV{base + 61}", f"OUT{base + 62}"
    bottom_vessel_id, bottom_pump_id, bottom_outlet_id = (
        f"V{base + 63}",
        f"P{base + 64}",
        f"OUT{base + 65}",
    )
    bottom_valve_id = f"CV{base + 66}"

    control_valve = _component(
        valve_id,
        f"CV-{base + 60}",
        ComponentType.CONTROL_VALVE,
        (
            _port(valve_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(valve_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),
            _port(valve_id, "signal", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "top"),
        ),
        role="process control valve",
        width=84,
        height=54,
        transitions=(
            InternalTransition(
                id=f"T-{base}-CVMAIN",
                source_port_id=f"{valve_id}.in",
                target_port_id=f"{valve_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    final_valve = _component(
        final_id,
        f"CV-{base + 61}",
        ComponentType.CONTROL_VALVE,
        (
            _port(final_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(final_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"),
            _port(final_id, "signal", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "top"),
        ),
        role="shared downstream control valve",
        width=84,
        height=54,
        transitions=(
            InternalTransition(
                id=f"T-{base}-CVFINAL",
                source_port_id=f"{final_id}.in",
                target_port_id=f"{final_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    outlet = _component(
        outlet_id,
        f"OUT-{base + 62}",
        ComponentType.OUTLET,
        (_port(outlet_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),),
        role="product drawing boundary",
    )
    bottom_vessel = _component(
        bottom_vessel_id,
        f"V-{base + 63}",
        ComponentType.VESSEL,
        (
            _port(
                bottom_vessel_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"
            ),
            _port(
                bottom_vessel_id,
                "out",
                PortRole.PROCESS_OUT,
                process,
                "right",
                circuit_id="process",
            ),
            _port(bottom_vessel_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "top"),
        ),
        role="bottoms receiver vessel",
        width=126,
        height=88,
        transitions=(
            InternalTransition(
                id=f"T-{base}-VBTM",
                source_port_id=f"{bottom_vessel_id}.in",
                target_port_id=f"{bottom_vessel_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    bottom_pump = _component(
        bottom_pump_id,
        f"P-{base + 64}",
        ComponentType.PUMP,
        (
            _port(bottom_pump_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(
                bottom_pump_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"
            ),
        ),
        role="bottoms transfer pump",
        transitions=(
            InternalTransition(
                id=f"T-{base}-PBTM",
                source_port_id=f"{bottom_pump_id}.in",
                target_port_id=f"{bottom_pump_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    bottom_outlet = _component(
        bottom_outlet_id,
        f"OUT-{base + 65}",
        ComponentType.OUTLET,
        (
            _port(
                bottom_outlet_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"
            ),
        ),
        role="bottoms drawing boundary",
    )
    bottom_valve = _component(
        bottom_valve_id,
        f"CV-{base + 66}",
        ComponentType.CONTROL_VALVE,
        (
            _port(
                bottom_valve_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"
            ),
            _port(
                bottom_valve_id, "out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"
            ),
            _port(bottom_valve_id, "signal", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "top"),
        ),
        role="bottoms control valve",
        width=84,
        height=54,
        transitions=(
            InternalTransition(
                id=f"T-{base}-CVBTM",
                source_port_id=f"{bottom_valve_id}.in",
                target_port_id=f"{bottom_valve_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    components.extend(
        (
            control_valve,
            final_valve,
            outlet,
            bottom_vessel,
            bottom_pump,
            bottom_outlet,
            bottom_valve,
        )
    )
    hints.update(
        {
            valve_id: (1405, 465),
            final_id: (2135, 535),
            outlet_id: (2350, 535),
            bottom_vessel_id: (1000, 820),
            bottom_valve_id: (1450, 820),
            bottom_pump_id: (1630, 820),
            bottom_outlet_id: (1900, 820),
        }
    )

    # Region interfaces are joined through declared headers. A process stream
    # may bypass the exchanger, but utility never enters the process graph.
    connections.append(
        Connection(
            id=f"L-{base}-COL-OH",
            kind=EdgeKind.PROCESS_PIPE,
            source=separation.interfaces["overhead"],
            target=heat.interfaces["process_in"],
            service="column overhead to exchanger region",
        )
    )
    connections.extend(
        (
            _edge(
                f"L-{base}-HX-TO-CV",
                EdgeKind.PROCESS_PIPE,
                f"E{base + 20}.p_out",
                f"{control_valve.id}.in",
                service="exchanger train",
            ),
            Connection(
                id=f"L-{base}-CV-TO-HX-MERGE",
                kind=EdgeKind.PROCESS_PIPE,
                source=_endpoint(f"{control_valve.id}.out"),
                target=heat.interfaces["process_out"],
                service="exchanger train",
            ),
        )
    )
    connections.extend(
        (
            Connection(
                id=f"L-{base}-MERGE-TO-PUMPS",
                kind=EdgeKind.PROCESS_PIPE,
                source=heat.interfaces["process_out"],
                target=pumps.interfaces["suction"],
                service="overhead product to parallel pump header",
            ),
            Connection(
                id=f"L-{base}-PUMPS-TO-CV",
                kind=EdgeKind.PROCESS_PIPE,
                source=pumps.interfaces["discharge"],
                target=_endpoint(f"{final_valve.id}.in"),
                service="shared product header",
            ),
            _edge(
                f"L-{base}-CV-OUT",
                EdgeKind.PROCESS_PIPE,
                final_valve.id + ".out",
                outlet_id + ".in",
                service="product outlet",
            ),
            Connection(
                id=f"L-{base}-COL-BTM",
                kind=EdgeKind.PROCESS_PIPE,
                source=separation.interfaces["bottoms"],
                target=_endpoint(f"{bottom_vessel.id}.in"),
                service="column bottoms",
            ),
            _edge(
                f"L-{base}-BTM-V-HX",
                EdgeKind.PROCESS_PIPE,
                bottom_vessel.id + ".out",
                f"E{base + 20}.p_in",
                service="bottoms transfer",
            ),
        )
    )
    # The second exchanger has a separate process circuit for the bottoms
    # region; it reuses the same module shape with distinct circuit IDs.
    # Replace the first exchanger's process input with an independently
    # constructed second exchanger to keep the two process trains isolated.
    bottom_hx_id = f"E{base + 67}"
    bottom_hx = _component(
        bottom_hx_id,
        f"E-{base + 66}",
        ComponentType.EXCHANGER,
        (
            _port(bottom_hx_id, "p_in", PortRole.PROCESS_IN, process, "left", circuit_id="process"),
            _port(
                bottom_hx_id, "p_out", PortRole.PROCESS_OUT, process, "right", circuit_id="process"
            ),
            _port(
                bottom_hx_id,
                "u_in",
                PortRole.UTILITY_IN,
                PortMedium.UTILITY,
                "bottom",
                offset=-0.25,
                circuit_id="utility",
            ),
            _port(
                bottom_hx_id,
                "u_out",
                PortRole.UTILITY_OUT,
                PortMedium.UTILITY,
                "bottom",
                offset=0.25,
                circuit_id="utility",
            ),
        ),
        role="two-circuit bottoms exchanger",
        width=148,
        height=86,
        transitions=(
            InternalTransition(
                id=f"T-{base}-HX-BTM-P",
                source_port_id=f"{bottom_hx_id}.p_in",
                target_port_id=f"{bottom_hx_id}.p_out",
                medium=process,
                circuit_id="process",
            ),
            InternalTransition(
                id=f"T-{base}-HX-BTM-U",
                source_port_id=f"{bottom_hx_id}.u_in",
                target_port_id=f"{bottom_hx_id}.u_out",
                medium=PortMedium.UTILITY,
                circuit_id="utility",
            ),
        ),
    )
    components.append(bottom_hx)
    hints[bottom_hx_id] = (1220, 820)
    connections[-1] = _edge(
        f"L-{base}-BTM-V-HX",
        EdgeKind.PROCESS_PIPE,
        bottom_vessel.id + ".out",
        bottom_hx_id + ".p_in",
        service="bottoms transfer",
    )
    connections.extend(
        (
            _edge(
                f"L-{base}-BTM-HX-CV",
                EdgeKind.PROCESS_PIPE,
                bottom_hx_id + ".p_out",
                bottom_valve_id + ".in",
                service="bottoms control section",
            ),
            _edge(
                f"L-{base}-BTM-CV-PUMP",
                EdgeKind.PROCESS_PIPE,
                bottom_valve_id + ".out",
                bottom_pump_id + ".in",
                service="controlled bottoms",
            ),
            _edge(
                f"L-{base}-BTM-PUMP-OUT",
                EdgeKind.PROCESS_PIPE,
                bottom_pump_id + ".out",
                bottom_outlet_id + ".in",
                service="bottoms product",
            ),
        )
    )

    vessels = [component for component in (separation.components[1], bottom_vessel)]
    # A third vessel on the overhead stream creates a competing visible
    # measurement chain and makes process and instrumentation regions interact.
    overhead_vessel_id = f"V{base + 68}"
    overhead_vessel = _component(
        overhead_vessel_id,
        f"V-{base + 67}",
        ComponentType.VESSEL,
        (
            _port(
                overhead_vessel_id, "in", PortRole.PROCESS_IN, process, "left", circuit_id="process"
            ),
            _port(
                overhead_vessel_id,
                "out",
                PortRole.PROCESS_OUT,
                process,
                "right",
                circuit_id="process",
            ),
            _port(overhead_vessel_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "top"),
        ),
        role="overhead receiver vessel",
        width=126,
        height=88,
        transitions=(
            InternalTransition(
                id=f"T-{base}-VOH",
                source_port_id=f"{overhead_vessel_id}.in",
                target_port_id=f"{overhead_vessel_id}.out",
                medium=process,
                circuit_id="process",
            ),
        ),
    )
    components.append(overhead_vessel)
    hints[overhead_vessel_id] = (1380, 355)
    # Insert the overhead receiver in the main branch between exchanger and
    # control valve; this is a relevant process fact, not serial padding.
    for index, connection in enumerate(connections):
        if connection.id == f"L-{base}-HX-TO-CV":
            connections[index] = _edge(
                f"L-{base}-HX-TO-VOH",
                EdgeKind.PROCESS_PIPE,
                f"E{base + 20}.p_out",
                f"{overhead_vessel_id}.in",
                service="overhead receiver inlet",
            )
            connections.append(
                _edge(
                    f"L-{base}-VOH-TO-CV",
                    EdgeKind.PROCESS_PIPE,
                    f"{overhead_vessel_id}.out",
                    f"{control_valve.id}.in",
                    service="overhead receiver outlet",
                )
            )
            break

    # Three independent measurement chains. The selected control association
    # is randomized across the first and final valve targets.
    instrument_hints: dict[str, tuple[float, float]] = {}
    vessels_to_measure = (vessels[0], vessels[1], overhead_vessel)
    target_valves_list = [control_valve, final_valve, bottom_valve]
    rng.shuffle(target_valves_list)
    target_valves = tuple(target_valves_list)
    instrument_layouts = ((850, 245), (1010, 1075), (1850, 245))
    for index, (vessel, target_valve) in enumerate(
        zip(vessels_to_measure, target_valves, strict=True), start=1
    ):
        # Instrument locations follow source-region layout, never the assigned
        # valve. This makes spatial proximity independent of the answer.
        point_x, point_y = instrument_layouts[index - 1]
        module = instrumentation_chain_region(
            base, index, vessel, target_valve, point_x=point_x, point_y=point_y
        )
        components.extend(module.components)
        connections.extend(module.connections)
        instrument_hints.update(module.layout_hints)
    hints.update(instrument_hints)

    # Stable, explicit module boxes make the functional hierarchy available to
    # analysis tools without using it as oracle truth.
    region_bounds = {
        "separation": [40, 365, 760, 840],
        "heat_exchange": [820, 360, 1370, 760],
        "parallel_pumps": [1390, 355, 1970, 740],
        "bottoms_transfer": [800, 710, 1780, 930],
        "instrumentation": [300, 100, 2000, 1100],
    }
    return DiagramGraph(
        id=f"industrial-dense-{base:04d}",
        pattern_id=pattern_id,
        schema_version="2.0",
        components=tuple(components),
        junctions=tuple(junctions),
        connections=tuple(connections),
        assumptions=(
            "Original synthetic P&ID-inspired benchmark schematic; not a plant design.",
            "Solid process lines encode declared port-to-port design connectivity only.",
            "The exchanger process and utility circuits are independent unless a typed utility line connects them.",
            "Process route questions use explicit port transitions and never traverse measurement or control lines.",
            "Symbols and line conventions are simplified educational graphics, not standards certification.",
        ),
        profile=DRAWING_PROFILE,
        legend_version=SYMBOL_LEGEND_VERSION,
        metadata={
            "grammar_profile": profile,
            "layout_engine": "functional_regions_v1",
            "region_names": list(region_bounds),
            "region_bounds": region_bounds,
            "layout_hints": {key: [x, y] for key, (x, y) in sorted(hints.items())},
            "route_waypoints": {},
            "crossing_ids": [],
            "functional_regions": [
                "separation",
                "heat_exchange",
                "parallel_pumps",
                "instrumentation",
            ],
            "parallel_pump_train_count": pump_count,
            "topology_variation": (
                f"{pump_count} parallel pump trains; {bypass_mode} exchanger bypass; "
                f"{pump_valve_position}-side pump isolation; randomized control targets"
            ),
        },
    ).with_computed_occupancy()


def build_industrial_dense_v1(base: int, rng: random.Random) -> DiagramGraph:
    """Build the frozen v1 two-pump, valved-bypass architecture."""
    graph = _build_industrial_dense(
        base,
        rng,
        pump_count=2,
        pump_valve_position="discharge",
        bypass_mode="valved",
        profile="industrial_dense_v1",
        pattern_id=PatternId.INDUSTRIAL_DENSE,
    )
    return graph.model_copy(
        update={
            "metadata": {
                **graph.metadata,
                "topology_variation": "two parallel pump trains plus randomized control targets",
            }
        }
    )


def build_industrial_dense_v2(base: int, rng: random.Random) -> DiagramGraph:
    """Build a validated v2 topology with an independently selected bypass."""
    # Three-train modules are constructible, but their current saved-image
    # layouts fail visual validation. Keep the production profile on the
    # validated two-train frontier until a three-train layout passes.
    pump_count = 2
    bypass_mode = rng.choice(("valved", "open"))
    graph = _build_industrial_dense(
        base,
        rng,
        pump_count=pump_count,
        pump_valve_position="discharge",
        bypass_mode=bypass_mode,
        profile="industrial_dense_v2",
        pattern_id=PatternId.INDUSTRIAL_DENSE_V2,
    )
    return graph.model_copy(
        update={
            "metadata": {
                **graph.metadata,
                "topology_variation": (
                    f"{pump_count} parallel pump trains; {bypass_mode} exchanger bypass; "
                    "randomized control targets"
                ),
            }
        }
    )


def build_industrial_dense_v3(base: int, rng: random.Random) -> DiagramGraph:
    """Versioned structural variation with suction/discharge isolation choice."""
    pump_count = 2
    bypass_mode = rng.choice(("valved", "open"))
    pump_valve_position = rng.choice(("suction", "discharge"))
    return _build_industrial_dense(
        base,
        rng,
        pump_count=pump_count,
        pump_valve_position=pump_valve_position,
        bypass_mode=bypass_mode,
        profile="industrial_dense_v3",
        pattern_id=PatternId.INDUSTRIAL_DENSE_V3,
    )
