"""Procedural multi-train process networks for scalable synthetic drawings.

The builder uses repeated process trains connected by explicit feed and
collection headers. It is an experimental profile and does not replace the
reviewed legacy or industrial_dense grammars.
"""

from __future__ import annotations

import random
from itertools import pairwise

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


def _port(
    component_id: str,
    name: str,
    role: PortRole,
    medium: PortMedium,
    side: str,
    circuit: str | None = None,
) -> Port:
    return Port(
        id=f"{component_id}.{name}",
        component_id=component_id,
        role=role,
        medium=medium,
        side=side,  # type: ignore[arg-type]
        circuit_id=circuit,
    )


def _equipment(
    index: int,
    kind: ComponentType,
    *,
    tag: str,
    measured: bool,
    controlled: bool,
    flow_direction: int = 1,
) -> Component:
    if flow_direction not in {-1, 1}:
        raise ValueError("flow_direction must be -1 or 1")
    component_id = f"EQ{index:04d}"
    process = PortMedium.PROCESS
    input_side = "left" if flow_direction == 1 else "right"
    output_side = "right" if flow_direction == 1 else "left"
    ports = [
        _port(component_id, "in", PortRole.PROCESS_IN, process, input_side, "process"),
        _port(component_id, "out", PortRole.PROCESS_OUT, process, output_side, "process"),
    ]
    transitions = [
        InternalTransition(
            id=f"TR{index:04d}",
            source_port_id=f"{component_id}.in",
            target_port_id=f"{component_id}.out",
            medium=process,
            circuit_id="process",
        )
    ]
    if measured:
        ports.append(_port(component_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "top"))
    if controlled:
        ports.append(_port(component_id, "signal", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "top"))
    return Component(
        id=component_id,
        type=kind,
        tag=tag,
        ports=tuple(ports),
        role={
            ComponentType.COLUMN: "separation column",
            ComponentType.VESSEL: "process vessel",
            ComponentType.PUMP: "parallel-train transfer pump",
            ComponentType.EXCHANGER: "process heat exchanger",
            ComponentType.VALVE: "isolation valve",
            ComponentType.CONTROL_VALVE: "instrumented control valve",
        }.get(kind, "process equipment"),
        width={
            ComponentType.VESSEL: 116,
            ComponentType.PUMP: 84,
            ComponentType.EXCHANGER: 116,
            ComponentType.VALVE: 66,
            ComponentType.CONTROL_VALVE: 84,
        }.get(kind, 100),
        height={
            ComponentType.VESSEL: 82,
            ComponentType.PUMP: 62,
            ComponentType.EXCHANGER: 70,
            ComponentType.VALVE: 46,
            ComponentType.CONTROL_VALVE: 54,
        }.get(kind, 60),
        internal_transitions=tuple(transitions),
    )


def _grouped_rows(trains: int, group_count: int) -> list[list[int]]:
    """Return contiguous row groups, distributing remainder to early groups."""
    quotient, remainder = divmod(trains, group_count)
    groups: list[list[int]] = []
    start = 0
    for index in range(group_count):
        size = quotient + int(index < remainder)
        groups.append(list(range(start, start + size)))
        start += size
    return groups


def _boundary(
    component_id: str,
    tag: str,
    kind: ComponentType,
    role: PortRole,
    side: str,
) -> Component:
    return Component(
        id=component_id,
        type=kind,
        tag=tag,
        ports=(
            _port(
                component_id,
                "process",
                role,
                PortMedium.PROCESS,
                side,
                "process",
            ),
        ),
        role="feed boundary" if kind is ComponentType.INLET else "product boundary",
        width=72,
        height=44,
    )


def _random_tag(rng: random.Random, prefix: str, used: set[str]) -> str:
    for _ in range(10_000):
        tag = f"{prefix}-{rng.randrange(1000, 10_000):04d}"
        if tag not in used:
            used.add(tag)
            return tag
    raise RuntimeError("could not produce a unique equipment tag")


