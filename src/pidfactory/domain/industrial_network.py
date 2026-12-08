"""Seeded process networks composed from heterogeneous branched regions."""

from __future__ import annotations

import random
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal, cast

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
from pidfactory.layout.industrial_floorplan import compact_region_floorplan

IndustrialArchitecture = Literal[
    "separation_recovery",
    "pump_distribution",
    "heat_recovery",
    "interconnected_regions",
]

_EQUIPMENT_POOLS: dict[IndustrialArchitecture, tuple[ComponentType, ...]] = {
    "separation_recovery": (
        ComponentType.COLUMN,
        ComponentType.VESSEL,
        ComponentType.EXCHANGER,
        ComponentType.PUMP,
        ComponentType.VALVE,
    ),
    "pump_distribution": (
        ComponentType.PUMP,
        ComponentType.PUMP,
        ComponentType.VESSEL,
        ComponentType.EXCHANGER,
        ComponentType.VALVE,
    ),
    "heat_recovery": (
        ComponentType.EXCHANGER,
        ComponentType.EXCHANGER,
        ComponentType.VESSEL,
        ComponentType.PUMP,
        ComponentType.VALVE,
    ),
    "interconnected_regions": (
        ComponentType.COLUMN,
        ComponentType.EXCHANGER,
        ComponentType.VESSEL,
        ComponentType.PUMP,
        ComponentType.VALVE,
    ),
}


@dataclass(frozen=True)
class _BranchPlan:
    region: int
    branch: int
    equipment_count: int
    instrument_count: int

    @property
    def instrumented(self) -> bool:
        return self.instrument_count > 0


def _instrument_count(target_components: int) -> int:
    if target_components <= 32:
        return 2
    if target_components <= 70:
        return 5
    if target_components <= 120:
        return 10
    return 16


def _region_count(target_components: int) -> int:
    if target_components <= 32:
        return 4
    if target_components <= 70:
        return 4
    if target_components <= 120:
        return 6
    return 8


