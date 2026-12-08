"""Reviewed, explicitly scoped process pattern contracts.

Each builder returns a small connected graph with typed ports, explicit junctions,
and layout hints. Layout hints are metadata only and are excluded from semantic
graph hashing. These are educational schematics, not plant designs.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from itertools import pairwise
from typing import Literal

from pidfactory.domain.regions import (
    build_industrial_dense_v1,
    build_industrial_dense_v2,
    build_industrial_dense_v3,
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
from pidfactory.domain.symbol_legend import DRAWING_PROFILE, SYMBOL_LEGEND_VERSION

PortDef = tuple[str, PortRole, PortMedium, Literal["left", "right", "top", "bottom"]]
Builder = Callable[[int, random.Random], DiagramGraph]

PROCESS_IN = (PortRole.PROCESS_IN, PortMedium.PROCESS)
PROCESS_OUT = (PortRole.PROCESS_OUT, PortMedium.PROCESS)
SIGNAL = (PortMedium.SIGNAL,)


def _id(tag: str) -> str:
    return tag.replace("-", "")


def _port(component_id: str, suffix: str, port_def: PortDef) -> Port:
    _name, role, medium, side = port_def
    return Port(
        id=f"{component_id}.{suffix}",
        component_id=component_id,
        role=role,
        medium=medium,
        side=side,
    )


def _component(
    component_type: ComponentType,
    tag: str,
    port_defs: tuple[PortDef, ...],
    *,
    role: str = "",
    attributes: dict[str, str] | None = None,
) -> Component:
    component_id = _id(tag)
    return Component(
        id=component_id,
        type=component_type,
        tag=tag,
        ports=tuple(_port(component_id, port_def[0], port_def) for port_def in port_defs),
        role=role,
        attributes=attributes or {},
    )


def _port_endpoint(component_id: str, suffix: str) -> Endpoint:
    return Endpoint(kind="port", id=f"{component_id}.{suffix}")


def _junction_endpoint(junction_id: str) -> Endpoint:
    return Endpoint(kind="junction", id=junction_id)


def _pipe(index: int, source: Endpoint, target: Endpoint, service: str = "process") -> Connection:
    return Connection(
        id=f"L{index:03d}",
        kind=EdgeKind.PROCESS_PIPE,
        source=source,
        target=target,
        service=service,
    )


def _link(index: int, source: Endpoint, target: Endpoint) -> Connection:
    return Connection(
        id=f"M{index:03d}",
        kind=EdgeKind.MEASUREMENT_LINK,
        source=source,
        target=target,
        design_direction=False,
        service="measurement",
    )


def _signal(index: int, source: Endpoint, target: Endpoint) -> Connection:
    return Connection(
        id=f"S{index:03d}",
        kind=EdgeKind.CONTROL_SIGNAL,
        source=source,
        target=target,
        service="control",
    )


def _vessel(tag: str, *, measurement: bool = True) -> Component:
    port_defs: tuple[PortDef, ...] = (
        ("in", *PROCESS_IN, "left"),
        ("out", *PROCESS_OUT, "right"),
    )
    if measurement:
        port_defs += (("meas", PortRole.MEASUREMENT, *SIGNAL, "top"),)
    return _component(ComponentType.VESSEL, tag, port_defs, role="buffer vessel")


def _pump(tag: str) -> Component:
    return _component(
        ComponentType.PUMP,
        tag,
        (
            ("suction", *PROCESS_IN, "left"),
            ("discharge", *PROCESS_OUT, "right"),
        ),
        role="transfer pump",
        attributes={"state": "unknown"},
    )


def _valve(tag: str, *, control: bool = False) -> Component:
    port_defs: tuple[PortDef, ...] = (
        ("in", *PROCESS_IN, "left"),
        ("out", *PROCESS_OUT, "right"),
    )
    if control:
        port_defs += (("signal", PortRole.SIGNAL_IN, *SIGNAL, "top"),)
    return _component(
        ComponentType.CONTROL_VALVE if control else ComponentType.VALVE,
        tag,
        port_defs,
        role="control valve" if control else "isolation valve",
        attributes={"current_state": "unknown"},
    )


def _terminal(tag: str, *, outlet: bool) -> Component:
    component_type = ComponentType.OUTLET if outlet else ComponentType.INLET
    port_def: PortDef = (
        ("out", *PROCESS_OUT, "right") if not outlet else ("in", *PROCESS_IN, "left")
    )
    return _component(component_type, tag, (port_def,), role="drawing boundary")


def _exchanger(tag: str) -> Component:
    return _component(
        ComponentType.EXCHANGER,
        tag,
        (
            ("in", *PROCESS_IN, "left"),
            ("out", *PROCESS_OUT, "right"),
        ),
        role="single-circuit schematic exchanger",
        attributes={"circuits": "1-simplified"},
    )


def _transmitter(tag: str) -> Component:
    return _component(
        ComponentType.PRESSURE_TRANSMITTER,
        tag,
        (
            ("meas", PortRole.MEASUREMENT, *SIGNAL, "bottom"),
            ("out", PortRole.SIGNAL_OUT, *SIGNAL, "right"),
        ),
        role="pressure transmitter",
    )


def _controller(tag: str) -> Component:
    return _component(
        ComponentType.CONTROLLER,
        tag,
        (
            ("in", PortRole.SIGNAL_IN, *SIGNAL, "left"),
            ("out", PortRole.SIGNAL_OUT, *SIGNAL, "right"),
        ),
        role="indicating controller",
    )


def _finish(
    *,
    pattern: PatternId,
    base: int,
    components: tuple[Component, ...],
    junctions: tuple[Junction, ...],
    connections: tuple[Connection, ...],
    hints: dict[str, tuple[float, float]],
    assumptions: tuple[str, ...],
    waypoints: dict[str, tuple[tuple[float, float], ...]] | None = None,
    crossing_ids: tuple[str, ...] = (),
) -> DiagramGraph:
    metadata: dict[str, object] = {
        "layout_hints": {key: [x, y] for key, (x, y) in hints.items()},
        "route_waypoints": {
            key: [[x, y] for x, y in points] for key, points in (waypoints or {}).items()
        },
        "crossing_ids": list(crossing_ids),
    }
    return DiagramGraph(
        id=f"{pattern.value}-{base:03d}",
        pattern_id=pattern,
        components=components,
        junctions=junctions,
        connections=connections,
        assumptions=assumptions,
        profile=DRAWING_PROFILE,
        legend_version=SYMBOL_LEGEND_VERSION,
        metadata=metadata,
    ).with_computed_occupancy()


def build_transfer(base: int, _rng: random.Random) -> DiagramGraph:
    """Vessel -> isolation valve -> pump -> outlet."""
    v, xv, p, out = (f"V-{base}", f"XV-{base + 1}", f"P-{base + 2}", f"OUT-{base + 3}")
    components = (
        # A free typed measurement port makes this seed motif a legal host for
        # the measurement-association rewrite (a distinct educational variant).
        _vessel(v, measurement=True),
        _valve(xv),
        _pump(p),
        _terminal(out, outlet=True),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(v), "out"), _port_endpoint(_id(xv), "in")),
        _pipe(2, _port_endpoint(_id(xv), "out"), _port_endpoint(_id(p), "suction")),
        _pipe(3, _port_endpoint(_id(p), "discharge"), _port_endpoint(_id(out), "in")),
    )
    return _finish(
        pattern=PatternId.TRANSFER,
        base=base,
        components=components,
        junctions=(),
        connections=connections,
        hints={
            _id(v): (170, 330),
            _id(xv): (390, 330),
            _id(p): (590, 330),
            _id(out): (820, 330),
        },
        assumptions=(
            "Schematic transfer only; no pump sizing or operating state is implied.",
            "Design arrow direction is a drawing convention, not observed flow.",
        ),
    )


def build_split_merge(base: int, _rng: random.Random) -> DiagramGraph:
    """One inlet splits through two process branches and merges at one outlet."""
    inlet, j1 = f"IN-{base}", f"J-{base + 1}"
    xv, p, j2, out = (
        f"XV-{base + 2}",
        f"P-{base + 3}",
        f"J-{base + 4}",
        f"OUT-{base + 5}",
    )
    components = (
        _terminal(inlet, outlet=False),
        _valve(xv),
        _pump(p),
        _terminal(out, outlet=True),
    )
    junctions = (
        Junction(id=_id(j1), tag=j1, kind="tee"),
        Junction(id=_id(j2), tag=j2, kind="merge"),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(inlet), "out"), _junction_endpoint(_id(j1))),
        _pipe(2, _junction_endpoint(_id(j1)), _port_endpoint(_id(xv), "in"), "upper branch"),
        _pipe(3, _junction_endpoint(_id(j1)), _port_endpoint(_id(p), "suction"), "lower branch"),
        _pipe(4, _port_endpoint(_id(xv), "out"), _junction_endpoint(_id(j2)), "upper branch"),
        _pipe(5, _port_endpoint(_id(p), "discharge"), _junction_endpoint(_id(j2)), "lower branch"),
        _pipe(6, _junction_endpoint(_id(j2)), _port_endpoint(_id(out), "in")),
    )
    return _finish(
        pattern=PatternId.SPLIT_MERGE,
        base=base,
        components=components,
        junctions=junctions,
        connections=connections,
        hints={
            _id(inlet): (120, 330),
            _id(j1): (250, 330),
            _id(xv): (480, 220),
            _id(p): (480, 450),
            _id(j2): (700, 330),
            _id(out): (920, 330),
        },
        assumptions=(
            "Branching is represented by explicit first-class junctions.",
            "Both branches are depicted routes; no flow split fraction is implied.",
        ),
        waypoints={
            connections[1].id: ((250, 220), (440, 220)),
            connections[2].id: ((250, 450), (435, 450)),
            connections[3].id: ((600, 220), (600, 300), (690, 300), (690, 330)),
            connections[4].id: ((640, 450), (640, 360), (700, 360)),
        },
    )


def build_bypass(base: int, _rng: random.Random) -> DiagramGraph:
    """Main valve route with a depicted alternative bypass route."""
    inlet, j1, xv, j2, out = (
        f"IN-{base}",
        f"J-{base + 1}",
        f"XV-{base + 2}",
        f"J-{base + 3}",
        f"OUT-{base + 4}",
    )
    bypass = f"XV-{base + 5}"
    components = (
        _terminal(inlet, outlet=False),
        _valve(xv),
        _valve(bypass),
        _terminal(out, outlet=True),
    )
    junctions = (
        Junction(id=_id(j1), tag=j1, kind="tee"),
        Junction(id=_id(j2), tag=j2, kind="merge"),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(inlet), "out"), _junction_endpoint(_id(j1))),
        _pipe(2, _junction_endpoint(_id(j1)), _port_endpoint(_id(xv), "in"), "main route"),
        _pipe(3, _port_endpoint(_id(xv), "out"), _junction_endpoint(_id(j2)), "main route"),
        _pipe(
            4,
            _junction_endpoint(_id(j1)),
            _port_endpoint(_id(bypass), "in"),
            "bypass route",
        ),
        _pipe(5, _port_endpoint(_id(bypass), "out"), _junction_endpoint(_id(j2)), "bypass route"),
        _pipe(6, _junction_endpoint(_id(j2)), _port_endpoint(_id(out), "in")),
    )
    return _finish(
        pattern=PatternId.BYPASS,
        base=base,
        components=components,
        junctions=junctions,
        connections=connections,
        hints={
            _id(inlet): (120, 350),
            _id(j1): (250, 350),
            _id(xv): (500, 400),
            _id(bypass): (500, 210),
            _id(j2): (730, 350),
            _id(out): (940, 350),
        },
        assumptions=(
            "Bypass questions concern depicted routes only, not valve open/closed state.",
            "Both branches join at an explicit merge junction.",
        ),
        waypoints={
            connections[1].id: ((250, 400), (460, 400)),
            connections[2].id: ((620, 400), (620, 380), (730, 380)),
            connections[3].id: ((250, 210), (460, 210)),
            connections[4].id: ((680, 210), (680, 320), (730, 320)),
        },
    )


def build_measurement_control(base: int, _rng: random.Random) -> DiagramGraph:
    """Vessel measurement and controller signal to a control valve."""
    v, cv, p, out = (
        f"V-{base}",
        f"CV-{base + 1}",
        f"P-{base + 2}",
        f"OUT-{base + 3}",
    )
    pt, pic = f"PT-{base + 4}", f"PIC-{base + 5}"
    components = (
        _vessel(v),
        _valve(cv, control=True),
        _pump(p),
        _terminal(out, outlet=True),
        _transmitter(pt),
        _controller(pic),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(v), "out"), _port_endpoint(_id(cv), "in")),
        _pipe(2, _port_endpoint(_id(cv), "out"), _port_endpoint(_id(p), "suction")),
        _pipe(3, _port_endpoint(_id(p), "discharge"), _port_endpoint(_id(out), "in")),
        _link(1, _port_endpoint(_id(v), "meas"), _port_endpoint(_id(pt), "meas")),
        _signal(1, _port_endpoint(_id(pt), "out"), _port_endpoint(_id(pic), "in")),
        _signal(2, _port_endpoint(_id(pic), "out"), _port_endpoint(_id(cv), "signal")),
    )
    return _finish(
        pattern=PatternId.MEASUREMENT_CONTROL,
        base=base,
        components=components,
        junctions=(),
        connections=connections,
        hints={
            _id(v): (150, 390),
            _id(cv): (420, 390),
            _id(p): (620, 390),
            _id(out): (850, 390),
            _id(pt): (300, 220),
            _id(pic): (600, 170),
        },
        assumptions=(
            "Measurement and control arcs are not process pipes.",
            "Controller logic is symbolic; no tuning or control performance is implied.",
        ),
    )


def build_competing_instrumentation(base: int, rng: random.Random) -> DiagramGraph:
    """Build route alternatives where signal tracing is required to name a valve.

    Each branch has three or four control valves in series. Controller targets
    are sampled independently of valve order; no positional answer class is
    forced. Display tags use a shared random suffix pool.
    """
    branch_count = 2
    valves_per_branch = rng.choice((3, 4))
    suffixes = iter(rng.sample(range(1000, 10_000), 5 + branch_count * (3 + valves_per_branch)))

    def tag(prefix: str) -> str:
        return f"{prefix}-{next(suffixes)}"

    inlet_tag, split_tag, merge_tag, outlet_tag = tag("IN"), tag("J"), tag("J"), tag("OUT")
    pump_tag = tag("P")
    vessel_tags = tuple(tag("V") for _ in range(branch_count))
    valve_tags = tuple(
        tuple(tag("CV") for _ in range(valves_per_branch)) for _ in range(branch_count)
    )
    controlled_positions = [rng.randrange(valves_per_branch) for _ in range(branch_count)]
    transmitter_tags = tuple(tag("PT") for _ in range(branch_count))
    controller_tags = tuple(tag("PIC") for _ in range(branch_count))
    branch_order = list(range(branch_count))
    rng.shuffle(branch_order)

    inlet = _terminal(inlet_tag, outlet=False)
    outlet = _terminal(outlet_tag, outlet=True)
    vessels = tuple(_vessel(value) for value in vessel_tags)
    valves = tuple(tuple(_valve(value, control=True) for value in row) for row in valve_tags)
    pump = _pump(pump_tag)
    transmitters = tuple(_transmitter(value) for value in transmitter_tags)
    controllers = tuple(_controller(value) for value in controller_tags)
    split_id, merge_id = _id(split_tag), _id(merge_tag)
    junctions = (
        Junction(id=split_id, tag=split_tag, kind="tee"),
        Junction(id=merge_id, tag=merge_tag, kind="merge"),
    )
    components = (
        inlet,
        *vessels,
        *(valve for branch_valves in valves for valve in branch_valves),
        pump,
        outlet,
        *transmitters,
        *controllers,
    )

    connections_list: list[Connection] = [
        _pipe(1, _port_endpoint(_id(inlet_tag), "out"), _junction_endpoint(split_id)),
    ]
    for index, branch_index in enumerate(branch_order):
        vessel_id = _id(vessel_tags[branch_index])
        transmitter_id = _id(transmitter_tags[branch_index])
        controlled_valve_id = _id(valve_tags[branch_index][controlled_positions[branch_index]])
        branch_start = _junction_endpoint(split_id)
        branch_end = _junction_endpoint(merge_id)
        pipe_id = len([edge for edge in connections_list if edge.kind is EdgeKind.PROCESS_PIPE]) + 1
        connections_list.append(_pipe(pipe_id, branch_start, _port_endpoint(vessel_id, "in")))
        previous_id = vessel_id
        for valve_tag in valve_tags[branch_index]:
            valve_id = _id(valve_tag)
            pipe_id += 1
            connections_list.append(
                _pipe(pipe_id, _port_endpoint(previous_id, "out"), _port_endpoint(valve_id, "in"))
            )
            previous_id = valve_id
        pipe_id += 1
        connections_list.append(_pipe(pipe_id, _port_endpoint(previous_id, "out"), branch_end))
        controller_id = _id(controller_tags[branch_index])
        connections_list.extend(
            (
                _link(
                    index + 1,
                    _port_endpoint(vessel_id, "meas"),
                    _port_endpoint(transmitter_id, "meas"),
                ),
                _signal(
                    index * 2 + 1,
                    _port_endpoint(transmitter_id, "out"),
                    _port_endpoint(controller_id, "in"),
                ),
                _signal(
                    index * 2 + 2,
                    _port_endpoint(controller_id, "out"),
                    _port_endpoint(controlled_valve_id, "signal"),
                ),
            )
        )
    pipe_tail = len([edge for edge in connections_list if edge.kind is EdgeKind.PROCESS_PIPE]) + 1
    connections_list.extend(
        (
            _pipe(
                pipe_tail, _junction_endpoint(merge_id), _port_endpoint(_id(pump_tag), "suction")
            ),
            _pipe(
                pipe_tail + 1,
                _port_endpoint(_id(pump_tag), "discharge"),
                _port_endpoint(_id(outlet_tag), "in"),
            ),
        )
    )
    connections = tuple(connections_list)
    lane_top = 285.0
    lane_step = 290.0
    hints: dict[str, tuple[float, float]] = {
        _id(inlet_tag): (90, 430),
        split_id: (320, 430),
        merge_id: (1500, 430),
        _id(pump_tag): (1680, 430),
        _id(outlet_tag): (1940, 430),
    }
    for lane, branch_index in enumerate(branch_order):
        y = lane_top + lane * lane_step
        instrument_y = 125.0 if lane == 0 else 735.0
        valve_x_positions = [650.0 + index * 200.0 for index in range(valves_per_branch)]
        hints.update(
            {
                _id(vessel_tags[branch_index]): (500, y),
                **{
                    _id(valve_tag): (valve_x_positions[valve_index], y)
                    for valve_index, valve_tag in enumerate(valve_tags[branch_index])
                },
                _id(transmitter_tags[branch_index]): (500, instrument_y),
                _id(controller_tags[branch_index]): (valve_x_positions[-1], instrument_y),
            }
        )
    return _finish(
        pattern=PatternId.COMPETING_INSTRUMENTATION,
        base=base,
        components=components,
        junctions=junctions,
        connections=connections,
        hints=hints,
        assumptions=(
            f"Two directed process alternatives contain separate measured vessels and {valves_per_branch} control valves each; signal associations select a randomized valve position.",
            "Measurement links are green dotted signal associations, not process pipes.",
            "Blue dashed control signals connect transmitters through controllers to control valves.",
            "Each process branch has a separate depicted measurement and control chain attached to its downstream valve.",
            "This is a symbolic diagram relationship, not a claim about controller behavior or plant operation.",
        ),
    )


def build_dense_process_sheet(base: int, rng: random.Random) -> DiagramGraph:
    """Build a dense three-train process sheet with independent instrument loops.

    This is a code-generated semantic graph, not a decorative drawing. Three
    process trains share inlet and discharge equipment. Each train contains a
    pump, measured vessel, two exchanger/valve bypass routes, two downstream
    control valves, transmitter, and controller. The controlled valve is
    sampled independently of its process position.
    """
    branch_count = 2 if rng.random() < 0.25 else 3
    suffixes = iter(rng.sample(range(1000, 10_000), 5 + 12 * branch_count))

    def tag(prefix: str) -> str:
        return f"{prefix}-{next(suffixes)}"

    inlet_tag, split_tag, merge_tag, outlet_tag = tag("IN"), tag("J"), tag("J"), tag("OUT")
    common_pump_tag = tag("P")
    branch_pumps = tuple(tag("P") for _ in range(branch_count))
    vessels = tuple(tag("V") for _ in range(branch_count))
    exchangers_a = tuple(tag("E") for _ in range(branch_count))
    exchangers_b = tuple(tag("E") for _ in range(branch_count))
    branch_valves_a = tuple(tag("V") for _ in range(branch_count))
    branch_valves_b = tuple(tag("V") for _ in range(branch_count))
    controlled_valves = tuple((tag("CV"), tag("CV")) for _ in range(branch_count))
    transmitters = tuple(tag("PT") for _ in range(branch_count))
    controllers = tuple(tag("PIC") for _ in range(branch_count))
    controlled_positions = tuple(rng.randrange(2) for _ in range(branch_count))
    exchanger_first_a = tuple(bool(rng.randrange(2)) for _ in range(branch_count))
    exchanger_first_b = tuple(bool(rng.randrange(2)) for _ in range(branch_count))
    local_split_tags = tuple(tag("JX") for _ in range(branch_count))
    local_merge_tags = tuple(tag("JX") for _ in range(branch_count))
    branch_order = list(range(branch_count))
    rng.shuffle(branch_order)

    inlet = _terminal(inlet_tag, outlet=False)
    outlet = _terminal(outlet_tag, outlet=True)
    common_pump = _pump(common_pump_tag)
    split_id, merge_id = _id(split_tag), _id(merge_tag)
    local_split_ids = tuple(_id(value) for value in local_split_tags)
    local_merge_ids = tuple(_id(value) for value in local_merge_tags)
    junctions = (
        Junction(id=split_id, tag=split_tag, kind="tee"),
        Junction(id=merge_id, tag=merge_tag, kind="merge"),
        *(
            junction
            for index in range(branch_count)
            for junction in (
                Junction(id=local_split_ids[index], tag=local_split_tags[index], kind="tee"),
                Junction(id=local_merge_ids[index], tag=local_merge_tags[index], kind="merge"),
            )
        ),
    )
    components = (
        inlet,
        common_pump,
        outlet,
        *(_pump(value) for value in branch_pumps),
        *(_vessel(value) for value in vessels),
        *(_exchanger(value) for value in exchangers_a),
        *(_exchanger(value) for value in exchangers_b),
        *(_valve(value) for value in branch_valves_a),
        *(_valve(value) for value in branch_valves_b),
        *(_valve(value, control=True) for pair in controlled_valves for value in pair),
        *(_transmitter(value) for value in transmitters),
        *(_controller(value) for value in controllers),
    )

    connections: list[Connection] = [
        _pipe(1, _port_endpoint(_id(inlet_tag), "out"), _junction_endpoint(split_id))
    ]
    pipe_index = 2
    signal_index = 1
    for _lane, branch_index in enumerate(branch_order):
        pump_id = _id(branch_pumps[branch_index])
        vessel_id = _id(vessels[branch_index])
        exchanger_a_id = _id(exchangers_a[branch_index])
        exchanger_b_id = _id(exchangers_b[branch_index])
        branch_valve_a_id = _id(branch_valves_a[branch_index])
        branch_valve_b_id = _id(branch_valves_b[branch_index])
        cv_ids = tuple(_id(value) for value in controlled_valves[branch_index])
        local_in, local_out = local_split_ids[branch_index], local_merge_ids[branch_index]
        process_edges: list[tuple[Endpoint, Endpoint]] = [
            (_junction_endpoint(split_id), _port_endpoint(pump_id, "suction")),
            (_port_endpoint(pump_id, "discharge"), _port_endpoint(vessel_id, "in")),
            (_port_endpoint(vessel_id, "out"), _junction_endpoint(local_in)),
        ]
        branch_paths = (
            (exchanger_a_id, branch_valve_a_id, exchanger_first_a[branch_index]),
            (exchanger_b_id, branch_valve_b_id, exchanger_first_b[branch_index]),
        )
        for exchanger_id, valve_id, exchanger_first in branch_paths:
            first, second = (
                (exchanger_id, valve_id) if exchanger_first else (valve_id, exchanger_id)
            )
            process_edges.extend(
                (
                    (_junction_endpoint(local_in), _port_endpoint(first, "in")),
                    (_port_endpoint(first, "out"), _port_endpoint(second, "in")),
                    (_port_endpoint(second, "out"), _junction_endpoint(local_out)),
                )
            )
        process_edges.extend(
            (
                (_junction_endpoint(local_out), _port_endpoint(cv_ids[0], "in")),
                (_port_endpoint(cv_ids[0], "out"), _port_endpoint(cv_ids[1], "in")),
                (_port_endpoint(cv_ids[1], "out"), _junction_endpoint(merge_id)),
            )
        )
        connections.extend(
            _pipe(pipe_index + offset, source, target)
            for offset, (source, target) in enumerate(process_edges)
        )
        pipe_index += len(process_edges)
        transmitter_id = _id(transmitters[branch_index])
        controller_id = _id(controllers[branch_index])
        target_valve_id = cv_ids[controlled_positions[branch_index]]
        connections.extend(
            (
                _link(
                    branch_index + 1,
                    _port_endpoint(vessel_id, "meas"),
                    _port_endpoint(transmitter_id, "meas"),
                ),
                _signal(
                    signal_index,
                    _port_endpoint(transmitter_id, "out"),
                    _port_endpoint(controller_id, "in"),
                ),
                _signal(
                    signal_index + 1,
                    _port_endpoint(controller_id, "out"),
                    _port_endpoint(target_valve_id, "signal"),
                ),
            )
        )
        signal_index += 2
    connections.extend(
        (
            _pipe(
                pipe_index,
                _junction_endpoint(merge_id),
                _port_endpoint(_id(common_pump_tag), "suction"),
            ),
            _pipe(
                pipe_index + 1,
                _port_endpoint(_id(common_pump_tag), "discharge"),
                _port_endpoint(_id(outlet_tag), "in"),
            ),
        )
    )

    hints: dict[str, tuple[float, float]] = {
        _id(inlet_tag): (95.0, 1010.0),
        split_id: (330.0, 1010.0),
        merge_id: (2180.0, 1010.0),
        _id(common_pump_tag): (2370.0, 1010.0),
        _id(outlet_tag): (2570.0, 1010.0),
    }
    for lane, branch_index in enumerate(branch_order):
        y = 1010.0 + (lane - (branch_count - 1) / 2) * 620.0
        instrument_y = y - 285.0
        local_split_x, local_merge_x = 850.0, 1460.0
        cv_xs = (1650.0, 1860.0)
        hints.update(
            {
                _id(branch_pumps[branch_index]): (485.0, y),
                _id(vessels[branch_index]): (665.0, y),
                local_split_ids[branch_index]: (local_split_x, y),
                (
                    _id(exchangers_a[branch_index]),
                    _id(branch_valves_a[branch_index]),
                )[0 if exchanger_first_a[branch_index] else 1]: (1050.0, y - 120.0),
                (
                    _id(exchangers_a[branch_index]),
                    _id(branch_valves_a[branch_index]),
                )[1 if exchanger_first_a[branch_index] else 0]: (1240.0, y - 120.0),
                (
                    _id(exchangers_b[branch_index]),
                    _id(branch_valves_b[branch_index]),
                )[0 if exchanger_first_b[branch_index] else 1]: (1050.0, y + 120.0),
                (
                    _id(exchangers_b[branch_index]),
                    _id(branch_valves_b[branch_index]),
                )[1 if exchanger_first_b[branch_index] else 0]: (1240.0, y + 120.0),
                local_merge_ids[branch_index]: (local_merge_x, y),
                _id(controlled_valves[branch_index][0]): (cv_xs[0], y),
                _id(controlled_valves[branch_index][1]): (cv_xs[1], y),
                _id(transmitters[branch_index]): (665.0, instrument_y),
                _id(controllers[branch_index]): (
                    cv_xs[controlled_positions[branch_index]],
                    instrument_y,
                ),
            }
        )
    return _finish(
        pattern=PatternId.DENSE_PROCESS_SHEET,
        base=base,
        components=components,
        junctions=junctions,
        connections=tuple(connections),
        hints=hints,
        assumptions=(
            f"{branch_count} parallel schematic process trains share a depicted inlet and discharge pump.",
            "Each train has a nested two-route exchanger bypass, two branch valves and two downstream control valves.",
            "Green dotted measurement links and blue dashed signal links are typed relationships, not process pipes.",
            "Controller targets are independently randomized among the valves in each train.",
            "This synthetic educational drawing does not specify process conditions, equipment states or plant operation.",
        ),
    ).with_computed_occupancy()


def build_exchanger_bypass(base: int, _rng: random.Random) -> DiagramGraph:
    """Simplified exchanger route with a separate depicted bypass route."""
    inlet, j1, ex, j2, out = (
        f"IN-{base}",
        f"J-{base + 1}",
        f"E-{base + 2}",
        f"J-{base + 3}",
        f"OUT-{base + 4}",
    )
    bypass = f"XV-{base + 5}"
    components = (
        _terminal(inlet, outlet=False),
        _exchanger(ex),
        _valve(bypass),
        _terminal(out, outlet=True),
    )
    junctions = (
        Junction(id=_id(j1), tag=j1, kind="tee"),
        Junction(id=_id(j2), tag=j2, kind="merge"),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(inlet), "out"), _junction_endpoint(_id(j1))),
        _pipe(2, _junction_endpoint(_id(j1)), _port_endpoint(_id(ex), "in"), "exchanger route"),
        _pipe(3, _port_endpoint(_id(ex), "out"), _junction_endpoint(_id(j2)), "exchanger route"),
        _pipe(
            4,
            _junction_endpoint(_id(j1)),
            _port_endpoint(_id(bypass), "in"),
            "bypass route",
        ),
        _pipe(5, _port_endpoint(_id(bypass), "out"), _junction_endpoint(_id(j2)), "bypass route"),
        _pipe(6, _junction_endpoint(_id(j2)), _port_endpoint(_id(out), "in")),
    )
    return _finish(
        pattern=PatternId.EXCHANGER_BYPASS,
        base=base,
        components=components,
        junctions=junctions,
        connections=connections,
        hints={
            _id(inlet): (120, 350),
            _id(j1): (250, 350),
            _id(ex): (520, 400),
            _id(bypass): (520, 200),
            _id(j2): (750, 350),
            _id(out): (950, 350),
        },
        assumptions=(
            "The exchanger is a single simplified process circuit for route reasoning.",
            "No heat duty, utility circuit, or thermal performance is represented.",
        ),
        waypoints={
            connections[1].id: ((250, 400), (460, 400)),
            connections[2].id: ((640, 400), (640, 380), (750, 380)),
            connections[3].id: ((250, 200), (480, 200)),
            connections[4].id: ((690, 200), (690, 320), (750, 320)),
        },
    )


def build_crossing(base: int, _rng: random.Random) -> DiagramGraph:
    """Two process routes cross visually without a junction."""
    in_a, v_a, out_a = f"IN-{base}", f"V-{base + 1}", f"OUT-{base + 2}"
    in_b, p_b, out_b = f"IN-{base + 10}", f"P-{base + 11}", f"OUT-{base + 12}"
    components = (
        _terminal(in_a, outlet=False),
        _vessel(v_a, measurement=False),
        _terminal(out_a, outlet=True),
        _terminal(in_b, outlet=False),
        _pump(p_b),
        _terminal(out_b, outlet=True),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(in_a), "out"), _port_endpoint(_id(v_a), "in"), "route A"),
        _pipe(2, _port_endpoint(_id(v_a), "out"), _port_endpoint(_id(out_a), "in"), "route A"),
        _pipe(3, _port_endpoint(_id(in_b), "out"), _port_endpoint(_id(p_b), "suction"), "route B"),
        _pipe(
            4,
            _port_endpoint(_id(p_b), "discharge"),
            _port_endpoint(_id(out_b), "in"),
            "route B",
        ),
    )
    crossing_id = f"X-{base + 20}"
    return _finish(
        pattern=PatternId.CROSSING,
        base=base,
        components=components,
        junctions=(),
        connections=connections,
        hints={
            _id(in_a): (110, 245),
            _id(v_a): (350, 245),
            _id(out_a): (760, 245),
            _id(in_b): (110, 500),
            _id(p_b): (350, 500),
            _id(out_b): (960, 500),
        },
        assumptions=(
            "A small X marks a non-connected visual crossing.",
            "No process relationship exists between route A and route B.",
        ),
        # Route B crosses route A at x=600, then returns to the outlet on a
        # vertical lane outside the terminal glyph. The prior x=960 lane ran
        # through the outlet symbol and was discarded by the router.
        waypoints={connections[3].id: ((600, 500), (600, 150), (850, 150), (850, 500))},
        crossing_ids=(crossing_id,),
    )


def build_multi_stage(base: int, _rng: random.Random) -> DiagramGraph:
    """A longer synthetic route: vessel, pump, vessel, exchanger, outlet."""
    tags = (
        f"IN-{base}",
        f"V-{base + 1}",
        f"P-{base + 2}",
        f"V-{base + 3}",
        f"E-{base + 4}",
        f"OUT-{base + 5}",
    )

    inlet, first_vessel, pump, second_vessel, exchanger, outlet = tags
    components = (
        _terminal(inlet, outlet=False),
        _vessel(first_vessel),
        _pump(pump),
        _vessel(second_vessel, measurement=False),
        _exchanger(exchanger),
        _terminal(outlet, outlet=True),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(inlet), "out"), _port_endpoint(_id(first_vessel), "in")),
        _pipe(2, _port_endpoint(_id(first_vessel), "out"), _port_endpoint(_id(pump), "suction")),
        _pipe(3, _port_endpoint(_id(pump), "discharge"), _port_endpoint(_id(second_vessel), "in")),
        _pipe(4, _port_endpoint(_id(second_vessel), "out"), _port_endpoint(_id(exchanger), "in")),
        _pipe(5, _port_endpoint(_id(exchanger), "out"), _port_endpoint(_id(outlet), "in")),
    )
    return _finish(
        pattern=PatternId.MULTI_STAGE,
        base=base,
        components=components,
        junctions=(),
        connections=connections,
        hints={
            _id(inlet): (80, 350),
            _id(first_vessel): (245, 350),
            _id(pump): (420, 350),
            _id(second_vessel): (590, 350),
            _id(exchanger): (760, 350),
            _id(outlet): (960, 350),
        },
        assumptions=(
            "Synthetic multi-stage route for connectivity reasoning; not a process design.",
            "The exchanger is the single simplified circuit defined by educational_synthetic_v1.",
            "No operating state, duty, sizing, or actual flow is implied.",
        ),
    )


def build_serial_chain(
    base: int,
    rng: random.Random,
    *,
    route_length_edges: int | None = None,
) -> DiagramGraph:
    """Construct a directed serial process chain at a requested edge depth.

    Edge depth counts depicted process-pipe connections from inlet to outlet.
    With no target, choose one of the supported ladder depths deterministically
    from the supplied RNG.
    """
    supported_depths = (2, 4, 6, 8)
    depth = route_length_edges if route_length_edges is not None else rng.choice(supported_depths)
    if depth not in supported_depths:
        raise ValueError(f"route_length_edges must be one of {supported_depths}; got {depth}")

    inlet_tag = f"IN-{base}"
    outlet_tag = f"OUT-{base + depth + 1}"
    chain: list[Component] = [_terminal(inlet_tag, outlet=False)]
    equipment_builders = (_vessel, _pump, _valve, _exchanger)
    equipment_prefixes = ("V", "P", "XV", "E")
    offset = rng.randrange(len(equipment_builders))
    for index in range(depth - 1):
        builder_index = (offset + index) % len(equipment_builders)
        tag = f"{equipment_prefixes[builder_index]}-{base + index + 1}"
        equipment = equipment_builders[builder_index](tag)
        chain.append(equipment)
    chain.append(_terminal(outlet_tag, outlet=True))

    def input_port(component: Component) -> str:
        if component.type is ComponentType.INLET:
            return "out"
        if component.type is ComponentType.PUMP:
            return "suction"
        return "in"

    def output_port(component: Component) -> str:
        if component.type is ComponentType.OUTLET:
            return "in"
        if component.type is ComponentType.PUMP:
            return "discharge"
        return "out"

    connections = tuple(
        _pipe(
            index,
            _port_endpoint(_id(first.tag), output_port(first)),
            _port_endpoint(_id(second.tag), input_port(second)),
        )
        for index, (first, second) in enumerate(pairwise(chain), 1)
    )
    spacing = 1000.0 / max(1, len(chain) - 1)
    hints = {
        _id(component.tag): (80.0 + index * spacing, 350.0) for index, component in enumerate(chain)
    }
    graph = _finish(
        pattern=PatternId.SERIAL_CHAIN,
        base=base,
        components=tuple(chain),
        junctions=(),
        connections=connections,
        hints=hints,
        assumptions=(
            "Constructed serial topology for controlled route-depth reasoning.",
            "The diagram describes connectivity only; no operating state or process behavior is implied.",
        ),
    )
    return graph.model_copy(
        update={
            "metadata": {
                **graph.metadata,
                "requested_route_length_edges": depth,
                "composition": "serial_equipment_chain_v1",
            }
        }
    )


def build_parallel_equipment(base: int, _rng: random.Random) -> DiagramGraph:
    """Split and merge around a two-stage exchanger branch and a pump branch."""
    inlet, split, exchanger, vessel, pump, merge, outlet = (
        f"IN-{base}",
        f"J-{base + 1}",
        f"E-{base + 2}",
        f"V-{base + 3}",
        f"P-{base + 4}",
        f"J-{base + 5}",
        f"OUT-{base + 6}",
    )
    components = (
        _terminal(inlet, outlet=False),
        _exchanger(exchanger),
        _vessel(vessel, measurement=False),
        _pump(pump),
        _terminal(outlet, outlet=True),
    )
    junctions = (
        Junction(id=_id(split), tag=split, kind="tee"),
        Junction(id=_id(merge), tag=merge, kind="merge"),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(inlet), "out"), _junction_endpoint(_id(split))),
        _pipe(
            2, _junction_endpoint(_id(split)), _port_endpoint(_id(exchanger), "in"), "upper branch"
        ),
        _pipe(
            3,
            _port_endpoint(_id(exchanger), "out"),
            _port_endpoint(_id(vessel), "in"),
            "upper branch",
        ),
        _pipe(
            4, _port_endpoint(_id(vessel), "out"), _junction_endpoint(_id(merge)), "upper branch"
        ),
        _pipe(
            5, _junction_endpoint(_id(split)), _port_endpoint(_id(pump), "suction"), "lower branch"
        ),
        _pipe(
            6,
            _port_endpoint(_id(pump), "discharge"),
            _junction_endpoint(_id(merge)),
            "lower branch",
        ),
        _pipe(7, _junction_endpoint(_id(merge)), _port_endpoint(_id(outlet), "in")),
    )
    return _finish(
        pattern=PatternId.PARALLEL_EQUIPMENT,
        base=base,
        components=components,
        junctions=junctions,
        connections=connections,
        hints={
            _id(inlet): (90, 350),
            _id(split): (240, 350),
            _id(exchanger): (470, 230),
            _id(vessel): (660, 230),
            _id(pump): (500, 485),
            _id(merge): (870, 350),
            _id(outlet): (1070, 350),
        },
        assumptions=(
            "Two depicted equipment branches share explicit split and merge junctions; one contains a simplified exchanger followed by a vessel, the other a pump.",
            "No flow split, balancing, pump duty, or valve operating state is implied.",
        ),
        waypoints={
            connections[1].id: ((240, 230), (425, 230)),
            connections[2].id: ((515, 230), (620, 230)),
            connections[3].id: ((755, 230), (870, 230), (870, 350)),
            connections[4].id: ((240, 485), (455, 485)),
            connections[5].id: ((545, 485), (870, 485), (870, 350)),
        },
    )


def build_shared_parallel(base: int, _rng: random.Random) -> DiagramGraph:
    """Place a shared vessel before two directed alternative equipment routes."""
    inlet, vessel, split, valve, pump, merge, outlet = (
        f"IN-{base}",
        f"V-{base + 1}",
        f"J-{base + 2}",
        f"XV-{base + 3}",
        f"P-{base + 4}",
        f"J-{base + 5}",
        f"OUT-{base + 6}",
    )
    components = (
        _terminal(inlet, outlet=False),
        _vessel(vessel, measurement=False),
        _valve(valve),
        _pump(pump),
        _terminal(outlet, outlet=True),
    )
    junctions = (
        Junction(id=_id(split), tag=split, kind="tee"),
        Junction(id=_id(merge), tag=merge, kind="merge"),
    )
    connections = (
        _pipe(1, _port_endpoint(_id(inlet), "out"), _port_endpoint(_id(vessel), "in")),
        _pipe(2, _port_endpoint(_id(vessel), "out"), _junction_endpoint(_id(split))),
        _pipe(3, _junction_endpoint(_id(split)), _port_endpoint(_id(valve), "in"), "upper branch"),
        _pipe(4, _port_endpoint(_id(valve), "out"), _junction_endpoint(_id(merge)), "upper branch"),
        _pipe(
            5, _junction_endpoint(_id(split)), _port_endpoint(_id(pump), "suction"), "lower branch"
        ),
        _pipe(
            6,
            _port_endpoint(_id(pump), "discharge"),
            _junction_endpoint(_id(merge)),
            "lower branch",
        ),
        _pipe(7, _junction_endpoint(_id(merge)), _port_endpoint(_id(outlet), "in")),
    )
    return _finish(
        pattern=PatternId.SHARED_PARALLEL,
        base=base,
        components=components,
        junctions=junctions,
        connections=connections,
        hints={
            _id(inlet): (80, 350),
            _id(vessel): (280, 350),
            _id(split): (460, 350),
            _id(valve): (650, 230),
            _id(pump): (650, 470),
            _id(merge): (850, 350),
            _id(outlet): (1050, 350),
        },
        assumptions=(
            "The vessel is on the shared depicted route before a two-branch split.",
            "The branches are schematic alternatives; no process-flow balance or equipment state is implied.",
        ),
        waypoints={
            connections[2].id: ((460, 230), (605, 230)),
            connections[3].id: ((695, 230), (850, 230), (850, 350)),
            connections[4].id: ((460, 470), (605, 470)),
            connections[5].id: ((695, 470), (850, 470), (850, 350)),
        },
    )


def _build_serial_chain_default(base: int, rng: random.Random) -> DiagramGraph:
    return build_serial_chain(base, rng)


def _build_nested_network(base: int, rng: random.Random) -> DiagramGraph:
    """Load the diagnostic composition builder after pattern helpers exist."""
    from pidfactory.domain.composition import build_nested_diagnostic_network

    return build_nested_diagnostic_network(base, rng)


BUILDERS: dict[PatternId, Builder] = {
    PatternId.TRANSFER: build_transfer,
    PatternId.SPLIT_MERGE: build_split_merge,
    PatternId.BYPASS: build_bypass,
    PatternId.MEASUREMENT_CONTROL: build_measurement_control,
    PatternId.COMPETING_INSTRUMENTATION: build_competing_instrumentation,
    PatternId.DENSE_PROCESS_SHEET: build_dense_process_sheet,
    PatternId.INDUSTRIAL_DENSE: build_industrial_dense_v1,
    PatternId.INDUSTRIAL_DENSE_V2: build_industrial_dense_v2,
    PatternId.INDUSTRIAL_DENSE_V3: build_industrial_dense_v3,
    PatternId.EXCHANGER_BYPASS: build_exchanger_bypass,
    PatternId.CROSSING: build_crossing,
    PatternId.MULTI_STAGE: build_multi_stage,
    PatternId.PARALLEL_EQUIPMENT: build_parallel_equipment,
    PatternId.SERIAL_CHAIN: _build_serial_chain_default,
    PatternId.SHARED_PARALLEL: build_shared_parallel,
    PatternId.NESTED_NETWORK: _build_nested_network,
}

LEGACY_PATTERNS: tuple[PatternId, ...] = (
    PatternId.TRANSFER,
    PatternId.SPLIT_MERGE,
    PatternId.BYPASS,
    PatternId.MEASUREMENT_CONTROL,
    PatternId.EXCHANGER_BYPASS,
    PatternId.CROSSING,
)
EXPANDED_PATTERNS: tuple[PatternId, ...] = (
    *LEGACY_PATTERNS,
    PatternId.MULTI_STAGE,
    PatternId.PARALLEL_EQUIPMENT,
    PatternId.COMPETING_INSTRUMENTATION,
    PatternId.DENSE_PROCESS_SHEET,
)
DIAGNOSTIC_PATTERNS: tuple[PatternId, ...] = (
    *EXPANDED_PATTERNS,
    PatternId.SERIAL_CHAIN,
    PatternId.SHARED_PARALLEL,
    PatternId.NESTED_NETWORK,
)

PATTERN_ASSUMPTIONS: dict[PatternId, tuple[str, ...]] = {
    pattern: builder(101, random.Random(0)).assumptions
    for pattern, builder in BUILDERS.items()
    if pattern is not PatternId.NESTED_NETWORK
}
PATTERN_ASSUMPTIONS[PatternId.NESTED_NETWORK] = (
    "A deterministic nested serial/parallel composition for visual route reasoning.",
    "Branches are schematic alternatives; no process-flow balance or equipment state is implied.",
    "Process-pipe direction is the depicted design direction, not observed physical flow.",
)