def build_industrial_scale_v1(
    seed: int,
    *,
    trains: int,
    equipment_per_train: int,
    architecture: str = "parallel_headers",
) -> DiagramGraph:
    """Build a deterministic multi-train process network at a requested scale.

    Each train has its own vessel, control valve, and independent measurement
    chain. Shared feed and collection headers create the process alternatives.
    """
    if not 2 <= trains <= 12:
        raise ValueError("trains must be between 2 and 12")
    if not 4 <= equipment_per_train <= 12:
        raise ValueError("equipment_per_train must be between 4 and 12")
    if architecture not in {
        "parallel_headers",
        "dual_feed_groups",
        "dual_product_groups",
        "independent_trains",
        "staggered_headers",
        "distributed",
    }:
        raise ValueError("unsupported architecture")

    rng = random.Random(seed)
    tag_rng = random.Random(seed ^ 0x5EED_1A57)
    used_tags: set[str] = set()
    components: list[Component] = []
    junctions: list[Junction] = []
    connections: list[Connection] = []
    hints: dict[str, list[float]] = {}
    first_y = 320.0
    row_gap = 230.0
    start_x = 560.0
    step_x = 175.0
    outlet_x = start_x + equipment_per_train * step_x + 70.0
    split_ids = [f"JS{i:02d}" for i in range(trains)]
    collect_ids = [f"JC{i:02d}" for i in range(trains)]
    if architecture == "independent_trains":
        feed_groups = [[row] for row in range(trains)]
        product_groups = [[row] for row in range(trains)]
    elif architecture == "dual_feed_groups":
        feed_groups = _grouped_rows(trains, 2)
        product_groups = [list(range(trains))]
    elif architecture == "dual_product_groups":
        feed_groups = [list(range(trains))]
        product_groups = _grouped_rows(trains, 2)
    else:
        feed_groups = [list(range(trains))]
        product_groups = [list(range(trains))]
    feed_group_for_row = {
        row: group_index for group_index, group in enumerate(feed_groups) for row in group
    }
    product_group_for_row = {
        row: group_index for group_index, group in enumerate(product_groups) for row in group
    }
    feed_inlets = [f"INLET{index}" for index in range(len(feed_groups))]
    product_outlets = [f"OUTLET{index}" for index in range(len(product_groups))]
    for row, (split_id, collect_id) in enumerate(zip(split_ids, collect_ids, strict=True)):
        y = first_y + row * row_gap
        if architecture != "independent_trains":
            junctions.extend(
                (
                    Junction(
                        id=split_id,
                        tag=_random_tag(tag_rng, "J", used_tags),
                        kind="tee",
                    ),
                    Junction(
                        id=collect_id,
                        tag=_random_tag(tag_rng, "J", used_tags),
                        kind="merge",
                    ),
                )
            )
            hints[split_id] = [330.0, y]
            hints[collect_id] = [outlet_x, y]
    for group_index, group in enumerate(feed_groups):
        inlet_id = feed_inlets[group_index]
        first_row = group[0]
        component = _boundary(
            inlet_id,
            _random_tag(tag_rng, "IN", used_tags),
            ComponentType.INLET,
            PortRole.PROCESS_OUT,
            "right",
        )
        components.append(component)
        hints[inlet_id] = [130.0, first_y + first_row * row_gap]
    for group_index, group in enumerate(product_groups):
        outlet_id = product_outlets[group_index]
        last_row = group[-1]
        component = _boundary(
            outlet_id,
            _random_tag(tag_rng, "OUT", used_tags),
            ComponentType.OUTLET,
            PortRole.PROCESS_IN,
            "left",
        )
        components.append(component)
        hints[outlet_id] = [
            outlet_x + 230.0,
            first_y + last_row * row_gap,
        ]

    next_component = 1000
    instruments: list[tuple[str, str, str, str]] = []
    type_cycle = (
        ComponentType.VESSEL,
        ComponentType.EXCHANGER,
        ComponentType.PUMP,
        ComponentType.VALVE,
        ComponentType.CONTROL_VALVE,
    )
    for row in range(trains):
        y = first_y + row * row_gap
        sequence = [
            type_cycle[(index + row) % len(type_cycle)] for index in range(equipment_per_train)
        ]
        if architecture == "staggered_headers" and row % 2:
            sequence.reverse()
        elif architecture == "distributed":
            rng.shuffle(sequence)
            if ComponentType.VESSEL not in sequence:
                sequence[0] = ComponentType.VESSEL
        valve_indices = [
            index for index, kind in enumerate(sequence) if kind is ComponentType.CONTROL_VALVE
        ]
        if not valve_indices:
            sequence[-1] = ComponentType.CONTROL_VALVE
            valve_indices = [equipment_per_train - 1]
        vessel_indices = [
            index for index, kind in enumerate(sequence) if kind is ComponentType.VESSEL
        ]
        if not vessel_indices:
            vessel_index = rng.choice(
                [
                    index
                    for index, kind in enumerate(sequence)
                    if kind is not ComponentType.CONTROL_VALVE
                ]
            )
            sequence[vessel_index] = ComponentType.VESSEL
            vessel_indices = [vessel_index]
        # Keep the instrument chain directed through clear space: the measured
        # vessel precedes its selected valve, and the controller is placed
        # between them. This is a geometry contract, not an answer-position
        # rule; the selected pair is randomized independently in each lane.
        feasible_pairs = [
            (vessel_index, valve_index)
            for vessel_index in vessel_indices
            for valve_index in valve_indices
            if valve_index >= vessel_index + 2
        ]
        if not feasible_pairs:
            vessel_source = rng.choice(vessel_indices)
            vessel_index = rng.choice(list(range(max(1, equipment_per_train // 3))))
            sequence[vessel_source], sequence[vessel_index] = (
                sequence[vessel_index],
                sequence[vessel_source],
            )
            valve_index = rng.choice(
                list(range(max(vessel_index + 2, equipment_per_train // 2), equipment_per_train))
                or list(range(vessel_index + 2, equipment_per_train))
            )
            current_valve_indices = [
                index for index, kind in enumerate(sequence) if kind is ComponentType.CONTROL_VALVE
            ]
            if valve_index not in current_valve_indices:
                valve_source = rng.choice(current_valve_indices)
                sequence[valve_source], sequence[valve_index] = (
                    sequence[valve_index],
                    sequence[valve_source],
                )
            vessel_indices = [
                index for index, kind in enumerate(sequence) if kind is ComponentType.VESSEL
            ]
            valve_indices = [
                index for index, kind in enumerate(sequence) if kind is ComponentType.CONTROL_VALVE
            ]
            feasible_pairs = [
                (vessel_index, valve_index)
                for vessel_index in vessel_indices
                for valve_index in valve_indices
                if valve_index >= vessel_index + 2
            ]
        vessel_index, valve_index = rng.choice(feasible_pairs)
        # If there are several control valves, sample only those positioned
        # after the selected vessel with room for the transmitter/controller.
        valve_index = rng.choice([index for index in valve_indices if index >= vessel_index + 2])
        lane_components: list[Component] = []
        for offset, kind in enumerate(sequence):
            next_component += 1
            component = _equipment(
                next_component,
                kind,
                tag=_random_tag(tag_rng, kind.value[:2].upper(), used_tags),
                measured=offset == vessel_index,
                controlled=offset == valve_index,
            )
            lane_components.append(component)
            components.append(component)
            hints[component.id] = [start_x + offset * step_x, y]

        if architecture == "independent_trains":
            inlet_id = feed_inlets[feed_group_for_row[row]]
            outlet_id = product_outlets[product_group_for_row[row]]
            connections.append(
                Connection(
                    id=f"P{row:02d}IN",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="port", id=f"{inlet_id}.process"),
                    target=Endpoint(kind="port", id=f"{lane_components[0].id}.in"),
                    service="independent train feed",
                )
            )
        else:
            outlet_id = ""
            connections.append(
                Connection(
                    id=f"P{row:02d}IN",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="junction", id=split_ids[row]),
                    target=Endpoint(kind="port", id=f"{lane_components[0].id}.in"),
                    service="train feed branch",
                )
            )
        for index, (source, target) in enumerate(pairwise(lane_components)):
            connections.append(
                Connection(
                    id=f"P{row:02d}L{index:02d}",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="port", id=f"{source.id}.out"),
                    target=Endpoint(kind="port", id=f"{target.id}.in"),
                    service="process train",
                )
            )
        if architecture == "independent_trains":
            connections.append(
                Connection(
                    id=f"P{row:02d}OUT",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="port", id=f"{lane_components[-1].id}.out"),
                    target=Endpoint(kind="port", id=f"{outlet_id}.process"),
                    service="independent train product",
                )
            )
        else:
            connections.append(
                Connection(
                    id=f"P{row:02d}OUT",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="port", id=f"{lane_components[-1].id}.out"),
                    target=Endpoint(kind="junction", id=collect_ids[row]),
                    service="train product branch",
                )
            )
        vessel = lane_components[vessel_index]
        valve = lane_components[valve_index]
        transmitter_id = f"PT{row:02d}"
        controller_id = f"PIC{row:02d}"
        transmitter = Component(
            id=transmitter_id,
            type=ComponentType.PRESSURE_TRANSMITTER,
            tag=_random_tag(tag_rng, "PT", used_tags),
            ports=(
                _port(transmitter_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "bottom"),
                _port(transmitter_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "right"),
            ),
            role="pressure transmitter",
            width=60,
            height=44,
        )
        controller = Component(
            id=controller_id,
            type=ComponentType.CONTROLLER,
            tag=_random_tag(tag_rng, "PIC", used_tags),
            ports=(
                _port(controller_id, "in", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "left"),
                _port(controller_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "right"),
            ),
            role="indicating controller",
            width=70,
            height=44,
        )
        components.extend((transmitter, controller))
        vessel_x = hints[vessel.id][0]
        valve_x = hints[valve.id][0]
        signal_y = y - 110.0
        hints[transmitter_id] = [vessel_x, signal_y]
        hints[controller_id] = [valve_x - 95.0, signal_y]
        instruments.append((vessel.id, transmitter_id, controller_id, valve.id))

    if architecture != "independent_trains":
        for group_index, group in enumerate(feed_groups):
            for row, next_row in pairwise(group):
                connections.append(
                    Connection(
                        id=f"FH{group_index:02d}-{row:02d}",
                        kind=EdgeKind.PROCESS_PIPE,
                        source=Endpoint(kind="junction", id=split_ids[row]),
                        target=Endpoint(kind="junction", id=split_ids[next_row]),
                        service="shared feed header",
                    )
                )
            connections.append(
                Connection(
                    id=f"FEED{group_index:02d}",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="port", id=f"{feed_inlets[group_index]}.process"),
                    target=Endpoint(kind="junction", id=split_ids[group[0]]),
                    service="feed boundary connection",
                )
            )
        for group_index, group in enumerate(product_groups):
            for row, next_row in pairwise(group):
                connections.append(
                    Connection(
                        id=f"CH{group_index:02d}-{row:02d}",
                        kind=EdgeKind.PROCESS_PIPE,
                        source=Endpoint(kind="junction", id=collect_ids[row]),
                        target=Endpoint(kind="junction", id=collect_ids[next_row]),
                        service="shared collection header",
                    )
                )
            connections.append(
                Connection(
                    id=f"PRODUCT{group_index:02d}",
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="junction", id=collect_ids[group[-1]]),
                    target=Endpoint(kind="port", id=f"{product_outlets[group_index]}.process"),
                    service="product boundary connection",
                )
            )
    for row, (vessel_id, transmitter_id, controller_id, valve_id) in enumerate(instruments):
        connections.extend(
            (
                Connection(
                    id=f"M{row:02d}",
                    kind=EdgeKind.MEASUREMENT_LINK,
                    source=Endpoint(kind="port", id=f"{vessel_id}.meas"),
                    target=Endpoint(kind="port", id=f"{transmitter_id}.meas"),
                    design_direction=False,
                    service="measurement association",
                ),
                Connection(
                    id=f"S{row:02d}A",
                    kind=EdgeKind.CONTROL_SIGNAL,
                    source=Endpoint(kind="port", id=f"{transmitter_id}.out"),
                    target=Endpoint(kind="port", id=f"{controller_id}.in"),
                    service="measurement signal",
                ),
                Connection(
                    id=f"S{row:02d}B",
                    kind=EdgeKind.CONTROL_SIGNAL,
                    source=Endpoint(kind="port", id=f"{controller_id}.out"),
                    target=Endpoint(kind="port", id=f"{valve_id}.signal"),
                    service="control signal",
                ),
            )
        )

    return DiagramGraph(
        id=f"industrial-scale-{seed:05d}",
        pattern_id=PatternId.INDUSTRIAL_SCALE_V1,
        schema_version="2.0",
        components=tuple(components),
        junctions=tuple(junctions),
        connections=tuple(connections),
        assumptions=(
            "Original synthetic process-network benchmark schematic, not a plant design.",
            "Process routes traverse only declared port transitions and process pipes.",
            "Measurement and control signals are separate from process connectivity.",
            "Shared headers are directed in the displayed direction.",
        ),
        profile=DRAWING_PROFILE,
        legend_version=SYMBOL_LEGEND_VERSION,
        metadata={
            "grammar_profile": "industrial_scale_v1",
            "layout_engine": "procedural_train_header_v1",
            "architecture": architecture,
            "layout_hints": hints,
            "route_waypoints": {},
            "crossing_ids": [],
            "train_count": trains,
            "equipment_per_train": equipment_per_train,
            "requested_scale": len(components),
            "feed_groups": feed_groups,
            "product_groups": product_groups,
            "instrumentation_chains": [
                {
                    "train_index": row,
                    "vessel_id": vessel_id,
                    "transmitter_id": transmitter_id,
                    "controller_id": controller_id,
                    "control_valve_id": valve_id,
                }
                for row, (vessel_id, transmitter_id, controller_id, valve_id) in enumerate(
                    instruments
                )
            ],
        },
    ).with_computed_occupancy()