def _branch_counts(
    rng: random.Random,
    architecture: IndustrialArchitecture,
    regions: int,
    instrument_count: int,
    process_equipment_count: int,
    require_bypass: bool,
) -> tuple[int, ...]:
    """Choose a small branch grammar independently of instrument-chain count.

    The earlier algorithm assigned one complete process lane to every
    instrument chain.  This made larger drawings look like parallel lines with
    more symbols.  Here, chains can share a longer regional process train; most
    regions remain serial, and only selected regions become branch modules.
    """
    if regions < 2:
        raise ValueError("the regional grammar needs at least two stages")
    counts = [1] * regions
    counts[0] = 3 if architecture == "pump_distribution" else 2
    if architecture == "interconnected_regions" and regions > 1:
        counts[1] = 2  # adjacent non-instrumented branches can form the mesh

    instrument_branches = min(instrument_count, regions)
    mesh_reserve = 2 if architecture == "interconnected_regions" else 0
    extra_branch = 1 if require_bypass else 0
    target_total = max(sum(counts), instrument_branches + mesh_reserve + extra_branch)
    optional_capacity = min(regions // 2, sum(4 - count for count in counts))
    if optional_capacity > 0:
        target_total += rng.randint(0, optional_capacity)
    while sum(counts) < target_total:
        candidates = [index for index, count in enumerate(counts) if count < 4]
        if not candidates:
            raise ValueError("target scale cannot support the regional branch grammar")
        # Prefer spreading new branches across regions, but preserve seeded
        # alternatives when several regions currently have the same count.
        smallest = min(counts[index] for index in candidates)
        eligible = [index for index in candidates if counts[index] == smallest]
        counts[rng.choice(eligible)] += 1

    if target_total > process_equipment_count - 2 * instrument_count:
        raise ValueError("target scale cannot support the requested instruments and branches")
    return tuple(counts)


def _allocate_branch_plans(
    *,
    regions: int,
    branch_counts: tuple[int, ...],
    process_equipment_count: int,
    instrument_count: int,
    require_bypass: bool,
    require_mesh: bool,
    rng: random.Random,
) -> list[_BranchPlan]:
    branches = [
        (region, branch) for region, count in enumerate(branch_counts) for branch in range(count)
    ]
    first_region = [(0, branch) for branch in range(branch_counts[0])]
    instrument_branch_count = min(instrument_count, regions)
    instrumented_branches = set(rng.sample(first_region, k=min(2, len(first_region))))
    mesh_pair: tuple[tuple[int, int], tuple[int, int]] | None = None
    if require_mesh:
        mesh_candidates = [
            ((region, branch), (region, branch + 1))
            for region in range(1, regions)
            for branch in range(branch_counts[region] - 1)
        ]
        if mesh_candidates:
            mesh_pair = rng.choice(mesh_candidates)
    reserved_for_mesh = set(mesh_pair or ())
    additional = [
        item
        for item in branches
        if item not in instrumented_branches and item not in reserved_for_mesh
    ]
    rng.shuffle(additional)
    additional_needed = instrument_branch_count - len(instrumented_branches)
    if len(additional) < additional_needed:
        raise ValueError("not enough distinct branches for the instrumentation assignment")
    instrumented_branches.update(additional[:additional_needed])

    chain_counts = {key: int(key in instrumented_branches) for key in branches}
    for _ in range(instrument_count - sum(chain_counts.values())):
        eligible = [key for key in instrumented_branches if chain_counts[key] < 3]
        if not eligible:
            raise ValueError("requested instrument density exceeds branch capacity")
        minimum_count = min(chain_counts[key] for key in eligible)
        candidates = [key for key in eligible if chain_counts[key] == minimum_count]
        chain_counts[rng.choice(candidates)] += 1

    minimum_by_key = {key: max(1, 4 * chain_counts[key]) for key in branches}
    if mesh_pair is not None:
        for key in mesh_pair:
            minimum_by_key[key] = max(minimum_by_key[key], 2)
    if require_bypass:
        bypass_candidates = [
            key
            for key in branches
            if key not in instrumented_branches and key[1] in {0, branch_counts[key[0]] - 1}
        ]
        if not bypass_candidates:
            raise ValueError("requested bypass has no eligible non-instrumented branch")
        required_bypass = rng.choice(bypass_candidates)
        minimum_by_key[required_bypass] = 4
    minimums = [minimum_by_key[key] for key in branches]
    remaining = process_equipment_count - sum(minimums)
    if remaining < 0:
        raise ValueError("target scale is too small for the requested regions and instruments")
    lengths = minimums[:]
    while remaining:
        eligible_indices = [index for index, value in enumerate(lengths) if value < 24]
        if not eligible_indices:
            raise ValueError("target scale exceeds the supported per-branch path length")
        weights = [1.0 / (1.0 + lengths[index] * 0.35) for index in eligible_indices]
        selected = rng.choices(eligible_indices, weights=weights, k=1)[0]
        lengths[selected] += 1
        remaining -= 1

    return [
        _BranchPlan(
            region=region,
            branch=branch,
            equipment_count=length,
            instrument_count=chain_counts[(region, branch)],
        )
        for (region, branch), length in zip(branches, lengths, strict=True)
    ]


def _boundary(
    component_id: str,
    tag: str,
    *,
    inlet: bool,
    side: Literal["left", "right"],
) -> Component:
    return Component(
        id=component_id,
        type=ComponentType.INLET if inlet else ComponentType.OUTLET,
        tag=tag,
        ports=(
            _port(
                component_id,
                "out" if inlet else "in",
                PortRole.PROCESS_OUT if inlet else PortRole.PROCESS_IN,
                PortMedium.PROCESS,
                side,
                "process",
            ),
        ),
        role="feed boundary" if inlet else "product boundary",
        width=72,
        height=44,
    )


def _connection(
    connection_id: str,
    source_id: str,
    target_id: str,
    *,
    source_is_junction: bool,
    target_is_junction: bool,
    service: str,
) -> Connection:
    source = Endpoint(
        kind="junction" if source_is_junction else "port",
        id=source_id if source_is_junction else f"{source_id}.out",
    )
    target = Endpoint(
        kind="junction" if target_is_junction else "port",
        id=target_id if target_is_junction else f"{target_id}.in",
    )
    return Connection(
        id=connection_id,
        kind=EdgeKind.PROCESS_PIPE,
        source=source,
        target=target,
        service=service,
    )


def build_industrial_region_network_v4(
    seed: int,
    *,
    target_components: int,
    architecture: IndustrialArchitecture,
    layout_profile: Literal["legacy", "compact_v1"] = "legacy",
) -> DiagramGraph:
    """Compose branching process regions, bypasses and instrumented branches.

    ``target_components`` counts visible semantic components, including the
    source/product boundary and instrument symbols. Junctions are counted
    separately. Regions are floorplanned in a serpentine arrangement; process
    topology is a sequence of branch/merge subnetworks rather than parallel
    full-sheet trains.
    """
    if layout_profile not in {"legacy", "compact_v1"}:
        raise ValueError("layout_profile must be legacy or compact_v1")
    if not 25 <= target_components <= 160:
        raise ValueError("target_components must be between 25 and 160")

    rng = random.Random(seed)
    tag_rng = random.Random(seed ^ 0x1A7E_2026)
    used_tags: set[str] = set()
    regions = _region_count(target_components)
    if architecture == "interconnected_regions":
        regions = max(regions, 3)
    instrument_count = _instrument_count(target_components)
    side_draw_regions: tuple[int, ...]
    if architecture == "separation_recovery":
        side_draw_regions = (0,)
    elif architecture == "pump_distribution":
        side_draw_regions = tuple(sorted({max(0, regions // 2 - 1), regions - 2}))
    elif architecture == "heat_recovery":
        side_draw_regions = (max(0, regions - 2),)
    else:
        side_draw_regions = ()
    process_equipment_count = target_components - 2 - len(side_draw_regions) - 2 * instrument_count
    requires_bypass = architecture in {"separation_recovery", "heat_recovery"}
    requires_mesh = architecture == "interconnected_regions"
    branch_counts = _branch_counts(
        rng,
        architecture,
        regions,
        instrument_count,
        process_equipment_count,
        requires_bypass,
    )
    branch_plans = _allocate_branch_plans(
        regions=regions,
        branch_counts=branch_counts,
        process_equipment_count=process_equipment_count,
        instrument_count=instrument_count,
        require_bypass=requires_bypass,
        require_mesh=requires_mesh,
        rng=rng,
    )
    plan_map = {(plan.region, plan.branch): plan for plan in branch_plans}
    max_path_length = max(plan.equipment_count for plan in branch_plans)
    cell_width = float(500 + max_path_length * 160)
    # Two-column serpentine floorplanning keeps the process compact and makes
    # adjacent functional regions read as a connected drawing rather than a
    # single row of full-sheet trains.
    columns = 2
    row_count = (regions + columns - 1) // columns
    row_height = 950.0
    first_center_y = 700.0
    cell_left_margin = 350.0
    split_x_offset = 180.0
    process_first_x_offset = 310.0
    merge_x_offset = 310.0 + max_path_length * 160.0
    branch_spacing = 240.0
    region_lengths = tuple(
        max(plan.equipment_count for plan in branch_plans if plan.region == region)
        for region in range(regions)
    )
    floorplan = (
        compact_region_floorplan(
            region_lengths,
            branch_counts,
            tuple(
                max(plan.instrument_count for plan in branch_plans if plan.region == region)
                for region in range(regions)
            ),
        )
        if layout_profile == "compact_v1"
        else None
    )

    components: list[Component] = []
    junctions: list[Junction] = []
    connections: list[Connection] = []
    hints: dict[str, list[float]] = {}
    route_waypoints: dict[str, list[list[float]]] = {}
    instrument_chains: list[dict[str, object]] = []
    region_records: list[dict[str, object]] = []
    component_index = 1000

    def add_junction(identifier: str, *, kind: Literal["tee", "merge"], x: float, y: float) -> None:
        junctions.append(
            Junction(id=identifier, tag=_random_tag(tag_rng, "J", used_tags), kind=kind)
        )
        hints[identifier] = [x, y]

    def add_process_edge(
        identifier: str,
        source_id: str,
        target_id: str,
        *,
        source_junction: bool,
        target_junction: bool,
        service: str,
    ) -> None:
        connections.append(
            _connection(
                identifier,
                source_id,
                target_id,
                source_is_junction=source_junction,
                target_is_junction=target_junction,
                service=service,
            )
        )

    branch_components: dict[tuple[int, int], list[str]] = {}
    branch_input_junctions: dict[tuple[int, int], str] = {}
    branch_output_junctions: dict[tuple[int, int], str] = {}
    region_inputs: list[str] = []
    region_outputs: list[str] = []
    region_directions: list[int] = []
    row_centers: list[float] = []
    cell_bases: list[float] = []

    eligible_bypasses = [
        plan
        for plan in branch_plans
        if plan.equipment_count >= 4
        and not plan.instrumented
        and plan.branch in {0, branch_counts[plan.region] - 1}
    ]
    rng.shuffle(eligible_bypasses)
    desired_bypass_count = (
        min(max(1, regions // 3), len(eligible_bypasses))
        if architecture == "separation_recovery"
        else min(max(1, regions // 2), len(eligible_bypasses))
        if architecture == "heat_recovery"
        else 0
    )
    bypass_specs: list[tuple[int, int, int, int]] = []
    for plan in eligible_bypasses[:desired_bypass_count]:
        span = min(3, max(2, plan.equipment_count // 4))
        start = rng.randrange(plan.equipment_count - span + 1)
        bypass_specs.append((plan.region, plan.branch, start, start + span - 1))
    bypass_map = {(region, branch): (start, end) for region, branch, start, end in bypass_specs}

    for region in range(regions):
        row = region // columns
        within_row = region % columns
        direction = 1 if row % 2 == 0 else -1
        column = within_row if direction == 1 else columns - 1 - within_row
        if floorplan is not None:
            cell_width = floorplan.column_widths[column]
            merge_x_offset = 310.0 + region_lengths[region] * 160.0
        cell_left = cell_left_margin + (
            sum(floorplan.column_widths[:column]) if floorplan is not None else column * cell_width
        )
        center_y = (
            floorplan.row_centers[row]
            if floorplan is not None
            else first_center_y + row * row_height
        )
        input_id = f"R{region:02d}_IN"
        output_id = f"R{region:02d}_OUT"
        input_x = cell_left + (100.0 if direction == 1 else cell_width - 100.0)
        output_x = cell_left + (cell_width - 100.0 if direction == 1 else 100.0)
        add_junction(input_id, kind="tee", x=input_x, y=center_y)
        add_junction(output_id, kind="merge", x=output_x, y=center_y)
        region_inputs.append(input_id)
        region_outputs.append(output_id)
        region_directions.append(direction)
        row_centers.append(center_y)
        cell_bases.append(cell_left)

        count = branch_counts[region]
        offsets = [(index - (count - 1) / 2.0) * branch_spacing for index in range(count)]
        branch_ys = [center_y + offset for offset in offsets]
        split_center_id = f"R{region:02d}_S0" if count % 2 == 0 else f"R{region:02d}_SB{count // 2}"
        merge_center_id = f"R{region:02d}_M0" if count % 2 == 0 else f"R{region:02d}_MB{count // 2}"
        split_center_x = cell_left + (
            split_x_offset if direction == 1 else cell_width - split_x_offset
        )
        merge_center_x = cell_left + (
            merge_x_offset if direction == 1 else cell_width - merge_x_offset
        )
        add_junction(split_center_id, kind="tee", x=split_center_x, y=center_y)
        add_junction(merge_center_id, kind="merge", x=merge_center_x, y=center_y)
        add_process_edge(
            f"R{region:02d}_FEED",
            input_id,
            split_center_id,
            source_junction=True,
            target_junction=True,
            service="region feed header",
        )

        split_nodes: list[str] = []
        merge_nodes: list[str] = []
        for branch in range(count):
            split_id = f"R{region:02d}_SB{branch}"
            merge_id = f"R{region:02d}_MB{branch}"
            split_nodes.append(split_id)
            merge_nodes.append(merge_id)
            if count % 2 == 1 and branch == count // 2:
                split_id = split_center_id
                merge_id = merge_center_id
                split_nodes[-1] = split_id
                merge_nodes[-1] = merge_id
            else:
                split_x = cell_left + (
                    split_x_offset if direction == 1 else cell_width - split_x_offset
                )
                merge_x = cell_left + (
                    merge_x_offset if direction == 1 else cell_width - merge_x_offset
                )
                add_junction(split_id, kind="tee", x=split_x, y=branch_ys[branch])
                add_junction(merge_id, kind="merge", x=merge_x, y=branch_ys[branch])
            branch_input_junctions[(region, branch)] = split_id
            branch_output_junctions[(region, branch)] = merge_id

        if count % 2 == 0:
            middle_upper = count // 2 - 1
            middle_lower = count // 2
            for branch in range(middle_upper, -1, -1):
                source_id = split_center_id if branch == middle_upper else split_nodes[branch + 1]
                add_process_edge(
                    f"R{region:02d}_FS{branch:02d}",
                    source_id,
                    split_nodes[branch],
                    source_junction=True,
                    target_junction=True,
                    service="split header",
                )
            for branch in range(middle_lower, count):
                source_id = split_center_id if branch == middle_lower else split_nodes[branch - 1]
                add_process_edge(
                    f"R{region:02d}_FS{branch:02d}",
                    source_id,
                    split_nodes[branch],
                    source_junction=True,
                    target_junction=True,
                    service="split header",
                )
            for branch in range(0, middle_upper + 1):
                target_id = merge_center_id if branch == middle_upper else merge_nodes[branch + 1]
                add_process_edge(
                    f"R{region:02d}_FM{branch:02d}",
                    merge_nodes[branch],
                    target_id,
                    source_junction=True,
                    target_junction=True,
                    service="collection header",
                )
            for branch in range(count - 1, middle_lower - 1, -1):
                target_id = merge_center_id if branch == middle_lower else merge_nodes[branch - 1]
                add_process_edge(
                    f"R{region:02d}_FM{branch:02d}",
                    merge_nodes[branch],
                    target_id,
                    source_junction=True,
                    target_junction=True,
                    service="collection header",
                )
        else:
            middle = count // 2
            for branch in range(middle - 1, -1, -1):
                add_process_edge(
                    f"R{region:02d}_FS{branch:02d}",
                    split_nodes[branch + 1],
                    split_nodes[branch],
                    source_junction=True,
                    target_junction=True,
                    service="split header",
                )
            for branch in range(middle, count - 1):
                add_process_edge(
                    f"R{region:02d}_FS{branch + 1:02d}",
                    split_nodes[branch],
                    split_nodes[branch + 1],
                    source_junction=True,
                    target_junction=True,
                    service="split header",
                )
            for branch in range(0, middle):
                add_process_edge(
                    f"R{region:02d}_FM{branch:02d}",
                    merge_nodes[branch],
                    merge_nodes[branch + 1],
                    source_junction=True,
                    target_junction=True,
                    service="collection header",
                )
            for branch in range(count - 1, middle, -1):
                add_process_edge(
                    f"R{region:02d}_FM{branch:02d}",
                    merge_nodes[branch],
                    merge_nodes[branch - 1],
                    source_junction=True,
                    target_junction=True,
                    service="collection header",
                )
        add_process_edge(
            f"R{region:02d}_PRODUCT",
            merge_center_id,
            output_id,
            source_junction=True,
            target_junction=True,
            service="region product header",
        )

        for branch in range(count):
            plan = plan_map[(region, branch)]
            ids: list[str] = []
            for position in range(plan.equipment_count):
                component_index += 1
                component_id = f"EQ{component_index:04d}"
                x = cell_left + (
                    process_first_x_offset + position * 160.0
                    if direction == 1
                    else cell_width - process_first_x_offset - position * 160.0
                )
                hints[component_id] = [x, branch_ys[branch]]
                ids.append(component_id)
            branch_components[(region, branch)] = ids
            branch_input_junctions[(region, branch)] = split_nodes[branch]
            branch_output_junctions[(region, branch)] = merge_nodes[branch]

        region_records.append(
            {
                "region_index": region,
                "architecture_role": (
                    "separation"
                    if region == 0
                    else "distribution"
                    if region == regions - 1
                    else "process"
                ),
                "branch_count": count,
                "branch_lengths": [
                    plan_map[(region, branch)].equipment_count for branch in range(count)
                ],
                "flow_direction": direction,
                "input_junction": input_id,
                "output_junction": output_id,
            }
        )

    # Instantiate every semantic branch before adding bypasses or signals. This
    # keeps the process topology independent of which branches carry instruments.
    instrument_targets: dict[tuple[int, int], list[tuple[str, str]]] = {}
    for plan in branch_plans:
        region, branch = plan.region, plan.branch
        ids = branch_components[(region, branch)]
        direction = region_directions[region]
        chain_positions: list[tuple[int, int]] = []
        if plan.instrument_count:
            section_width = plan.equipment_count // plan.instrument_count
            if section_width < 4:
                raise ValueError("instrument chains need four equipment positions per branch slot")
            for chain_index in range(plan.instrument_count):
                start = chain_index * section_width
                chain_positions.append((start, start + 2))
        vessel_positions = {vessel for vessel, _ in chain_positions}
        valve_positions = {valve for _, valve in chain_positions}
        reserved = vessel_positions | valve_positions
        required_kind: ComponentType | None = None
        if architecture == "separation_recovery" and (region, branch) == (0, 0):
            required_kind = ComponentType.COLUMN
        elif architecture == "pump_distribution":
            required_kind = ComponentType.PUMP
        elif architecture == "heat_recovery" and (region, branch) in bypass_map:
            required_kind = ComponentType.EXCHANGER
        elif architecture == "interconnected_regions":
            required_kind = (
                ComponentType.PUMP
                if region == 0
                else ComponentType.EXCHANGER
                if region == 1
                else ComponentType.VESSEL
                if region == 2
                else None
            )
        required_position = None
        if required_kind is not None:
            candidates = [index for index in range(plan.equipment_count) if index not in reserved]
            if candidates:
                required_position = candidates[len(candidates) // 2]
        pool = _EQUIPMENT_POOLS[architecture]
        for position, component_id in enumerate(ids):
            if position in vessel_positions:
                kind = ComponentType.VESSEL
            elif position in valve_positions:
                kind = ComponentType.CONTROL_VALVE
            elif position == required_position:
                assert required_kind is not None
                kind = required_kind
            else:
                kind = rng.choice(pool)
            components.append(
                _equipment(
                    int(component_id[2:]),
                    kind,
                    tag=_random_tag(tag_rng, kind.value[:2].upper(), used_tags),
                    measured=position in vessel_positions,
                    controlled=position in valve_positions,
                    flow_direction=direction,
                )
            )
        if chain_positions:
            instrument_targets[(region, branch)] = [
                (ids[vessel_position], ids[valve_position])
                for vessel_position, valve_position in chain_positions
            ]

    instrument_index = 0
    for plan in branch_plans:
        if not plan.instrumented:
            continue
        region, branch = plan.region, plan.branch
        direction = region_directions[region]
        center_y = row_centers[region]
        instrument_branch_y = (
            center_y + (branch - (branch_counts[region] - 1) / 2.0) * branch_spacing
        )
        chain_pairs = instrument_targets[(region, branch)]
        for branch_chain_index, (vessel_id, control_valve_id) in enumerate(chain_pairs):
            instrument_index += 1
            transmitter_id = f"PT{instrument_index:03d}"
            controller_id = f"PIC{instrument_index:03d}"
            signal_side = "right" if direction == 1 else "left"
            opposite_side = "left" if direction == 1 else "right"
            transmitter = Component(
                id=transmitter_id,
                type=ComponentType.PRESSURE_TRANSMITTER,
                tag=_random_tag(tag_rng, "PT", used_tags),
                ports=(
                    _port(
                        transmitter_id,
                        "meas",
                        PortRole.MEASUREMENT,
                        PortMedium.SIGNAL,
                        "bottom",
                    ),
                    _port(
                        transmitter_id,
                        "out",
                        PortRole.SIGNAL_OUT,
                        PortMedium.SIGNAL,
                        signal_side,
                    ),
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
                    _port(
                        controller_id, "in", PortRole.SIGNAL_IN, PortMedium.SIGNAL, opposite_side
                    ),
                    _port(
                        controller_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, signal_side
                    ),
                ),
                role="indicating controller",
                width=70,
                height=44,
            )
            components.extend((transmitter, controller))
            vessel_x = hints[vessel_id][0]
            valve_x = hints[control_valve_id][0]
            controller_x = valve_x - direction * 95.0
            signal_y = instrument_branch_y - 110.0 - branch_chain_index * 78.0
            hints[transmitter_id] = [vessel_x, signal_y]
            hints[controller_id] = [controller_x, signal_y]
            connections.extend(
                (
                    Connection(
                        id=f"M{instrument_index:03d}",
                        kind=EdgeKind.MEASUREMENT_LINK,
                        source=Endpoint(kind="port", id=f"{vessel_id}.meas"),
                        target=Endpoint(kind="port", id=f"{transmitter_id}.meas"),
                        design_direction=False,
                        service="measurement association",
                    ),
                    Connection(
                        id=f"S{instrument_index:03d}A",
                        kind=EdgeKind.CONTROL_SIGNAL,
                        source=Endpoint(kind="port", id=f"{transmitter_id}.out"),
                        target=Endpoint(kind="port", id=f"{controller_id}.in"),
                        service="measurement signal",
                    ),
                    Connection(
                        id=f"S{instrument_index:03d}B",
                        kind=EdgeKind.CONTROL_SIGNAL,
                        source=Endpoint(kind="port", id=f"{controller_id}.out"),
                        target=Endpoint(kind="port", id=f"{control_valve_id}.signal"),
                        service="control signal",
                    ),
                )
            )
            instrument_chains.append(
                {
                    "chain_index": instrument_index - 1,
                    "region_index": region,
                    "branch_index": branch,
                    "branch_chain_index": branch_chain_index,
                    "vessel_id": vessel_id,
                    "transmitter_id": transmitter_id,
                    "controller_id": controller_id,
                    "control_valve_id": control_valve_id,
                }
            )

    # Reconstruct equipment rows after all instrument endpoints are known.
    for region, count in enumerate(branch_counts):
        direction = region_directions[region]
        center_y = row_centers[region]
        cell_left = cell_bases[region]
        for branch in range(count):
            ids = branch_components[(region, branch)]
            sequence: list[tuple[str, bool]] = [
                (branch_input_junctions[(region, branch)], True),
                *((component_id, False) for component_id in ids),
                (branch_output_junctions[(region, branch)], True),
            ]
            bypass_span = bypass_map.get((region, branch))
            if bypass_span is not None:
                start_position, end_position = bypass_span
                first_id = ids[start_position]
                last_id = ids[end_position]
                first_x, bypass_branch_y = hints[first_id]
                last_x, _ = hints[last_id]
                first_component = next(item for item in components if item.id == first_id)
                last_component = next(item for item in components if item.id == last_id)
                first_half_width = (first_component.width or 100.0) / 2.0
                last_half_width = (last_component.width or 100.0) / 2.0
                upstream_x = first_x - direction * (first_half_width + 24.0)
                downstream_x = last_x + direction * (last_half_width + 24.0)
                bypass_in = f"R{region:02d}B{branch:02d}_BPIN"
                bypass_out = f"R{region:02d}B{branch:02d}_BPOUT"
                add_junction(bypass_in, kind="tee", x=upstream_x, y=bypass_branch_y)
                add_junction(bypass_out, kind="merge", x=downstream_x, y=bypass_branch_y)
                sequence.insert(start_position + 1, (bypass_in, True))
                sequence.insert(end_position + 3, (bypass_out, True))
                route_id = f"R{region:02d}B{branch:02d}_BYPASS"
                offset_sign = -1.0 if branch == 0 else 1.0
                bypass_y = bypass_branch_y + offset_sign * 90.0
                connections.append(
                    Connection(
                        id=route_id,
                        kind=EdgeKind.PROCESS_PIPE,
                        source=Endpoint(kind="junction", id=bypass_in),
                        target=Endpoint(kind="junction", id=bypass_out),
                        service="regional process-section bypass",
                    )
                )
                route_waypoints[route_id] = [
                    [upstream_x, bypass_y],
                    [downstream_x, bypass_y],
                ]
            for edge_index, (source, target) in enumerate(pairwise(sequence)):
                source_id, source_junction = source
                target_id, target_junction = target
                add_process_edge(
                    f"R{region:02d}B{branch:02d}P{edge_index:02d}",
                    source_id,
                    target_id,
                    source_junction=source_junction,
                    target_junction=target_junction,
                    service="regional process path",
                )

    # Weave selected uninstrumented branches together by splitting existing
    # pipe spans with explicit tee/merge junctions. These internal links create
    # genuine mid-process alternatives: a route can leave one equipment train
    # and join a neighboring train downstream. This is different from drawing
    # another full-length parallel train or a page-sized perimeter bypass.
    mesh_links: list[str] = []
    if architecture == "interconnected_regions":
        candidate_regions = list(range(regions))
        rng.shuffle(candidate_regions)
        max_mesh_links = max(1, min(3, target_components // 50))
        for region in candidate_regions:
            if len(mesh_links) >= max_mesh_links:
                break
            adjacent_pairs = [
                (branch, branch + 1)
                for branch in range(branch_counts[region] - 1)
                if not plan_map[(region, branch)].instrumented
                and not plan_map[(region, branch + 1)].instrumented
                and plan_map[(region, branch)].equipment_count >= 2
                and plan_map[(region, branch + 1)].equipment_count >= 2
            ]
            if not adjacent_pairs:
                continue
            source_branch, target_branch = rng.choice(adjacent_pairs)
            source_ids = branch_components[(region, source_branch)]
            target_ids = branch_components[(region, target_branch)]

            source_x = (hints[source_ids[0]][0] + hints[source_ids[1]][0]) / 2.0
            source_y = hints[source_ids[0]][1]
            target_x = (hints[target_ids[-2]][0] + hints[target_ids[-1]][0]) / 2.0
            target_y = hints[target_ids[-1]][1]
            mesh_source_junction = f"R{region:02d}MESH{len(mesh_links):02d}_TEE"
            mesh_target_junction = f"R{region:02d}MESH{len(mesh_links):02d}_MERGE"
            add_junction(mesh_source_junction, kind="tee", x=source_x, y=source_y)
            add_junction(mesh_target_junction, kind="merge", x=target_x, y=target_y)

            source_edge_id = f"R{region:02d}B{source_branch:02d}P01"
            target_edge_id = f"R{region:02d}B{target_branch:02d}P{len(target_ids) - 1:02d}"
            split_connections: list[Connection] = []
            found_source = False
            found_target = False
            for edge in connections:
                if edge.id == source_edge_id:
                    found_source = True
                    split_connections.extend(
                        (
                            _connection(
                                f"{source_edge_id}_A",
                                source_ids[0],
                                mesh_source_junction,
                                source_is_junction=False,
                                target_is_junction=True,
                                service="branched process span",
                            ),
                            _connection(
                                f"{source_edge_id}_B",
                                mesh_source_junction,
                                source_ids[1],
                                source_is_junction=True,
                                target_is_junction=False,
                                service="branched process span",
                            ),
                        )
                    )
                elif edge.id == target_edge_id:
                    found_target = True
                    split_connections.extend(
                        (
                            _connection(
                                f"{target_edge_id}_A",
                                target_ids[-2],
                                mesh_target_junction,
                                source_is_junction=False,
                                target_is_junction=True,
                                service="branched process span",
                            ),
                            _connection(
                                f"{target_edge_id}_B",
                                mesh_target_junction,
                                target_ids[-1],
                                source_is_junction=True,
                                target_is_junction=False,
                                service="branched process span",
                            ),
                        )
                    )
                else:
                    split_connections.append(edge)
            if not found_source or not found_target:
                raise RuntimeError("mesh connection could not split its two process spans")
            connections = split_connections

            mesh_id = f"REGION_MESH_{region:02d}_{source_branch:02d}_{target_branch:02d}"
            connections.append(
                Connection(
                    id=mesh_id,
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="junction", id=mesh_source_junction),
                    target=Endpoint(kind="junction", id=mesh_target_junction),
                    service="inter-branch process connection",
                )
            )
            corridor_y = (source_y + target_y) / 2.0
            route_waypoints[mesh_id] = [
                [source_x, corridor_y],
                [target_x, corridor_y],
            ]
            mesh_links.append(mesh_id)

    # Header links connect branch lanes to their central module interfaces.
    # The port-level equipment rows are already emitted above.
    inlet_id = "INLET"
    outlet_id = "OUTLET"
    first_direction = region_directions[0]
    inlet_side: Literal["left", "right"] = "right"
    inlet = _boundary(
        inlet_id,
        _random_tag(tag_rng, "IN", used_tags),
        inlet=True,
        side=inlet_side,
    )
    components.append(inlet)
    first_input_x = hints[region_inputs[0]][0]
    hints[inlet_id] = [
        first_input_x - 160.0 if first_direction == 1 else first_input_x + 160.0,
        row_centers[0],
    ]
    add_process_edge(
        "BOUNDARY_FEED",
        inlet_id,
        region_inputs[0],
        source_junction=False,
        target_junction=True,
        service="feed boundary connection",
    )

    last_region = regions - 1
    last_direction = region_directions[last_region]
    last_output_x = hints[region_outputs[last_region]][0]
    outlet_side: Literal["left", "right"] = "left" if last_direction == 1 else "right"
    outlet = _boundary(
        outlet_id,
        _random_tag(tag_rng, "OUT", used_tags),
        inlet=False,
        side=outlet_side,
    )
    components.append(outlet)
    primary_outlet_id = outlet_id
    hints[outlet_id] = [last_output_x + last_direction * 160.0, row_centers[last_region]]
    add_process_edge(
        "BOUNDARY_PRODUCT",
        region_outputs[last_region],
        outlet_id,
        source_junction=True,
        target_junction=False,
        service="product boundary connection",
    )

    cross_region_edges: list[str] = []
    declared_crossings: list[str] = []
    skip_merge_junction: str | None = None
    if architecture == "interconnected_regions":
        crosslinks = [(0, 2)] if regions >= 3 else []
        for source_region, target_region in crosslinks:
            source_id = region_outputs[source_region]
            target_id = region_inputs[target_region]
            source_x = hints[source_id][0]
            target_x = hints[target_id][0]
            route_id = f"CROSS_REGION_BYPASS_{source_region:02d}_{target_region:02d}"
            corridor_y = row_centers[0] + row_height * 0.45
            skip_merge_junction = "CROSS_REGION_00_02_MERGE"
            add_junction(skip_merge_junction, kind="merge", x=target_x, y=corridor_y)
            connections.append(
                Connection(
                    id=route_id,
                    kind=EdgeKind.PROCESS_PIPE,
                    source=Endpoint(kind="junction", id=source_id),
                    target=Endpoint(kind="junction", id=skip_merge_junction),
                    service="cross-region bypass",
                )
            )
            # The skip connections pass through the reserved gap between rows
            # and join the receiving region's feed header. This keeps them in
            # the process network instead of drawing large decorative loops
            # around the page. The main region chain and the skip path therefore
            # form a small, explicit DAG of alternative routes.
            route_waypoints[route_id] = [[source_x, corridor_y]]
            cross_region_edges.append(route_id)
            junction_index = next(
                index for index, item in enumerate(junctions) if item.id == source_id
            )
            junctions[junction_index] = junctions[junction_index].model_copy(update={"kind": "tee"})
            junction_index = next(
                index for index, item in enumerate(junctions) if item.id == target_id
            )
            junctions[junction_index] = junctions[junction_index].model_copy(
                update={"kind": "merge"}
            )

    for region in range(regions - 1):
        if region == 1 and skip_merge_junction is not None:
            add_process_edge(
                f"REGION_LINK_{region:02d}_{region + 1:02d}_A",
                region_outputs[region],
                skip_merge_junction,
                source_junction=True,
                target_junction=True,
                service="inter-region process connection",
            )
            add_process_edge(
                f"REGION_LINK_{region:02d}_{region + 1:02d}_B",
                skip_merge_junction,
                region_inputs[region + 1],
                source_junction=True,
                target_junction=True,
                service="inter-region process connection",
            )
        else:
            add_process_edge(
                f"REGION_LINK_{region:02d}_{region + 1:02d}",
                region_outputs[region],
                region_inputs[region + 1],
                source_junction=True,
                target_junction=True,
                service="inter-region process connection",
            )

    side_draws: list[dict[str, object]] = []
    for side_index, region in enumerate(side_draw_regions):
        output_id = region_outputs[region]
        output_x = hints[output_id][0]
        output_y = row_centers[region]
        direction = region_directions[region]
        outlet_id = f"SIDEOUT{side_index + 1:02d}"
        side_outlet_side: Literal["left", "right"] = "left" if direction == 1 else "right"
        outlet = _boundary(
            outlet_id,
            _random_tag(tag_rng, "OUT", used_tags),
            inlet=False,
            side=side_outlet_side,
        )
        components.append(outlet)
        outlet_x = output_x + direction * 250.0
        # Place side draws below the complete regional equipment band. The
        # vertical takeoff stays outside the merge header and avoids crossing
        # neighboring branch headers or instruments.
        outlet_y = output_y + (
            (branch_counts[region] - 1) * branch_spacing / 2 + 160.0
            if floorplan is not None
            else 550.0
        )
        hints[outlet_id] = [outlet_x, outlet_y]
        edge_id = f"SIDE_DRAW_{region:02d}_{side_index:02d}"
        add_process_edge(
            edge_id,
            output_id,
            outlet_id,
            source_junction=True,
            target_junction=False,
            service="regional side product",
        )
        if region < regions - 1:
            next_input = hints[region_inputs[region + 1]]
            next_is_vertical = abs(output_x - next_input[0]) < 1e-6
        else:
            next_is_vertical = False
        if next_is_vertical:
            route_waypoints[edge_id] = [
                [output_x + direction * 100.0, output_y],
                [output_x + direction * 100.0, outlet_y],
            ]
        else:
            route_waypoints[edge_id] = [[output_x, outlet_y]]
        junction_index = next(index for index, item in enumerate(junctions) if item.id == output_id)
        junctions[junction_index] = junctions[junction_index].model_copy(update={"kind": "tee"})
        side_draws.append(
            {"region_index": region, "outlet_id": outlet_id, "connection_id": edge_id}
        )

    for chain in instrument_chains:
        vessel_x = hints[str(chain["vessel_id"])][0]
        valve_x = hints[str(chain["control_valve_id"])][0]
        region_index = cast(int, chain["region_index"])
        chain_branch_y = hints[str(chain["vessel_id"])][1]
        direction = region_directions[region_index]
        transmitter_id = str(chain["transmitter_id"])
        controller_id = str(chain["controller_id"])
        chain_offset = cast(int, chain.get("branch_chain_index", 0))
        signal_y = chain_branch_y - 110.0 - chain_offset * 78.0
        hints[transmitter_id] = [vessel_x, signal_y]
        hints[controller_id] = [valve_x - direction * 95.0, signal_y]

    if len(components) != target_components:
        raise RuntimeError(
            f"builder produced {len(components)} components for target {target_components}"
        )

    canvas_width = int(cell_left_margin + columns * cell_width + 500)
    canvas_height = int(500 + row_count * row_height + 300)
    if floorplan is not None:
        canvas_width = floorplan.canvas_width
        canvas_height = floorplan.canvas_height
    metadata: dict[str, object] = {
        "grammar_profile": "industrial_region_network_v4",
        "layout_engine": "industrial_region_network_v4",
        "architecture": architecture,
        "layout_hints": hints,
        "route_waypoints": route_waypoints,
        "crossing_ids": declared_crossings,
        "requested_component_count": target_components,
        "achieved_component_count": len(components),
        "process_equipment_count": process_equipment_count,
        "instrument_chain_count": len(instrument_chains),
        "region_count": regions,
        "branch_counts": list(branch_counts),
        "region_records": region_records,
        "stage_topologies": [
            "parallel_bank" if count > 1 else "serial_transfer" for count in branch_counts
        ],
        "instrumentation_chains": instrument_chains,
        "local_bypass_count": len(bypass_specs),
        "local_bypass_spans": [
            {
                "region_index": region,
                "branch_index": branch,
                "first_equipment_id": branch_components[(region, branch)][start],
                "last_equipment_id": branch_components[(region, branch)][end],
                "skipped_component_count": end - start + 1,
            }
            for region, branch, start, end in bypass_specs
        ],
        "cross_region_bypass_ids": cross_region_edges,
        "inter_branch_mesh_ids": mesh_links,
        "side_draws": side_draws,
        "primary_outlet_id": primary_outlet_id,
        "grid": {
            "columns": columns,
            "rows": row_count,
            "cell_width": cell_width,
            "row_height": row_height,
            "canvas_width_hint": canvas_width,
            "canvas_height_hint": canvas_height,
        },
    }
    if floorplan is not None:
        grid = cast(dict[str, object], metadata["grid"])
        grid["column_widths"] = list(floorplan.column_widths)
        grid["row_centers"] = list(floorplan.row_centers)
        grid["cell_width"] = max(floorplan.column_widths)
        grid["row_height"] = max((b - a for a, b in pairwise(floorplan.row_centers)), default=0.0)
        metadata["layout_profile"] = layout_profile
    return DiagramGraph(
        id=f"industrial-regions-{seed:05d}-{target_components}-{architecture}",
        pattern_id=PatternId.INDUSTRIAL_REGION_NETWORK_V4,
        schema_version="2.0",
        components=tuple(components),
        junctions=tuple(junctions),
        connections=tuple(connections),
        assumptions=(
            "Synthetic engineering-inspired network; not an operational plant design.",
            "Process answers use directed simple routes through declared process ports and junctions.",
            "Process paths traverse only explicitly declared internal equipment transitions.",
            "Measurement and control signals are typed relationships and never process routes.",
            "The cross-region bypass joins the inter-region transfer line and skips region 1.",
        ),
        profile=DRAWING_PROFILE,
        legend_version=SYMBOL_LEGEND_VERSION,
        metadata=metadata,
    ).with_computed_occupancy()
