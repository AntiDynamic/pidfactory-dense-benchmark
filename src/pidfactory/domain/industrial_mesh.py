"""Experimental two-dimensional, interconnected synthetic P&ID networks.

This profile is deliberately separate from the reviewed production grammars.
It composes typed process regions on a grid and records every layout hint and
route so that the same graph can be regenerated and checked deterministically.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from itertools import pairwise
from math import ceil, sqrt
from typing import Literal

from pidfactory.domain.industrial_scale import _equipment, _port, _random_tag
from pidfactory.domain.schema import (
    Component,
    ComponentType,
    Connection,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    Junction,
    PatternId,
    PortMedium,
    PortRole,
)
from pidfactory.domain.symbol_legend import DRAWING_PROFILE, SYMBOL_LEGEND_VERSION

_ARCHITECTURE_SEQUENCES: dict[str, tuple[ComponentType, ...]] = {
    "separation_recovery": (
        ComponentType.PUMP,
        ComponentType.VESSEL,
        ComponentType.COLUMN,
        ComponentType.CONTROL_VALVE,
        ComponentType.EXCHANGER,
    ),
    "pump_distribution": (
        ComponentType.PUMP,
        ComponentType.VESSEL,
        ComponentType.PUMP,
        ComponentType.CONTROL_VALVE,
        ComponentType.VALVE,
    ),
    "heat_recovery": (
        ComponentType.EXCHANGER,
        ComponentType.VESSEL,
        ComponentType.EXCHANGER,
        ComponentType.CONTROL_VALVE,
        ComponentType.PUMP,
    ),
    "interconnected_regions": (
        ComponentType.VALVE,
        ComponentType.VESSEL,
        ComponentType.COLUMN,
        ComponentType.CONTROL_VALVE,
        ComponentType.PUMP,
    ),
}
_ARCHITECTURE_NAMES = tuple(_ARCHITECTURE_SEQUENCES)
_BYPASS_ARCHITECTURES = frozenset({"heat_recovery", "interconnected_regions"})
_CROSS_TIE_FRACTIONS: dict[str, tuple[tuple[int, int, float], ...]] = {
    "separation_recovery": ((0, 1, 0.5),),
    "pump_distribution": ((0, 1, 1 / 3), (1, 0, 2 / 3)),
    "heat_recovery": ((0, 1, 2 / 3),),
    "interconnected_regions": ((0, 1, 1 / 3), (1, 0, 2 / 3)),
}


@dataclass
class _Module:
    index: int
    architecture: str
    input_junction: str
    output_junction: str
    recycle_junction: str
    origin: tuple[float, float]
    width: float
    center_y: float
    branch_rows: list[float]
    branch_outlets: list[str]
    branch_lengths: list[int]


@dataclass
class _BuildState:
    components: list[Component] = field(default_factory=list)
    junctions: list[Junction] = field(default_factory=list)
    connections: list[Connection] = field(default_factory=list)
    hints: dict[str, list[float]] = field(default_factory=dict)
    waypoints: dict[str, list[list[float]]] = field(default_factory=dict)
    instrument_chains: list[dict[str, str | int]] = field(default_factory=list)
    used_tags: set[str] = field(default_factory=set)
    equipment_index: int = 1000


def _edge(
    edge_id: str,
    source_id: str,
    target_id: str,
    *,
    source_junction: bool,
    target_junction: bool,
    service: str,
    kind: EdgeKind = EdgeKind.PROCESS_PIPE,
    design_direction: bool = True,
) -> Connection:
    return Connection(
        id=edge_id,
        kind=kind,
        source=Endpoint(
            kind="junction" if source_junction else "port",
            id=source_id if source_junction else f"{source_id}.out",
        ),
        target=Endpoint(
            kind="junction" if target_junction else "port",
            id=target_id if target_junction else f"{target_id}.in",
        ),
        design_direction=design_direction,
        service=service,
    )


def _add_junction(
    state: _BuildState,
    identifier: str,
    *,
    kind: Literal["tee", "merge"],
    x: float,
    y: float,
    tag_rng: random.Random,
) -> None:
    state.junctions.append(
        Junction(id=identifier, kind=kind, tag=_random_tag(tag_rng, "J", state.used_tags))
    )
    state.hints[identifier] = [x, y]


def _boundary(identifier: str, tag: str, *, inlet: bool) -> Component:
    return Component(
        id=identifier,
        type=ComponentType.INLET if inlet else ComponentType.OUTLET,
        tag=tag,
        ports=(
            _port(
                identifier,
                "out" if inlet else "in",
                PortRole.PROCESS_OUT if inlet else PortRole.PROCESS_IN,
                PortMedium.PROCESS,
                "right" if inlet else "left",
                "process",
            ),
        ),
        role="feed boundary" if inlet else "product boundary",
        width=72,
        height=44,
    )


def _route_point(
    endpoint: Endpoint,
    *,
    components: dict[str, Component],
    hints: dict[str, list[float]],
) -> tuple[float, float]:
    """Return a deterministic equipment-port or junction attachment point."""
    if endpoint.kind == "junction":
        point = hints[endpoint.id]
        return point[0], point[1]
    component_id, _port_name = endpoint.id.rsplit(".", 1)
    component = components[component_id]
    port = next(port for port in component.ports if port.id == endpoint.id)
    center_x, center_y = hints[component_id]
    width = component.width or 80.0
    height = component.height or 60.0
    if port.side == "left":
        return center_x - width / 2, center_y + height * port.offset
    if port.side == "right":
        return center_x + width / 2, center_y + height * port.offset
    if port.side == "top":
        return center_x + width * port.offset, center_y - height / 2
    return center_x + width * port.offset, center_y + height / 2


def _module_sizes(target_symbols: int, module_count: int) -> list[int]:
    process_count = target_symbols - 2 - 2 * module_count
    quotient, remainder = divmod(process_count, module_count)
    return [quotient + int(index < remainder) for index in range(module_count)]


def _module_positions(
    module_count: int, *, columns: int, cell_width: float, cell_height: float
) -> list[tuple[float, float]]:
    """Pack regional motifs on a staggered grid to reduce empty gutters.

    This is a macro layout only; each module retains its authored local routes.
    The stagger breaks the rigid four-corner composition while preserving
    enough room for the port-aware router to find independent corridors.
    """
    margin_x, margin_y = 300.0, 280.0
    positions: list[tuple[float, float]] = []
    single_region_band = module_count == 4 and columns == 1
    for index in range(module_count):
        row, column = divmod(index, columns)
        if single_region_band:
            # Four medium-sized regions read better as a compact serpentine
            # train than as four corner islands with a blank center.
            x_offsets = (0.0, 1.15, 0.35, 1.50)
            x = margin_x + x_offsets[row] * cell_width
            y = margin_y + row * cell_height * 0.90
            positions.append((x, y))
            continue
        row_stagger = (row % 2) * cell_width * 0.22
        column_lift = (column % 2) * cell_height * 0.11
        row_drift = (row % 3 - 1) * cell_height * 0.035
        positions.append(
            (
                margin_x + column * cell_width + row_stagger,
                margin_y + row * cell_height + column_lift + row_drift,
            )
        )
    return positions


def _build_module(
    state: _BuildState,
    *,
    index: int,
    seed: int,
    process_count: int,
    origin: tuple[float, float],
    tag_rng: random.Random,
) -> _Module:
    rng = random.Random(seed)
    layout_rng = random.Random(seed ^ 0x1A90_7E5D)
    architecture = _ARCHITECTURE_NAMES[index % len(_ARCHITECTURE_NAMES)]
    equipment_sequence = _ARCHITECTURE_SEQUENCES[architecture]
    branch_count = (
        2 if process_count < 12 else (4 if process_count >= 22 and rng.random() < 0.35 else 3)
    )
    quotient, remainder = divmod(process_count, branch_count)
    branch_lengths = [quotient + int(branch < remainder) for branch in range(branch_count)]
    if min(branch_lengths) < 5:
        raise ValueError(
            "each experimental module needs at least five process components per branch"
        )

    x_origin, y_origin = origin
    center_y = 650.0
    branch_spacing = layout_rng.randint(170, 225)
    branch_rows = [
        center_y + (branch - (branch_count - 1) / 2.0) * branch_spacing
        for branch in range(branch_count)
    ]
    max_stages = max(branch_lengths)
    stage_x: list[float] = []
    cursor = 345.0
    for _ in range(max_stages):
        # Keep tapped pipe spans long enough to render an arrow with a visible
        # gap from the junction marker at the benchmark raster size.
        cursor += layout_rng.randint(215, 245)
        stage_x.append(cursor)
    module_width = cursor + 270.0
    input_x = 180.0
    output_x = module_width - input_x
    input_id = f"M{index:02d}_IN"
    output_id = f"M{index:02d}_OUT"

    _add_junction(
        state,
        input_id,
        kind="tee",
        x=x_origin + input_x,
        y=y_origin + center_y,
        tag_rng=tag_rng,
    )
    _add_junction(
        state,
        output_id,
        kind="merge",
        x=x_origin + output_x,
        y=y_origin + center_y,
        tag_rng=tag_rng,
    )

    branch_boundaries: list[dict[int, str]] = []
    # Each functional region gets a distinct connectivity motif: separation
    # has one transfer tie, pump distribution has two opposed ties, heat
    # recovery ties at the exchanger side, and the final unit is the most
    # interconnected. These are semantic edges, not decorative lines.
    cross_specs = list(_CROSS_TIE_FRACTIONS[architecture])
    cross_positions: dict[int, set[int]] = {branch: set() for branch in range(branch_count)}
    for source_branch, target_branch, fraction in cross_specs:
        for branch in (source_branch, target_branch):
            length = branch_lengths[branch]
            cross_positions[branch].add(max(2, min(length - 2, round(length * fraction))))

    instrument_vessel: Component | None = None
    instrument_valve: Component | None = None

    for branch, length in enumerate(branch_lengths):
        row_y = branch_rows[branch]
        # Shared stage abscissae keep corresponding cross-ties on the clear
        # inter-equipment centerline; irregular spacing is sampled per stage.
        branch_stage_x = stage_x[:length]
        inlet_junction = f"M{index:02d}_B{branch:02d}_IN"
        outlet_junction = f"M{index:02d}_B{branch:02d}_OUT"
        if abs(row_y - center_y) < 1.0:
            inlet_junction = input_id
            outlet_junction = output_id
        else:
            _add_junction(
                state,
                inlet_junction,
                kind="tee",
                x=x_origin + input_x,
                y=y_origin + row_y,
                tag_rng=tag_rng,
            )
            _add_junction(
                state,
                outlet_junction,
                kind="merge",
                x=x_origin + output_x,
                y=y_origin + row_y,
                tag_rng=tag_rng,
            )
            state.connections.extend(
                (
                    _edge(
                        f"M{index:02d}_FEED_HDR_B{branch:02d}",
                        input_id,
                        inlet_junction,
                        source_junction=True,
                        target_junction=True,
                        service="shared regional feed header",
                    ),
                    _edge(
                        f"M{index:02d}_PRODUCT_HDR_B{branch:02d}",
                        outlet_junction,
                        output_id,
                        source_junction=True,
                        target_junction=True,
                        service="shared regional collection header",
                    ),
                )
            )

        components: list[Component] = []
        vessel_position = max(1, length // 3) if branch == 0 else -1
        valve_position = min(length - 2, (2 * length) // 3) if branch == 0 else -1
        for position in range(length):
            state.equipment_index += 1
            # Match the existing scale-builder's stable EQ#### identifier
            # convention so the experimental profile can reuse its typed
            # equipment/port construction unchanged.
            component_id = f"EQ{state.equipment_index:04d}"
            if branch == 0 and position == vessel_position:
                component_type = ComponentType.VESSEL
            elif branch == 0 and position == valve_position:
                component_type = ComponentType.CONTROL_VALVE
            else:
                component_type = equipment_sequence[position % len(equipment_sequence)]
                if branch != 0 and component_type is ComponentType.CONTROL_VALVE:
                    component_type = ComponentType.VALVE
            item = _equipment(
                state.equipment_index,
                component_type,
                tag=_random_tag(tag_rng, component_type.value[:2].upper(), state.used_tags),
                measured=branch == 0 and position == vessel_position,
                controlled=branch == 0 and position == valve_position,
                flow_direction=1,
            )
            # _equipment uses the same monotone identifier stream. Keep this
            # assertion close to construction so a future helper change fails
            # loudly instead of creating a tag/port mismatch.
            if item.id != component_id:
                raise RuntimeError("equipment helper generated an unexpected component ID")
            state.components.append(item)
            components.append(item)
            state.hints[item.id] = [x_origin + branch_stage_x[position], y_origin + row_y]
            if branch == 0 and position == vessel_position:
                instrument_vessel = item
            if branch == 0 and position == valve_position:
                instrument_valve = item
        boundaries: dict[int, str] = {0: inlet_junction, length: outlet_junction}
        for boundary_index in sorted(cross_positions[branch]):
            tap_id = f"M{index:02d}_B{branch:02d}_X{boundary_index:02d}"
            _add_junction(
                state,
                tap_id,
                kind="tee",
                x=x_origin
                + (branch_stage_x[boundary_index - 1] + branch_stage_x[boundary_index]) / 2.0,
                y=y_origin + row_y,
                tag_rng=tag_rng,
            )
            boundaries[boundary_index] = tap_id
        if branch == branch_count - 1 and architecture in _BYPASS_ARCHITECTURES:
            for boundary_index, role in ((1, "BYPASS_TEE"), (length - 1, "BYPASS_MERGE")):
                tap_id = f"M{index:02d}_B{branch:02d}_{role}"
                _add_junction(
                    state,
                    tap_id,
                    kind="tee" if "TEE" in role else "merge",
                    x=x_origin + branch_stage_x[boundary_index - 1] + 82.0,
                    y=y_origin + row_y,
                    tag_rng=tag_rng,
                )
                boundaries[boundary_index] = tap_id
        branch_boundaries.append(boundaries)

        state.connections.append(
            _edge(
                f"M{index:02d}_B{branch:02d}_P00",
                inlet_junction,
                components[0].id,
                source_junction=True,
                target_junction=False,
                service="regional process branch",
            )
        )
        for position in range(1, length):
            source_component = components[position - 1]
            target_component = components[position]
            tap = boundaries.get(position)
            if tap is None:
                state.connections.append(
                    _edge(
                        f"M{index:02d}_B{branch:02d}_P{position:02d}",
                        source_component.id,
                        target_component.id,
                        source_junction=False,
                        target_junction=False,
                        service="regional process branch",
                    )
                )
            else:
                state.connections.extend(
                    (
                        _edge(
                            f"M{index:02d}_B{branch:02d}_P{position:02d}A",
                            source_component.id,
                            tap,
                            source_junction=False,
                            target_junction=True,
                            service="tapped process segment",
                        ),
                        _edge(
                            f"M{index:02d}_B{branch:02d}_P{position:02d}B",
                            tap,
                            target_component.id,
                            source_junction=True,
                            target_junction=False,
                            service="tapped process segment",
                        ),
                    )
                )
        state.connections.append(
            _edge(
                f"M{index:02d}_B{branch:02d}_P{length:02d}",
                components[-1].id,
                outlet_junction,
                source_junction=False,
                target_junction=True,
                service="regional process branch",
            )
        )

        if branch == branch_count - 1 and architecture in _BYPASS_ARCHITECTURES:
            start_id = boundaries[1]
            end_id = boundaries[length - 1]
            bypass_id = f"M{index:02d}_B{branch:02d}_BYPASS"
            state.connections.append(
                _edge(
                    bypass_id,
                    start_id,
                    end_id,
                    source_junction=True,
                    target_junction=True,
                    service="declared regional process bypass",
                )
            )
            bypass_y = y_origin + row_y + 86.0
            state.waypoints[bypass_id] = [
                [x_origin + branch_stage_x[0] + 82.0, bypass_y],
                [x_origin + branch_stage_x[length - 2] + 82.0, bypass_y],
            ]

    # Add orthogonal cross-ties in reserved inter-stage gaps. Their endpoints
    # are explicit junctions, so a geometric crossing elsewhere stays a
    # non-connection under the graph contract.
    for tie_index, (source_branch, target_branch, fraction) in enumerate(cross_specs):
        source_position = max(
            2,
            min(branch_lengths[source_branch] - 2, round(branch_lengths[source_branch] * fraction)),
        )
        target_position = max(
            2,
            min(branch_lengths[target_branch] - 2, round(branch_lengths[target_branch] * fraction)),
        )
        source_id = branch_boundaries[source_branch][source_position]
        target_id = branch_boundaries[target_branch][target_position]
        source_x = state.hints[source_id][0]
        target_x = state.hints[target_id][0]
        lane_x = (source_x + target_x) / 2.0
        source_y = state.hints[source_id][1]
        target_y = state.hints[target_id][1]
        edge_id = f"M{index:02d}_CROSS_{tie_index:02d}"
        state.connections.append(
            _edge(
                edge_id,
                source_id,
                target_id,
                source_junction=True,
                target_junction=True,
                service="inter-branch process cross-tie",
            )
        )
        state.waypoints[edge_id] = [[lane_x, source_y], [lane_x, target_y]]

    if instrument_vessel is None or instrument_valve is None:
        raise RuntimeError("instrumented module lost its designated vessel or control valve")
    transmitter_id = f"PT{index + 1:03d}"
    controller_id = f"PIC{index + 1:03d}"
    vessel_x, vessel_y = state.hints[instrument_vessel.id]
    valve_x, _ = state.hints[instrument_valve.id]
    instrument_y = vessel_y - 126.0
    transmitter = Component(
        id=transmitter_id,
        type=ComponentType.PRESSURE_TRANSMITTER,
        tag=_random_tag(tag_rng, "PT", state.used_tags),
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
        tag=_random_tag(tag_rng, "PIC", state.used_tags),
        ports=(
            _port(controller_id, "in", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "left"),
            _port(controller_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "bottom"),
        ),
        role="indicating controller",
        width=70,
        height=44,
    )
    state.components.extend((transmitter, controller))
    state.hints[transmitter_id] = [vessel_x, instrument_y]
    state.hints[controller_id] = [valve_x, instrument_y]
    state.connections.extend(
        (
            Connection(
                id=f"M{index:02d}_MEASUREMENT",
                kind=EdgeKind.MEASUREMENT_LINK,
                source=Endpoint(kind="port", id=f"{instrument_vessel.id}.meas"),
                target=Endpoint(kind="port", id=f"{transmitter_id}.meas"),
                design_direction=False,
                service="measurement association",
            ),
            Connection(
                id=f"M{index:02d}_SIGNAL_A",
                kind=EdgeKind.CONTROL_SIGNAL,
                source=Endpoint(kind="port", id=f"{transmitter_id}.out"),
                target=Endpoint(kind="port", id=f"{controller_id}.in"),
                service="measurement signal",
            ),
            Connection(
                id=f"M{index:02d}_SIGNAL_B",
                kind=EdgeKind.CONTROL_SIGNAL,
                source=Endpoint(kind="port", id=f"{controller_id}.out"),
                target=Endpoint(kind="port", id=f"{instrument_valve.id}.signal"),
                service="control signal",
            ),
        )
    )
    state.instrument_chains.append(
        {
            "module_index": index,
            "vessel_id": instrument_vessel.id,
            "transmitter_id": transmitter_id,
            "controller_id": controller_id,
            "control_valve_id": instrument_valve.id,
        }
    )

    return _Module(
        index=index,
        architecture=architecture,
        input_junction=input_id,
        output_junction=output_id,
        recycle_junction=branch_boundaries[-1][branch_lengths[-1]],
        origin=origin,
        width=module_width,
        center_y=y_origin + center_y,
        branch_rows=[y_origin + row_y for row_y in branch_rows],
        branch_outlets=[branch_boundaries[i][branch_lengths[i]] for i in range(branch_count)],
        branch_lengths=branch_lengths,
    )


def build_irregular_industrial_network(
    seed: int,
    *,
    target_symbols: int,
    layout_style: Literal["regions", "dense_hybrid"] = "regions",
    topology_style: Literal["regional", "dense_hybrid"] = "regional",
) -> DiagramGraph:
    """Build one deterministic experimental network with an exact symbol count.

    Supported sample sizes are 50, 100, 150, 200, and 250 visible semantic
    components. The profile uses small parallel process regions with explicit
    shared headers, cross-ties, bypasses and a declared synthetic return path.
    It is a visual benchmark schematic, not a plant design.
    """
    if target_symbols not in {50, 100, 150, 200, 250}:
        raise ValueError("target_symbols must be one of 50, 100, 150, 200, or 250")

    # Keep the number of process regions proportional to the drawing scale.
    # A 50-symbol sheet should read as one connected process unit; repeating a
    # small motif every 25 symbols made larger samples look like tiled rows.
    module_count = 4 if target_symbols == 50 else target_symbols // 25
    module_process_sizes = _module_sizes(target_symbols, module_count)
    if layout_style not in {"regions", "dense_hybrid"}:
        raise ValueError("layout_style must be 'regions' or 'dense_hybrid'")
    if topology_style not in {"regional", "dense_hybrid"}:
        raise ValueError("topology_style must be 'regional' or 'dense_hybrid'")
    columns = (
        1
        if layout_style == "regions" and module_count == 4
        else min(4, max(2, ceil(sqrt(module_count))))
    )
    columns = min(columns, module_count)
    rows = (module_count + columns - 1) // columns
    # Size regions from the longest authored branch. The previous fixed
    # 1,500-unit row pitch left large empty bands between short modules.
    longest_branch = max(module_process_sizes)
    estimated_branch_count = 2 if longest_branch < 12 else 3
    estimated_stage_count = ceil(longest_branch / estimated_branch_count)
    cell_width = max(1850.0, 700.0 + estimated_stage_count * 240.0)
    cell_height = (
        max(660.0, 400.0 + (estimated_branch_count - 1) * 220.0)
        if layout_style == "dense_hybrid"
        else max(700.0, 400.0 + (estimated_branch_count - 1) * 230.0)
    )
    origins = _module_positions(
        module_count, columns=columns, cell_width=cell_width, cell_height=cell_height
    )

    state = _BuildState()
    layout_rng = random.Random(seed ^ 0x5EED_51A7)
    tag_rng = random.Random(seed ^ 0xA11C_E202)
    modules: list[_Module] = []
    for index, (origin, process_count) in enumerate(
        zip(origins, module_process_sizes, strict=True)
    ):
        jittered_origin = (
            origin[0] + layout_rng.randint(-48, 48),
            origin[1] + layout_rng.randint(-48, 48),
        )
        modules.append(
            _build_module(
                state,
                index=index,
                seed=seed + 1009 * (index + 1),
                process_count=process_count,
                origin=jittered_origin,
                tag_rng=tag_rng,
            )
        )

    # Connect the regional process modules along a main route. Side-exit hints
    # keep the shared feed/product headers from being traversed as ordinary
    # routing corridors between modules.
    topology_edges: list[dict[str, int | str]] = []
    region_transition_ids: set[str] = set()
    for source, target in pairwise(modules):
        connection_id = f"REGION_MAIN_{source.index:02d}_{target.index:02d}"
        state.connections.append(
            _edge(
                connection_id,
                source.output_junction,
                target.input_junction,
                source_junction=True,
                target_junction=True,
                service="inter-region process connection",
            )
        )
        # Junctions do not have a fixed port direction. Choose explicit
        # approach corridors so a region-to-region edge leaves a shared
        # header sideways instead of running through a neighboring branch
        # junction on the same header. This is particularly important when
        # modules sit beside or above one another in the dense hybrid layout.
        source_x, source_y = state.hints[source.output_junction]
        target_x, target_y = state.hints[target.input_junction]
        clearance = 112.0
        if target_x > source_x:
            lane_x = (source_x + target_x) / 2.0
            state.waypoints[connection_id] = [
                [source_x + clearance, source_y],
                [lane_x, source_y],
                [lane_x, target_y],
                [target_x - clearance, target_y],
            ]
        else:
            lane_y = (source_y + target_y) / 2.0
            outer_x = max(source_x, target_x) + clearance * 2
            state.waypoints[connection_id] = [
                [source_x + clearance, source_y],
                [outer_x, source_y],
                [outer_x, lane_y],
                [target_x - clearance, lane_y],
                [target_x - clearance, target_y],
            ]
        source_row = source.index // columns
        target_row = target.index // columns
        if source_row == target_row:
            topology_edges.append({"source": source.index, "target": target.index, "kind": "main"})
        else:
            topology_edges.append(
                {"source": source.index, "target": target.index, "kind": "row_transition"}
            )
            region_transition_ids.add(connection_id)

    # The dense hybrid adds two long-range transfers across the regional
    # matrix. They create real alternate process routes through the open
    # center. Any geometric crossing stays a non-junction and is explicitly
    # marked by the renderer's crossing reconciliation pass.
    if topology_style == "dense_hybrid" and module_count >= 4:
        for source_index, target_index in ((0, 2), (1, 3)):
            source = modules[source_index]
            target = modules[target_index]
            connection_id = f"REGION_SKIP_{source_index:02d}_{target_index:02d}"
            state.connections.append(
                _edge(
                    connection_id,
                    source.output_junction,
                    target.input_junction,
                    source_junction=True,
                    target_junction=True,
                    service="inter-region transfer bypass",
                )
            )
            source_x, source_y = state.hints[source.output_junction]
            target_x, target_y = state.hints[target.input_junction]
            lane_y = (source_y + target_y) / 2.0
            if target_x > source_x:
                lane_x = (source_x + target_x) / 2.0
                state.waypoints[connection_id] = [
                    [source_x + 112.0, source_y],
                    [lane_x, source_y],
                    [lane_x, lane_y],
                    [target_x - 112.0, lane_y],
                    [target_x - 112.0, target_y],
                ]
            else:
                outer_x = max(source_x, target_x) + 224.0
                state.waypoints[connection_id] = [
                    [source_x + 112.0, source_y],
                    [outer_x, source_y],
                    [outer_x, lane_y],
                    [target_x - 112.0, lane_y],
                    [target_x - 112.0, target_y],
                ]
            topology_edges.append(
                {"source": source_index, "target": target_index, "kind": "regional_skip"}
            )

    # Add a regional skip route in each full row. It bypasses intermediate
    # modules while remaining in a separate labeled orthogonal routing lane.
    skip_count = 0
    for row in range(rows):
        row_modules = [module for module in modules if module.index // columns == row]
        if len(row_modules) < 3:
            continue
        source, target = row_modules[0], row_modules[-1]
        connection_id = f"REGION_BYPASS_{source.index:02d}_{target.index:02d}"
        state.connections.append(
            _edge(
                connection_id,
                source.output_junction,
                target.input_junction,
                source_junction=True,
                target_junction=True,
                service="regional transfer bypass",
            )
        )
        lane_y = source.origin[1] + 112.0 + 56.0 * skip_count
        source_x = state.hints[source.output_junction][0]
        target_x = state.hints[target.input_junction][0]
        state.waypoints[connection_id] = [
            [source_x + 78.0, source.center_y],
            [source_x + 78.0, lane_y],
            [target_x - 78.0, lane_y],
            [target_x - 78.0, target.center_y],
        ]
        topology_edges.append(
            {"source": source.index, "target": target.index, "kind": "regional_bypass"}
        )
        skip_count += 1

    canvas_width = int(max(origin[0] for origin in origins) + cell_width + 300)
    canvas_height = int(max(origin[1] for origin in origins) + cell_height + 280)
    first_module = modules[0]
    last_module = modules[-1]
    feed_x, feed_y = 150.0, first_module.center_y
    feed_id = "J_GLOBAL_FEED"
    _add_junction(state, feed_id, kind="tee", x=feed_x, y=feed_y, tag_rng=tag_rng)
    state.connections.extend(
        (
            _edge(
                "GLOBAL_FEED_TO_REGION",
                feed_id,
                first_module.input_junction,
                source_junction=True,
                target_junction=True,
                service="feed to first process region",
            ),
            _edge(
                "GLOBAL_PRODUCT",
                last_module.output_junction,
                "OUTLET",
                source_junction=True,
                target_junction=False,
                service="product boundary connection",
            ),
        )
    )

    inlet = _boundary("INLET", _random_tag(tag_rng, "IN", state.used_tags), inlet=True)
    outlet = _boundary("OUTLET", _random_tag(tag_rng, "OUT", state.used_tags), inlet=False)
    state.components.extend((inlet, outlet))
    state.hints["INLET"] = [55.0, feed_y]
    outlet_y = last_module.center_y
    outlet_x = min(canvas_width - 100.0, origins[-1][0] + last_module.width + 160.0)
    state.hints["OUTLET"] = [outlet_x, outlet_y]
    state.connections.append(
        _edge(
            "GLOBAL_INLET",
            "INLET",
            feed_id,
            source_junction=False,
            target_junction=True,
            service="feed boundary connection",
        )
    )

    # A single visible perimeter return gives the sample a directed cycle for
    # structural reasoning. It is explicitly a schematic motif, not an
    # operating-flow assertion.
    return_id = f"REGION_RETURN_{last_module.index:02d}_00"
    return_source = last_module.recycle_junction
    state.connections.append(
        _edge(
            return_id,
            return_source,
            feed_id,
            source_junction=True,
            target_junction=True,
            service="declared synthetic regional return path",
        )
    )
    return_y = canvas_height - 120.0
    state.waypoints[return_id] = [
        [300.0, return_y],
        [200.0, return_y],
        [200.0, feed_y],
    ]
    topology_edges.append({"source": last_module.index, "target": 0, "kind": "return_cycle"})

    # Degree-sensitive junction labels keep the visible tee/merge convention
    # coherent where a region receives or emits multiple inter-region routes.
    incoming: dict[str, int] = {}
    outgoing: dict[str, int] = {}
    for connection in state.connections:
        if connection.kind is not EdgeKind.PROCESS_PIPE:
            continue
        if connection.source.kind == "junction":
            outgoing[connection.source.id] = outgoing.get(connection.source.id, 0) + 1
        if connection.target.kind == "junction":
            incoming[connection.target.id] = incoming.get(connection.target.id, 0) + 1
    state.junctions = [
        junction.model_copy(
            update={
                "kind": "tee"
                if outgoing.get(junction.id, 0) > incoming.get(junction.id, 0)
                else "merge"
            }
        )
        for junction in state.junctions
    ]

    # Give every process edge a deterministic route hint. The layout engine
    # validates each hint against equipment boxes, existing routes and
    # junctions; if a hint conflicts, it falls back to bounded obstacle-aware
    # candidate routing.
    component_map = {component.id: component for component in state.components}
    for connection in state.connections:
        if (
            connection.kind is not EdgeKind.PROCESS_PIPE
            or connection.id in state.waypoints
            or connection.id in region_transition_ids
        ):
            continue
        source_x, source_y = _route_point(
            connection.source, components=component_map, hints=state.hints
        )
        target_x, target_y = _route_point(
            connection.target, components=component_map, hints=state.hints
        )
        lane_x = (source_x + target_x) / 2.0
        if abs(source_y - target_y) < 1.0:
            state.waypoints[connection.id] = [[lane_x, source_y]]
        elif abs(source_x - target_x) < 1.0:
            state.waypoints[connection.id] = [[source_x, (source_y + target_y) / 2.0]]
        else:
            state.waypoints[connection.id] = [[lane_x, source_y], [lane_x, target_y]]

    metadata: dict[str, object] = {
        "grammar_profile": "industrial_mesh_experiment_v2",
        "topology_style": topology_style,
        "layout_engine": (
            "dense_hybrid_mesh_v2"
            if layout_style == "dense_hybrid"
            else "staggered_regional_mesh_v2"
        ),
        "layout_hints": state.hints,
        "route_waypoints": state.waypoints,
        "crossing_ids": [],
        "intended_crossing_count": 0,
        "requested_component_count": target_symbols,
        "achieved_component_count": len(state.components),
        "module_count": module_count,
        "module_architectures": [module.architecture for module in modules],
        "module_branch_counts": [len(module.branch_rows) for module in modules],
        "module_branch_lengths": [module.branch_lengths for module in modules],
        "module_grid": {
            "columns": columns,
            "rows": rows,
            "cell_width": cell_width,
            "cell_height": cell_height,
            "placement": (
                "staggered_regions_v2" if layout_style == "regions" else "dense_hybrid_v2"
            ),
        },
        "placement_method": (
            "seeded staggered regional packing with authored local port-aware routes"
            if layout_style == "regions"
            else "seeded compact dense-hybrid v2 packing with spaced arrow-bearing pipe spans"
        ),
        "module_connectivity": topology_edges,
        "region_transition_edges": sorted(region_transition_ids),
        "instrumentation_chains": state.instrument_chains,
        "synthetic_scope": "regional connectivity motif for visual benchmark experiments",
        "canvas_width_hint": canvas_width,
        "canvas_height_hint": canvas_height,
    }
    graph = DiagramGraph(
        id=f"industrial-mesh-{seed:06d}-{target_symbols}",
        pattern_id=PatternId.INDUSTRIAL_MESH_EXPERIMENT_V1,
        schema_version="2.0",
        components=tuple(state.components),
        junctions=tuple(state.junctions),
        connections=tuple(state.connections),
        assumptions=(
            "Synthetic engineering-inspired network; not an operational plant design.",
            "Regional process paths, bypasses, cross-ties, and the declared return are visual graph constructs.",
            "The return path is not a claim about actual operating flow or process safety.",
            "Measurement and control signals are separate typed relationships and are not process routes.",
        ),
        profile=DRAWING_PROFILE,
        legend_version=SYMBOL_LEGEND_VERSION,
        metadata=metadata,
    ).with_computed_occupancy()
    if len(graph.components) != target_symbols:
        raise RuntimeError(
            f"builder produced {len(graph.components)} symbols for requested {target_symbols}"
        )
    return graph
