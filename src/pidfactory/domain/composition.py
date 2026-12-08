"""Bounded compositional process-network construction for diagnostic tasks.

The composition tree is a structural educational schematic, not a process
simulation. Serial nodes concatenate directed subnetworks; parallel nodes add a
typed tee/merge pair and alternatives between them.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

from pidfactory.domain.patterns import (
    _exchanger,
    _finish,
    _pipe,
    _pump,
    _valve,
    _vessel,
)
from pidfactory.domain.schema import (
    Component,
    ComponentType,
    Connection,
    DiagramGraph,
    Endpoint,
    Junction,
    PatternId,
)


@dataclass(frozen=True)
class Equipment:
    """One supported two-port process component in a composition tree."""

    key: str
    component_type: ComponentType
    role: str = ""

    def __post_init__(self) -> None:
        if self.component_type not in {
            ComponentType.VESSEL,
            ComponentType.PUMP,
            ComponentType.VALVE,
            ComponentType.EXCHANGER,
        }:
            raise ValueError(f"unsupported compositional equipment: {self.component_type.value}")
        if not self.key:
            raise ValueError("equipment key must not be empty")


@dataclass(frozen=True)
class InterventionLink:
    """A junction-to-junction directed connection controlled by an experiment."""

    key: str

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("intervention link key must not be empty")


@dataclass(frozen=True)
class Serial:
    """Concatenate two or more directed subnetworks in order."""

    parts: tuple[Network, ...]

    def __post_init__(self) -> None:
        if len(self.parts) < 2:
            raise ValueError("serial composition requires at least two parts")


@dataclass(frozen=True)
class Parallel:
    """Join two or three directed alternatives between a tee and merge."""

    branches: tuple[Network, ...]

    def __post_init__(self) -> None:
        if not 2 <= len(self.branches) <= 3:
            raise ValueError("parallel composition supports two or three branches")


type Network = Equipment | InterventionLink | Serial | Parallel


@dataclass(frozen=True)
class CompositionSpec:
    """Bounded request for a route-count and nesting controlled process tree.

    Equipment counts exclude the inlet and outlet boundary symbols added by
    the compiler. A requested route count is exact; infeasible constraints
    raise ``ValueError`` rather than returning a simpler tree.
    """

    route_count: int
    min_equipment_count: int
    max_equipment_count: int
    min_parallel_depth: int = 1
    max_parallel_depth: int = 3
    max_parallel_branches: int = 3
    equipment_types: tuple[ComponentType, ...] = (
        ComponentType.PUMP,
        ComponentType.VESSEL,
        ComponentType.VALVE,
        ComponentType.EXCHANGER,
    )
    seed: int = 0

    def __post_init__(self) -> None:
        if not 1 <= self.route_count <= 64:
            raise ValueError("route_count must be between 1 and 64")
        if not 1 <= self.min_equipment_count <= self.max_equipment_count <= 38:
            raise ValueError("equipment bounds must satisfy 1 <= min <= max <= 38")
        if not 0 <= self.min_parallel_depth <= self.max_parallel_depth <= 8:
            raise ValueError("parallel-depth bounds must satisfy 0 <= min <= max <= 8")
        if self.max_parallel_branches not in {2, 3}:
            raise ValueError("max_parallel_branches must be 2 or 3")
        supported = {
            ComponentType.VESSEL,
            ComponentType.PUMP,
            ComponentType.VALVE,
            ComponentType.EXCHANGER,
        }
        if not self.equipment_types or len(set(self.equipment_types)) != len(self.equipment_types):
            raise ValueError("equipment_types must be nonempty and unique")
        if set(self.equipment_types) - supported:
            raise ValueError("equipment_types contains unsupported process equipment")
        if self.seed < 0:
            raise ValueError("seed must be non-negative")


@dataclass(frozen=True)
class WitnessFirstSpec:
    """Bounds for a route network whose constraint witnesses are constructed first."""

    route_count: int
    min_equipment_count: int
    max_equipment_count: int
    min_parallel_depth: int = 2
    max_parallel_depth: int = 4
    seed: int = 0
    target_answer: bool = False

    def __post_init__(self) -> None:
        if not 3 <= self.route_count <= 64:
            raise ValueError("witness-first route_count must be between 3 and 64")
        if not 6 <= self.min_equipment_count <= self.max_equipment_count <= 38:
            raise ValueError("witness-first equipment bounds must satisfy 6 <= min <= max <= 38")
        if not 2 <= self.min_parallel_depth <= self.max_parallel_depth <= 8:
            raise ValueError("witness-first parallel depth must satisfy 2 <= min <= max <= 8")
        if self.seed < 0:
            raise ValueError("seed must be non-negative")


def composition_depth(network: Network) -> int:
    """Return maximum nested parallel depth; serial nodes add no depth."""
    if isinstance(network, (Equipment, InterventionLink)):
        return 0
    if isinstance(network, Serial):
        return max(composition_depth(part) for part in network.parts)
    return 1 + max(composition_depth(branch) for branch in network.branches)


def directed_route_count(network: Network) -> int:
    """Return exact route count for a bounded acyclic composition tree."""
    if isinstance(network, (Equipment, InterventionLink)):
        return 1
    if isinstance(network, Serial):
        count = 1
        for part in network.parts:
            count *= directed_route_count(part)
        return count
    return sum(directed_route_count(branch) for branch in network.branches)


def _integer_partitions(total: int, slots: int, minimum: int = 1) -> tuple[tuple[int, ...], ...]:
    """Canonical nondecreasing positive partitions used for branch counts."""
    if slots == 1:
        return ((total,),) if total >= minimum else ()
    results: list[tuple[int, ...]] = []
    maximum = total // slots
    for value in range(minimum, maximum + 1):
        for tail in _integer_partitions(total - value, slots - 1, value):
            results.append((value, *tail))
    return tuple(results)


def _build_route_shape(
    route_count: int,
    max_depth: int,
    max_branches: int,
    rng: random.Random,
    next_key: list[int],
) -> Network:
    """Construct one exact route-count tree using bounded sum/product splits."""
    if route_count == 1:
        next_key[0] += 1
        return Equipment(f"unit_{next_key[0]:03d}", ComponentType.PUMP)

    options: list[tuple[str, tuple[int, ...]]] = []
    if max_depth > 0:
        for branch_count in range(2, max_branches + 1):
            options.extend(
                ("parallel", parts) for parts in _integer_partitions(route_count, branch_count)
            )
    for factor in range(2, int(route_count**0.5) + 1):
        if route_count % factor == 0:
            options.append(("serial", (factor, route_count // factor)))
    rng.shuffle(options)

    for composition, child_route_counts in options:
        try:
            child_depth = max_depth - 1 if composition == "parallel" else max_depth
            children = tuple(
                _build_route_shape(count, child_depth, max_branches, rng, next_key)
                for count in child_route_counts
            )
        except ValueError:
            continue
        return Parallel(children) if composition == "parallel" else Serial(children)
    raise ValueError(f"route count {route_count} is infeasible at parallel-depth limit {max_depth}")


def _equipment_leaves(network: Network) -> tuple[Equipment, ...]:
    if isinstance(network, Equipment):
        return (network,)
    if isinstance(network, InterventionLink):
        return ()
    children = network.parts if isinstance(network, Serial) else network.branches
    return tuple(leaf for child in children for leaf in _equipment_leaves(child))


def _common_equipment_keys(network: Network) -> frozenset[str]:
    """Return equipment leaves present on every route through a composition."""
    if isinstance(network, Equipment):
        return frozenset({network.key})
    if isinstance(network, InterventionLink):
        return frozenset()
    if isinstance(network, Serial):
        return frozenset().union(*(_common_equipment_keys(part) for part in network.parts))
    branch_keys = [_common_equipment_keys(branch) for branch in network.branches]
    return frozenset.intersection(*branch_keys)


def _insert_after_leaf(network: Network, target_key: str, inserted: Equipment) -> Network:
    """Insert one serial equipment stage after a selected composition leaf."""
    if isinstance(network, Equipment):
        return Serial((network, inserted)) if network.key == target_key else network
    if isinstance(network, InterventionLink):
        return network
    if isinstance(network, Serial):
        return Serial(
            tuple(_insert_after_leaf(part, target_key, inserted) for part in network.parts)
        )
    return Parallel(
        tuple(_insert_after_leaf(branch, target_key, inserted) for branch in network.branches)
    )


def _replace_equipment_types(
    network: Network, rng: random.Random, types: tuple[ComponentType, ...]
) -> Network:
    if isinstance(network, Equipment):
        return Equipment(network.key, rng.choice(types), network.role)
    if isinstance(network, InterventionLink):
        return network
    if isinstance(network, Serial):
        return Serial(tuple(_replace_equipment_types(part, rng, types) for part in network.parts))
    return Parallel(
        tuple(_replace_equipment_types(branch, rng, types) for branch in network.branches)
    )


def _randomize_composition_tags(graph: DiagramGraph, seed: int) -> DiagramGraph:
    """Assign seeded nonsequential visible suffixes independently of graph order."""
    rng = random.Random(seed ^ 0xB17D6A93)
    components = [
        item
        for item in graph.components
        if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
    ]
    junctions = list(graph.junctions)
    suffixes = rng.sample(range(1000, 9999), len(components) + len(junctions))
    rng.shuffle(suffixes)
    component_updates = {
        item.id: f"{item.tag.rsplit('-', 1)[0]}-{suffixes[index]}"
        for index, item in enumerate(components)
    }
    junction_updates = {
        item.id: f"{item.tag.rsplit('-', 1)[0]}-{suffixes[len(components) + index]}"
        for index, item in enumerate(junctions)
    }
    return graph.model_copy(
        update={
            "components": tuple(
                item.model_copy(update={"tag": component_updates.get(item.id, item.tag)})
                for item in graph.components
            ),
            "junctions": tuple(
                item.model_copy(update={"tag": junction_updates[item.id]}) for item in junctions
            ),
            "metadata": {
                **graph.metadata,
                "tag_assignment_scheme": "composition_seeded_permutation_v1",
                "tag_assignment_seed": seed,
            },
        }
    )


def synthesize_composition(spec: CompositionSpec) -> Network:
    """Synthesize a seeded tree satisfying exact route/depth/equipment bounds.

    Route count is built by recursive sums (parallel) and products (serial),
    never by generating arbitrary trees and searching for a matching answer.
    A finite 128-construction budget handles depth and leaf-budget constraints.
    """
    if spec.route_count == 1 and spec.min_parallel_depth > 0:
        raise ValueError("a one-route composition cannot contain a parallel branch")
    structural_rng = random.Random(spec.seed ^ 0x2C9277B5)
    equipment_rng = random.Random(spec.seed ^ 0x5A17C9E3)
    padding_rng = random.Random(spec.seed ^ 0x1D34B6A9)
    for _attempt in range(128):
        next_key = [0]
        try:
            tree = _build_route_shape(
                spec.route_count,
                spec.max_parallel_depth,
                spec.max_parallel_branches,
                structural_rng,
                next_key,
            )
        except ValueError as exc:
            raise ValueError(
                f"cannot construct route_count={spec.route_count} within requested depth "
                f"0..{spec.max_parallel_depth}: {exc}"
            ) from exc
        depth = composition_depth(tree)
        leaf_count = len(_equipment_leaves(tree))
        if not spec.min_parallel_depth <= depth <= spec.max_parallel_depth:
            continue
        if leaf_count > spec.max_equipment_count:
            continue
        padding_count = max(0, spec.min_equipment_count - leaf_count)
        if leaf_count + padding_count > spec.max_equipment_count:
            continue
        padding_to_distribute = padding_count
        if (
            not _common_equipment_keys(tree)
            and leaf_count + padding_count < spec.max_equipment_count
        ):
            tree = Serial(
                (tree, Equipment("padding_shared", ComponentType.PUMP, "shared route stage"))
            )
            if padding_to_distribute:
                padding_to_distribute -= 1
        elif padding_to_distribute:
            tree = Serial(
                (tree, Equipment("padding_shared", ComponentType.PUMP, "shared route stage"))
            )
            padding_to_distribute -= 1
        for index in range(padding_to_distribute):
            eligible = tuple(
                leaf for leaf in _equipment_leaves(tree) if not leaf.key.startswith("padding_")
            )
            if not eligible:
                raise ValueError("cannot distribute equipment budget across composition leaves")
            target = padding_rng.choice(eligible)
            filler = Equipment(f"padding_{index + 1:03d}", ComponentType.PUMP)
            tree = _insert_after_leaf(tree, target.key, filler)
        typed = _replace_equipment_types(tree, equipment_rng, spec.equipment_types)
        if (
            directed_route_count(typed) == spec.route_count
            and spec.min_parallel_depth <= composition_depth(typed) <= spec.max_parallel_depth
            and spec.min_equipment_count
            <= len(_equipment_leaves(typed))
            <= spec.max_equipment_count
        ):
            return typed
    raise ValueError(
        "composition constraints are infeasible within 128 deterministic constructions: "
        f"routes={spec.route_count}, equipment={spec.min_equipment_count}.."
        f"{spec.max_equipment_count}, depth={spec.min_parallel_depth}..{spec.max_parallel_depth}"
    )


def nested_diagnostic_tree() -> Network:
    """Return the reusable two-level, three-route diagnostic composition."""
    feed = Equipment("shared_feed", ComponentType.VESSEL, "shared upstream equipment")
    required = Equipment("required_exchanger", ComponentType.EXCHANGER, "required route component")
    branch_exclusion = Equipment(
        "branch_exclusion", ComponentType.VALVE, "branch-specific exclusion"
    )
    shared_exclusion = Equipment("shared_exclusion", ComponentType.VALVE, "shared exclusion target")
    nested = Parallel(
        (
            Serial(
                (
                    Equipment("nested_a_pump", ComponentType.PUMP, "nested alternative A"),
                    Equipment("nested_a_vessel", ComponentType.VESSEL, "nested alternative A"),
                )
            ),
            Serial(
                (
                    branch_exclusion,
                    Equipment(
                        "nested_b_exchanger", ComponentType.EXCHANGER, "nested alternative B"
                    ),
                )
            ),
        )
    )
    alternatives = Parallel(
        (
            Serial(
                (
                    Equipment("outer_a_pump", ComponentType.PUMP, "outer alternative A"),
                    Equipment("outer_a_valve", ComponentType.VALVE, "outer alternative A"),
                )
            ),
            Serial((required, nested)),
        )
    )
    return Serial((feed, alternatives, shared_exclusion))


def _size(network: Network) -> tuple[float, float]:
    if isinstance(network, Equipment):
        return (190.0, 150.0)
    if isinstance(network, InterventionLink):
        return (180.0, 80.0)
    if isinstance(network, Serial):
        dimensions = [_size(part) for part in network.parts]
        return (
            sum(width for width, _ in dimensions) + 140.0 * (len(dimensions) - 1),
            max(height for _, height in dimensions),
        )
    dimensions = [_size(branch) for branch in network.branches]
    return (
        max(width for width, _ in dimensions) + 280.0,
        sum(height for _, height in dimensions) + 130.0 * (len(dimensions) - 1),
    )


def _validate_composition_bounds(network: Network) -> None:
    """Reject oversized composition trees before graph allocation or layout."""
    pending: list[tuple[Network, int]] = [(network, 0)]
    node_count = 0
    equipment_count = 0
    max_parallel_depth = 0
    while pending:
        node, parallel_depth = pending.pop()
        node_count += 1
        if node_count > 255:
            raise ValueError("composition exceeds the supported 255 tree-node bound")
        if isinstance(node, Equipment):
            equipment_count += 1
            if equipment_count + 2 > 40:
                raise ValueError("composition exceeds the supported 40-component bound")
        elif isinstance(node, InterventionLink):
            continue
        elif isinstance(node, Serial):
            pending.extend((part, parallel_depth) for part in node.parts)
        else:
            parallel_depth += 1
            max_parallel_depth = max(max_parallel_depth, parallel_depth)
            if max_parallel_depth > 8:
                raise ValueError("composition exceeds the supported parallel nesting depth of 8")
            pending.extend((branch, parallel_depth) for branch in node.branches)


class _Compiler:
    def __init__(self, base: int) -> None:
        self.base = base
        self.components: list[Component] = []
        self.junctions: list[Junction] = []
        self.connections: list[Connection] = []
        self.equipment: dict[str, Component] = {}
        self.parallel_junctions: dict[str, tuple[str, str]] = {}
        self.intervention_edges: dict[str, str] = {}
        self._edge_index = 0
        self._junction_index = 0

    def _edge(self, source: Endpoint, target: Endpoint) -> None:
        self._edge_index += 1
        self.connections.append(_pipe(self._edge_index, source, target))

    def _equipment(self, node: Equipment) -> tuple[Endpoint, Endpoint]:
        if node.key in self.equipment:
            raise ValueError(f"duplicate composition equipment key: {node.key}")
        prefix = {
            ComponentType.VESSEL: "V",
            ComponentType.PUMP: "P",
            ComponentType.VALVE: "XV",
            ComponentType.EXCHANGER: "E",
        }[node.component_type]
        tag = f"{prefix}-{self.base + 100 + len(self.components)}"
        factories: dict[ComponentType, Callable[[], Component]] = {
            ComponentType.VESSEL: lambda: _vessel(tag, measurement=False),
            ComponentType.PUMP: lambda: _pump(tag),
            ComponentType.VALVE: lambda: _valve(tag),
            ComponentType.EXCHANGER: lambda: _exchanger(tag),
        }
        factory = factories[node.component_type]
        component = factory()
        if node.role:
            component = component.model_copy(update={"role": node.role})
        self.components.append(component)
        self.equipment[node.key] = component
        input_name, output_name = {
            ComponentType.PUMP: ("suction", "discharge"),
            ComponentType.VESSEL: ("in", "out"),
            ComponentType.VALVE: ("in", "out"),
            ComponentType.EXCHANGER: ("in", "out"),
        }[node.component_type]
        return (
            Endpoint(kind="port", id=f"{component.id}.{input_name}"),
            Endpoint(kind="port", id=f"{component.id}.{output_name}"),
        )

    def emit(self, network: Network, path: str = "root") -> tuple[Endpoint, Endpoint]:
        if isinstance(network, Equipment):
            return self._equipment(network)
        if isinstance(network, InterventionLink):
            if network.key in self.intervention_edges:
                raise ValueError(f"duplicate intervention link key: {network.key}")
            self._junction_index += 1
            source_id = f"JI{self._junction_index:03d}S"
            target_id = f"JI{self._junction_index:03d}T"
            tag_offset = self._junction_index * 2
            self.junctions.extend(
                (
                    Junction(id=source_id, tag=f"M-{self.base + 700 + tag_offset}", kind="tee"),
                    Junction(id=target_id, tag=f"M-{self.base + 701 + tag_offset}", kind="merge"),
                )
            )
            source = Endpoint(kind="junction", id=source_id)
            target = Endpoint(kind="junction", id=target_id)
            self._edge(source, target)
            self.intervention_edges[network.key] = self.connections[-1].id
            return source, target
        if isinstance(network, Serial):
            boundaries = [
                self.emit(part, f"{path}/s{index}") for index, part in enumerate(network.parts)
            ]
            for (_, previous_out), (next_in, _) in pairwise(boundaries):
                self._edge(previous_out, next_in)
            return boundaries[0][0], boundaries[-1][1]

        self._junction_index += 1
        tee_id = f"JC{self._junction_index:03d}T"
        merge_id = f"JC{self._junction_index:03d}M"
        tee_tag = f"J-{self.base + 500 + self._junction_index * 2}"
        merge_tag = f"J-{self.base + 501 + self._junction_index * 2}"
        self.junctions.extend(
            (
                Junction(id=tee_id, tag=tee_tag, kind="tee"),
                Junction(id=merge_id, tag=merge_tag, kind="merge"),
            )
        )
        self.parallel_junctions[path] = (tee_id, merge_id)
        tee = Endpoint(kind="junction", id=tee_id)
        merge = Endpoint(kind="junction", id=merge_id)
        for index, branch in enumerate(network.branches):
            branch_in, branch_out = self.emit(branch, f"{path}/p{index}")
            self._edge(tee, branch_in)
            self._edge(branch_out, merge)
        return tee, merge

    def layout(
        self,
        network: Network,
        x: float,
        center_y: float,
        hints: dict[str, tuple[float, float]],
        path: str = "root",
    ) -> None:
        if isinstance(network, Equipment):
            component = self.equipment[network.key]
            hints[component.id] = (x + 95.0, center_y)
            return
        if isinstance(network, InterventionLink):
            source_id, target_id = (
                endpoint.id for endpoint in self._intervention_endpoints(network.key)
            )
            hints[source_id] = (x + 30.0, center_y)
            hints[target_id] = (x + 150.0, center_y)
            return
        if isinstance(network, Serial):
            cursor = x
            for index, part in enumerate(network.parts):
                self.layout(part, cursor, center_y, hints, f"{path}/s{index}")
                cursor += _size(part)[0] + 140.0
            return

        tee_id, merge_id = self.parallel_junctions[path]
        branch_sizes = [_size(branch) for branch in network.branches]
        max_branch_width = max(width for width, _ in branch_sizes)
        hints[tee_id] = (x + 70.0, center_y)
        hints[merge_id] = (x + max_branch_width + 210.0, center_y)
        total_height = sum(height for _, height in branch_sizes) + 130.0 * (len(branch_sizes) - 1)
        cursor_y = center_y - total_height / 2.0
        for index, (branch, (_, height)) in enumerate(
            zip(network.branches, branch_sizes, strict=True)
        ):
            branch_center = cursor_y + height / 2.0
            self.layout(branch, x + 140.0, branch_center, hints, f"{path}/p{index}")
            cursor_y += height + 130.0

    def _intervention_endpoints(self, key: str) -> tuple[Endpoint, Endpoint]:
        edge_id = self.intervention_edges[key]
        edge = next(item for item in self.connections if item.id == edge_id)
        return edge.source, edge.target


def compile_process_network(network: Network, base: int, *, production: str) -> DiagramGraph:
    """Compile a bounded composition tree into the typed diagram graph model."""
    if not production:
        raise ValueError("composition production name must not be empty")
    _validate_composition_bounds(network)
    if directed_route_count(network) > 4096:
        raise ValueError("composition exceeds the supported 4096 directed-route bound")
    compiler = _Compiler(base)
    module_in, module_out = compiler.emit(network)
    inlet_tag = f"IN-{base}"
    outlet_tag = f"OUT-{base + 900}"
    # Use existing boundary builders so terminal ports keep the established schema.
    from pidfactory.domain.patterns import _terminal

    inlet = _terminal(inlet_tag, outlet=False)
    outlet = _terminal(outlet_tag, outlet=True)
    compiler._edge(Endpoint(kind="port", id=f"{inlet.id}.out"), module_in)
    compiler._edge(module_out, Endpoint(kind="port", id=f"{outlet.id}.in"))
    compiler.components[:0] = [inlet]
    compiler.components.append(outlet)

    root_width, _root_height = _size(network)
    center_y = 1000.0
    module_x = 260.0
    hints: dict[str, tuple[float, float]] = {
        inlet.id: (100.0, center_y),
        outlet.id: (module_x + root_width + 170.0, center_y),
    }
    compiler.layout(network, module_x, center_y, hints)
    components = tuple(compiler.components)
    if len(components) > 40:
        raise ValueError(f"composed network exceeds 40 components: {len(components)}")
    graph = _finish(
        pattern=PatternId.NESTED_NETWORK,
        base=base,
        components=components,
        junctions=tuple(compiler.junctions),
        connections=tuple(compiler.connections),
        hints=hints,
        assumptions=(
            "A typed serial/parallel composition for visual route reasoning.",
            "Branches are schematic alternatives; no process-flow balance or equipment state is implied.",
            "Process-pipe direction is the depicted design direction, not observed physical flow.",
        ),
    )
    component_roles = {key: compiler.equipment[key].id for key in compiler.equipment}
    return graph.model_copy(
        update={
            "metadata": {
                **graph.metadata,
                "composition_contract": {
                    "production": production,
                    "branch_nesting_depth": composition_depth(network),
                    "directed_route_count": directed_route_count(network),
                    "component_count": len(components),
                    "role_ids": component_roles,
                    "intervention_edge_ids": dict(compiler.intervention_edges),
                },
            }
        }
    ).with_computed_occupancy()


def synthesize_process_network(base: int, spec: CompositionSpec) -> DiagramGraph:
    """Synthesize and compile a graph from a measurable composition contract."""
    tree = synthesize_composition(spec)
    graph = compile_process_network(tree, base, production="targeted_composition_v1")
    raw_contract = graph.metadata.get("composition_contract")
    if not isinstance(raw_contract, dict):
        raise ValueError("compiled graph is missing its composition contract")
    contract = {
        **raw_contract,
        "requested_route_count": spec.route_count,
        "achieved_route_count": directed_route_count(tree),
        "requested_equipment_count": [spec.min_equipment_count, spec.max_equipment_count],
        "achieved_equipment_count": len(_equipment_leaves(tree)),
        "requested_parallel_depth": [spec.min_parallel_depth, spec.max_parallel_depth],
        "achieved_parallel_depth": composition_depth(tree),
        "seed": spec.seed,
    }
    graph = graph.model_copy(
        update={"metadata": {**graph.metadata, "composition_contract": contract}}
    )
    return _randomize_composition_tags(graph, spec.seed)


def synthesize_witness_first_process_network(base: int, spec: WitnessFirstSpec) -> DiagramGraph:
    """Build a positive or negative required/excluded witness before expansion.

    For a negative target, two candidate routes share the required exchanger
    and then split through separate exclusion valves; remaining alternatives
    omit the required exchanger. For a positive target, a third route through
    the required exchanger avoids both excluded valves. Equipment padding is
    inserted after construction and cannot alter the target answer or route
    count.
    """
    witness_route_count = 3 if spec.target_answer else 2
    alternative_routes = spec.route_count - witness_route_count
    # The fixed witness itself contains two nested parallel regions. The
    # remaining alternative subtree only needs to add depth when the requested
    # minimum exceeds that fixed depth.
    alternative_depth_min = max(0, spec.min_parallel_depth - 1)
    alternative_depth_max = spec.max_parallel_depth - 1
    if alternative_depth_min > alternative_depth_max:
        raise ValueError("witness route depth is infeasible under the requested parallel bound")
    alternatives: Network | None
    if alternative_routes == 0:
        alternatives = None
    elif alternative_routes == 1:
        if alternative_depth_min > 0 and spec.min_parallel_depth > 2:
            raise ValueError("a single alternative route cannot satisfy the requested nested depth")
        alternatives = Equipment(
            "witness_alternative", ComponentType.PUMP, "route omitting required equipment"
        )
    else:
        alternatives = synthesize_composition(
            CompositionSpec(
                route_count=alternative_routes,
                min_equipment_count=1,
                max_equipment_count=spec.max_equipment_count - 5,
                min_parallel_depth=(alternative_depth_min if spec.min_parallel_depth > 2 else 0),
                max_parallel_depth=alternative_depth_max,
                seed=spec.seed ^ 0x51A7E,
            )
        )

    excluded_branches: tuple[Network, ...] = (
        Equipment("witness_exclusion_x", ComponentType.VALVE, "first excluded component"),
        Equipment("witness_exclusion_y", ComponentType.VALVE, "second excluded component"),
    )
    if spec.target_answer:
        # A nested third route is required to satisfy both the positive answer
        # contract and the minimum-depth contract without repeating equipment.
        alternatives_inside_required: Network = Parallel(
            (
                Parallel(excluded_branches),
                Equipment(
                    "witness_positive_route",
                    ComponentType.PUMP,
                    "required route avoiding exclusions",
                ),
            )
        )
    else:
        alternatives_inside_required = Parallel(excluded_branches)
    constrained_routes: Network = Serial(
        (
            Equipment("witness_required", ComponentType.EXCHANGER, "required by the question"),
            alternatives_inside_required,
        )
    )
    branches: tuple[Network, ...] = (constrained_routes,)
    if alternatives is not None:
        branches += (alternatives,)
    route_region: Network = Parallel(branches) if len(branches) > 1 else branches[0]
    network: Network = Serial(
        (
            Equipment("witness_shared_upstream", ComponentType.VESSEL, "shared upstream"),
            route_region,
            Equipment("witness_shared_downstream", ComponentType.VESSEL, "shared downstream"),
        )
    )
    rng = random.Random(spec.seed ^ 0xD15EA5E)
    leaf_count = len(_equipment_leaves(network))
    if leaf_count > spec.max_equipment_count:
        raise ValueError(
            f"witness core needs {leaf_count} equipment, above requested maximum "
            f"{spec.max_equipment_count}"
        )
    for index in range(spec.min_equipment_count - leaf_count):
        leaves = tuple(
            leaf
            for leaf in _equipment_leaves(network)
            if not leaf.key.startswith("witness_padding_")
        )
        if not leaves:
            raise ValueError("witness-first expansion has no route leaf for equipment padding")
        target_leaf = rng.choice(leaves)
        filler = _random_equipment(
            rng,
            f"witness_padding_{index + 1:03d}",
            "answer-neutral equipment expansion",
        )
        network = _insert_after_leaf(network, target_leaf.key, filler)

    achieved_equipment = len(_equipment_leaves(network))
    achieved_depth = composition_depth(network)
    if achieved_equipment > spec.max_equipment_count:
        raise ValueError("witness-first equipment expansion exceeded the requested maximum")
    if not spec.min_parallel_depth <= achieved_depth <= spec.max_parallel_depth:
        raise ValueError(
            f"witness-first achieved nesting depth {achieved_depth}, outside "
            f"{spec.min_parallel_depth}..{spec.max_parallel_depth}"
        )
    if directed_route_count(network) != spec.route_count:
        raise AssertionError("witness-first composition did not preserve its requested route count")

    graph = compile_process_network(network, base, production="witness_first_constraints_v1")
    graph = _randomize_composition_tags(graph, spec.seed)
    contract = graph.metadata.get("composition_contract")
    if not isinstance(contract, dict):
        raise AssertionError("witness-first compiler omitted composition role identifiers")
    role_ids = contract.get("role_ids")
    if not isinstance(role_ids, dict):
        raise AssertionError("witness-first compiler omitted named equipment roles")
    graph = graph.model_copy(
        update={
            "metadata": {
                **graph.metadata,
                "witness_first_contract": {
                    "schema_version": "witness-first-v1",
                    "requested_route_count": spec.route_count,
                    "target_answer": spec.target_answer,
                    "achieved_route_count": directed_route_count(network),
                    "requested_equipment_count": [
                        spec.min_equipment_count,
                        spec.max_equipment_count,
                    ],
                    "achieved_equipment_count": achieved_equipment,
                    "requested_parallel_depth": [
                        spec.min_parallel_depth,
                        spec.max_parallel_depth,
                    ],
                    "achieved_parallel_depth": achieved_depth,
                    "seed": spec.seed,
                    "role_ids": {
                        name: role_ids[name]
                        for name in (
                            "witness_required",
                            "witness_exclusion_x",
                            "witness_exclusion_y",
                        )
                    },
                    "construction": (
                        "required route through both excluded branches plus an exclusion-free required route"
                        if spec.target_answer
                        else "required-route pair and required-free alternatives"
                    )
                    + "; serial equipment padding",
                },
            }
        }
    )
    return graph


def _append_equipment(network: Network, equipment: Equipment) -> Network:
    return (
        Serial((*network.parts, equipment))
        if isinstance(network, Serial)
        else Serial((network, equipment))
    )


def _random_equipment(rng: random.Random, key: str, role: str) -> Equipment:
    return Equipment(
        key,
        rng.choice(
            (
                ComponentType.PUMP,
                ComponentType.VESSEL,
                ComponentType.VALVE,
                ComponentType.EXCHANGER,
            )
        ),
        role,
    )


def _vary_nested_diagnostic_tree(rng: random.Random) -> Network:
    """Vary branch compositions while preserving role anchors and route count."""
    root = nested_diagnostic_tree()
    assert isinstance(root, Serial) and len(root.parts) == 3
    shared_feed, alternatives, shared_exclusion = root.parts
    assert isinstance(alternatives, Parallel)
    outer_bypass, required_branch = alternatives.branches
    assert isinstance(required_branch, Serial) and len(required_branch.parts) == 2
    required, nested = required_branch.parts
    assert isinstance(nested, Parallel)

    if rng.randrange(2):
        outer_bypass = _append_equipment(
            outer_bypass,
            _random_equipment(rng, "outer_bypass_extra", "outer bypass route"),
        )
    nested_branches = list(nested.branches)
    for index, branch in enumerate(nested_branches):
        if rng.randrange(2):
            nested_branches[index] = _append_equipment(
                branch,
                _random_equipment(rng, f"nested_extra_{index}", f"nested branch {index + 1}"),
            )
    rng.shuffle(nested_branches)
    nested = Parallel(tuple(nested_branches))
    required_branch = Serial((required, nested))
    branches = [outer_bypass, required_branch]
    rng.shuffle(branches)
    alternatives = Parallel(tuple(branches))
    shared_parts: list[Network] = [shared_feed]
    if rng.randrange(2):
        shared_parts.append(_random_equipment(rng, "shared_extra", "shared process route"))
    shared_parts.extend((alternatives, shared_exclusion))
    tree = Serial(tuple(shared_parts))
    if directed_route_count(tree) != 3 or composition_depth(tree) != 2:
        raise ValueError("randomized nested production did not preserve its route contract")
    return tree


def build_nested_diagnostic_network(base: int, rng: random.Random) -> DiagramGraph:
    """Build a seeded variable three-route network with nested branching.

    Role anchors remain stable for executable questions, while branch lengths,
    equipment types, branch ordering and shared equipment vary with ``rng``.
    """
    network = _vary_nested_diagnostic_tree(rng)
    if composition_depth(network) != 2 or directed_route_count(network) != 3:
        raise ValueError("nested diagnostic composition failed its declared structural contract")
    graph = compile_process_network(network, base, production="nested_serial_parallel_v2")
    return _randomize_composition_tags(graph, rng.getrandbits(64))
