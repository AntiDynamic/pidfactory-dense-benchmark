"""Bounded, typed graph-rewrite operators for educational P&ID schematics.

The original six reviewed seed motifs in :mod:`pidfactory.domain.patterns`
remain the legacy starting points. `expanded_v2` adds two separately versioned
motifs and an equipment-stage production. Every operator declares preconditions
in domain terms, records a machine-checkable history entry, and is rejected if
postconditions fail.

The operators are *synthetic drawing* productions. They never claim that an
arbitrary process plant may legally be re-piped: each rule only touches typed
ports that are legal for that module, and every resulting graph is revalidated
by the normal pipeline before acceptance.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from pidfactory.canonical import canonical_hash
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.schema import (
    Component,
    ComponentType,
    Connection,
    DiagramGraph,
    EdgeKind,
    Endpoint,
    Junction,
    Port,
    PortMedium,
    PortRole,
)

RULE_PROFILE = "educational_synthetic_v1"
OPERATOR_VERSION = "1.0.0"


def _tag_suffix(seed: int, attempt_index: int, rewrite_index: int) -> str:
    """Stable nonsequential tag code; no visible attempt/retry counter leakage."""
    return canonical_hash([seed, attempt_index, "tag", rewrite_index])[:4].upper()


class RewriteRecord(BaseModel):
    """Immutable provenance for one attempted rewrite."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    operator: str
    operator_version: str = OPERATOR_VERSION
    seed: int
    attempt_index: int
    rewrite_index: int
    rule_profile: str = RULE_PROFILE
    parameters: dict[str, object] = Field(default_factory=dict)
    source_graph_hash: str
    destination_graph_hash: str
    added_component_ids: tuple[str, ...] = ()
    added_junction_ids: tuple[str, ...] = ()
    added_connection_ids: tuple[str, ...] = ()
    removed_component_ids: tuple[str, ...] = ()
    removed_connection_ids: tuple[str, ...] = ()
    precondition_checks: tuple[str, ...] = ()
    postcondition_checks: tuple[str, ...] = ()
    engineering_assumptions: tuple[str, ...] = ()
    status: Literal["accepted", "rejected"] = "accepted"
    rejection_reason: str = ""


@dataclass(frozen=True)
class RewriteOutcome:
    """Result of one bounded rewrite attempt."""

    record: RewriteRecord
    graph: DiagramGraph | None
    rejection_reason: str = ""


@dataclass(frozen=True)
class ComposedGraph:
    """A seed graph plus accepted rewrite provenance."""

    graph: DiagramGraph
    rewrite_history: tuple[RewriteRecord, ...]
    rejected_attempts: tuple[RewriteRecord, ...]

    def operator_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for record in self.rewrite_history:
            counts[record.operator] = counts.get(record.operator, 0) + 1
        return dict(sorted(counts.items()))


def _port(component_id: str, suffix: str, role: PortRole, medium: PortMedium, side: str) -> Port:
    return Port(
        id=f"{component_id}.{suffix}",
        component_id=component_id,
        role=role,
        medium=medium,
        side=side,  # type: ignore[arg-type]
    )


def _port_endpoint(port_id: str) -> Endpoint:
    return Endpoint(kind="port", id=port_id)


def _junction_endpoint(junction_id: str) -> Endpoint:
    return Endpoint(kind="junction", id=junction_id)


def _pipe(edge_id: str, source: Endpoint, target: Endpoint, service: str = "process") -> Connection:
    return Connection(
        id=edge_id, kind=EdgeKind.PROCESS_PIPE, source=source, target=target, service=service
    )


def _link(edge_id: str, source: Endpoint, target: Endpoint) -> Connection:
    return Connection(
        id=edge_id,
        kind=EdgeKind.MEASUREMENT_LINK,
        source=source,
        target=target,
        design_direction=False,
        service="measurement",
    )


def _signal(edge_id: str, source: Endpoint, target: Endpoint) -> Connection:
    return Connection(
        id=edge_id,
        kind=EdgeKind.CONTROL_SIGNAL,
        source=source,
        target=target,
        service="control",
    )


def _ids(graph: DiagramGraph) -> set[str]:
    result = {component.id for component in graph.components}
    result.update(junction.id for junction in graph.junctions)
    result.update(connection.id for connection in graph.connections)
    result.update(port.id for port in graph.port_map().values())
    return result


def _new_id(used: set[str], prefix: str) -> str:
    index = 1
    while f"{prefix}{index:02d}" in used:
        index += 1
    value = f"{prefix}{index:02d}"
    used.add(value)
    return value


def _hints(graph: DiagramGraph) -> dict[str, tuple[float, float]]:
    raw = graph.metadata.get("layout_hints", {})
    if not isinstance(raw, dict):
        return {}
    result: dict[str, tuple[float, float]] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, (list, tuple)) and len(value) == 2:
            result[key] = (float(value[0]), float(value[1]))
    return result


def _waypoints(graph: DiagramGraph) -> dict[str, list[list[float]]]:
    raw = graph.metadata.get("route_waypoints", {})
    if not isinstance(raw, dict):
        return {}
    result: dict[str, list[list[float]]] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, list):
            points: list[list[float]] = []
            for item in value:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    points.append([float(item[0]), float(item[1])])
            result[key] = points
    return result


def _metadata(
    graph: DiagramGraph,
    *,
    component_ids: set[str],
    junction_ids: set[str],
    connection_ids: set[str],
    positions: dict[str, tuple[float, float]],
    extra_waypoints: dict[str, list[list[float]]] | None = None,
) -> dict[str, object]:
    hints = dict(_hints(graph))
    hints.update({key: (x, y) for key, (x, y) in positions.items()})
    # Drop hints for removed nodes so no stale geometry survives a rewrite.
    live_hints = {
        key: value for key, value in hints.items() if key in component_ids or key in junction_ids
    }
    waypoints = {key: value for key, value in _waypoints(graph).items() if key in connection_ids}
    if extra_waypoints:
        waypoints.update(extra_waypoints)
    return {**graph.metadata, "layout_hints": live_hints, "route_waypoints": waypoints}


def _record(
    *,
    graph: DiagramGraph,
    operator: str,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
    parameters: dict[str, object],
    preconditions: Sequence[str],
    assumptions: Sequence[str] | str,
) -> RewriteRecord:
    normalized_assumptions = (assumptions,) if isinstance(assumptions, str) else tuple(assumptions)
    return RewriteRecord(
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters=parameters,
        source_graph_hash=semantic_graph_hash(graph),
        destination_graph_hash=semantic_graph_hash(graph),
        precondition_checks=tuple(preconditions),
        engineering_assumptions=normalized_assumptions,
    )


def _reject(record: RewriteRecord, reason: str) -> RewriteOutcome:
    return RewriteOutcome(
        record=record.model_copy(update={"status": "rejected", "rejection_reason": reason}),
        graph=None,
        rejection_reason=reason,
    )


def _accept(
    *,
    graph: DiagramGraph,
    record: RewriteRecord,
    added_components: Sequence[Component] = (),
    added_junctions: Sequence[Junction] = (),
    added_connections: Sequence[Connection] = (),
    removed_components: Sequence[str] = (),
    removed_connections: Sequence[str] = (),
) -> RewriteOutcome:
    candidate = graph.with_computed_occupancy()
    checks: list[str] = []
    all_ids = (
        [component.id for component in candidate.components]
        + [junction.id for junction in candidate.junctions]
        + [connection.id for connection in candidate.connections]
    )
    if len(all_ids) != len(set(all_ids)):
        return _reject(record, "duplicate_id_after_rewrite")
    checks.append("unique_ids")
    port_ids = [port.id for port in candidate.port_map().values()]
    if len(port_ids) != len(set(port_ids)):
        return _reject(record, "duplicate_port_id_after_rewrite")
    known_endpoints = set(candidate.port_map()) | set(candidate.junction_map())
    if any(
        endpoint.id not in known_endpoints
        for connection in candidate.connections
        for endpoint in (connection.source, connection.target)
    ):
        return _reject(record, "dangling_endpoint_after_rewrite")
    checks.append("no_dangling_endpoints")
    counts = {
        port.id: sum(
            1
            for connection in candidate.connections
            for endpoint in (connection.source, connection.target)
            if endpoint.kind == "port" and endpoint.id == port.id
        )
        for port in candidate.port_map().values()
    }
    if any(port.occupancy != counts[port.id] for port in candidate.port_map().values()):
        return _reject(record, "port_occupancy_mismatch_after_rewrite")
    checks.append("port_occupancy_matches_connections")
    final_record = record.model_copy(
        update={
            "destination_graph_hash": semantic_graph_hash(candidate),
            "added_component_ids": tuple(item.id for item in added_components),
            "added_junction_ids": tuple(item.id for item in added_junctions),
            "added_connection_ids": tuple(item.id for item in added_connections),
            "removed_component_ids": tuple(removed_components),
            "removed_connection_ids": tuple(removed_connections),
            "postcondition_checks": tuple(checks),
        }
    )
    return RewriteOutcome(record=final_record, graph=candidate)


def _process_edges_between_components(graph: DiagramGraph) -> list[Connection]:
    result: list[Connection] = []
    for connection in graph.connections:
        if connection.kind is not EdgeKind.PROCESS_PIPE:
            continue
        if connection.source.kind != "port" or connection.target.kind != "port":
            continue
        source_port = graph.port_map().get(connection.source.id)
        target_port = graph.port_map().get(connection.target.id)
        if source_port is None or target_port is None:
            continue
        if (
            source_port.role is not PortRole.PROCESS_OUT
            or target_port.role is not PortRole.PROCESS_IN
        ):
            continue
        result.append(connection)
    return result


def _base_record(
    *,
    graph: DiagramGraph,
    operator: str,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
    parameters: dict[str, object],
    preconditions: Sequence[str],
    assumptions: Sequence[str] | str,
) -> RewriteRecord:
    return _record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters=parameters,
        preconditions=preconditions,
        assumptions=assumptions,
    )


def insert_inline_isolation_valve(
    graph: DiagramGraph,
    *,
    rng: random.Random,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
) -> RewriteOutcome:
    """Split one legal process pipe with a two-port isolation valve."""
    operator = "insert_inline_isolation_valve"
    record = _base_record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters={},
        preconditions=(
            "edge.kind == process_pipe",
            "source.role == process_out",
            "target.role == process_in",
        ),
        assumptions=("Inline isolation valve inserted on a depicted pipe; no valve state implied."),
    )
    hints = _hints(graph)
    candidates = [
        connection
        for connection in _process_edges_between_components(graph)
        if graph.endpoint_owner_id(connection.source) in hints
        and graph.endpoint_owner_id(connection.target) in hints
        and graph.endpoint_owner_id(connection.source) != graph.endpoint_owner_id(connection.target)
    ]
    if not candidates:
        return _reject(record, "no_legal_inline_process_edge")
    edge = rng.choice(sorted(candidates, key=lambda item: item.id))
    source_owner = graph.endpoint_owner_id(edge.source)
    target_owner = graph.endpoint_owner_id(edge.target)
    sx, sy = hints[source_owner]
    tx, ty = hints[target_owner]
    used = _ids(graph)
    valve_id = _new_id(used, "XVRW")
    tag = f"XV-RW{_tag_suffix(seed, attempt_index, rewrite_index)}"
    valve = Component(
        id=valve_id,
        type=ComponentType.VALVE,
        tag=tag,
        ports=(
            _port(valve_id, "in", PortRole.PROCESS_IN, PortMedium.PROCESS, "left"),
            _port(valve_id, "out", PortRole.PROCESS_OUT, PortMedium.PROCESS, "right"),
        ),
        role="isolation valve",
        attributes={"current_state": "unknown"},
    )
    first = _pipe(_new_id(used, "LW"), edge.source, _port_endpoint(f"{valve_id}.in"))
    second = _pipe(_new_id(used, "LW"), _port_endpoint(f"{valve_id}.out"), edge.target)
    new_connections = (
        *tuple(connection for connection in graph.connections if connection.id != edge.id),
        first,
        second,
    )
    new_metadata = _metadata(
        graph,
        component_ids={item.id for item in graph.components} | {valve_id},
        junction_ids=set(graph.junction_map()),
        connection_ids={item.id for item in new_connections},
        positions={valve_id: ((sx + tx) / 2, (sy + ty) / 2)},
    )
    candidate = graph.model_copy(
        update={
            "components": (*graph.components, valve),
            "connections": new_connections,
            "metadata": new_metadata,
            "assumptions": (*graph.assumptions, *record.engineering_assumptions),
        }
    )
    final_record = record.model_copy(
        update={
            "parameters": {"edge_id": edge.id, "valve_id": valve_id, "tag": tag},
            "destination_graph_hash": semantic_graph_hash(candidate.with_computed_occupancy()),
        }
    )
    return _accept(
        graph=candidate,
        record=final_record,
        added_components=(valve,),
        added_connections=(first, second),
        removed_connections=(edge.id,),
    )


def insert_equipment_stage(
    graph: DiagramGraph,
    *,
    rng: random.Random,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
) -> RewriteOutcome:
    """Replace a direct process-pipe edge with one typed equipment stage."""
    operator = "insert_equipment_stage"
    record = _base_record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters={},
        preconditions=(
            "process pipe directly joins PROCESS_OUT to PROCESS_IN component ports",
            "source and target components have layout hints",
            "component limit permits one addition",
        ),
        assumptions=(
            "Inserted item is a schematic equipment symbol for topology reasoning only.",
            "No equipment duty, sizing, state, or design suitability is implied.",
        ),
    )
    hints = _hints(graph)
    candidates = [
        edge
        for edge in _process_edges_between_components(graph)
        if edge.source.kind == "port"
        and edge.target.kind == "port"
        and graph.endpoint_owner_id(edge.source) in hints
        and graph.endpoint_owner_id(edge.target) in hints
    ]
    if not candidates:
        return _reject(record, "no_compatible_component_to_component_process_edge")
    edge = rng.choice(sorted(candidates, key=lambda item: item.id))
    source_role = graph.port_map()[edge.source.id].role
    target_role = graph.port_map()[edge.target.id].role
    if source_role is not PortRole.PROCESS_OUT or target_role is not PortRole.PROCESS_IN:
        return _reject(record, "incompatible_process_port_roles")
    source_id = graph.endpoint_owner_id(edge.source)
    target_id = graph.endpoint_owner_id(edge.target)
    sx, sy = hints[source_id]
    tx, ty = hints[target_id]
    adjacency: dict[str, set[str]] = {}
    for connection in graph.connections:
        if connection.kind is EdgeKind.PROCESS_PIPE:
            adjacency.setdefault(graph.endpoint_owner_id(connection.source), set()).add(
                graph.endpoint_owner_id(connection.target)
            )
    downstream = {target_id}
    pending = [target_id]
    while pending:
        current = pending.pop()
        for neighbor in adjacency.get(current, set()):
            if neighbor not in downstream:
                downstream.add(neighbor)
                pending.append(neighbor)
    shift = 150.0
    shifted_positions = {
        node_id: (x + shift, y) for node_id, (x, y) in hints.items() if node_id in downstream
    }
    used = _ids(graph)
    component_id = _new_id(used, "EQRW")
    # Alternate a vessel and a simplified single-circuit exchanger by stable
    # rewrite index so composition is reproducible and has typed variation.
    if rewrite_index % 2 == 0:
        component = Component(
            id=component_id,
            type=ComponentType.VESSEL,
            tag=f"V-RW{_tag_suffix(seed, attempt_index, rewrite_index)}",
            ports=(
                _port(component_id, "in", PortRole.PROCESS_IN, PortMedium.PROCESS, "left"),
                _port(component_id, "out", PortRole.PROCESS_OUT, PortMedium.PROCESS, "right"),
            ),
            role="buffer vessel",
        )
    else:
        component = Component(
            id=component_id,
            type=ComponentType.EXCHANGER,
            tag=f"E-RW{_tag_suffix(seed, attempt_index, rewrite_index)}",
            ports=(
                _port(component_id, "in", PortRole.PROCESS_IN, PortMedium.PROCESS, "left"),
                _port(component_id, "out", PortRole.PROCESS_OUT, PortMedium.PROCESS, "right"),
            ),
            role="single-circuit schematic exchanger",
            attributes={"circuits": "1-simplified"},
        )
    first = _pipe(
        _new_id(used, "LW"), edge.source, _port_endpoint(f"{component_id}.in"), edge.service
    )
    second = _pipe(
        _new_id(used, "LW"), _port_endpoint(f"{component_id}.out"), edge.target, edge.service
    )
    new_connections = (
        *tuple(item for item in graph.connections if item.id != edge.id),
        first,
        second,
    )
    stage_position = ((sx + tx + shift) / 2, (sy + ty) / 2)
    positions = {**shifted_positions, component_id: stage_position}
    new_metadata = _metadata(
        graph,
        component_ids={item.id for item in graph.components} | {component_id},
        junction_ids=set(graph.junction_map()),
        connection_ids={item.id for item in new_connections},
        positions=positions,
    )
    raw_waypoints = _waypoints(graph)
    original_connections = graph.connection_map()
    retained_waypoints: dict[str, list[list[float]]] = {}
    for connection_id, points in raw_waypoints.items():
        if connection_id not in {item.id for item in new_connections}:
            continue
        original = original_connections.get(connection_id)
        affected = original is not None and (
            graph.endpoint_owner_id(original.source) in downstream
            or graph.endpoint_owner_id(original.target) in downstream
        )
        retained_waypoints[connection_id] = [
            [x + shift if affected and x >= tx else x, y] for x, y in points
        ]
    new_metadata["route_waypoints"] = retained_waypoints
    candidate = graph.model_copy(
        update={
            "components": (*graph.components, component),
            "connections": new_connections,
            "metadata": new_metadata,
            "assumptions": (*graph.assumptions, *record.engineering_assumptions),
        }
    )
    record = record.model_copy(
        update={
            "parameters": {
                "edge_id": edge.id,
                "component_id": component_id,
                "component_type": component.type.value,
            },
            "destination_graph_hash": semantic_graph_hash(candidate.with_computed_occupancy()),
        }
    )
    return _accept(
        graph=candidate,
        record=record,
        added_components=(component,),
        added_connections=(first, second),
        removed_connections=(edge.id,),
    )


def insert_measurement_association(
    graph: DiagramGraph,
    *,
    rng: random.Random,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
) -> RewriteOutcome:
    """Attach a pressure transmitter to a free, typed measurement port."""
    operator = "insert_measurement_association"
    record = _base_record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters={},
        preconditions=("port.role == measurement", "port.occupancy == 0", "owner has layout hint"),
        assumptions=("Dotted measurement link added to an unoccupied typed measurement port."),
    )
    hints = _hints(graph)
    candidates: list[tuple[Component, Port]] = []
    for component in graph.components:
        if component.id not in hints:
            continue
        for port in component.ports:
            if port.role is PortRole.MEASUREMENT and port.occupancy == 0:
                candidates.append((component, port))
    if not candidates:
        return _reject(record, "no_free_measurement_port")
    owner, port = rng.choice(sorted(candidates, key=lambda item: (item[0].id, item[1].id)))
    used = _ids(graph)
    transmitter_id = _new_id(used, "PTRW")
    tag = f"PT-RW{_tag_suffix(seed, attempt_index, rewrite_index)}"
    transmitter = Component(
        id=transmitter_id,
        type=ComponentType.PRESSURE_TRANSMITTER,
        tag=tag,
        ports=(
            _port(transmitter_id, "meas", PortRole.MEASUREMENT, PortMedium.SIGNAL, "bottom"),
            _port(transmitter_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "right"),
        ),
        role="pressure transmitter",
    )
    link = _link(
        _new_id(used, "MW"), _port_endpoint(port.id), _port_endpoint(f"{transmitter_id}.meas")
    )
    new_connections = (*graph.connections, link)
    ox, oy = hints[owner.id]
    new_metadata = _metadata(
        graph,
        component_ids={item.id for item in graph.components} | {transmitter_id},
        junction_ids=set(graph.junction_map()),
        connection_ids={item.id for item in new_connections},
        positions={transmitter_id: (ox, max(120.0, oy - 190.0))},
    )
    candidate = graph.model_copy(
        update={
            "components": (*graph.components, transmitter),
            "connections": new_connections,
            "metadata": new_metadata,
            "assumptions": (*graph.assumptions, *record.engineering_assumptions),
        }
    )
    final_record = record.model_copy(
        update={
            "parameters": {
                "owner_id": owner.id,
                "measurement_port_id": port.id,
                "transmitter_id": transmitter_id,
                "tag": tag,
            },
            "destination_graph_hash": semantic_graph_hash(candidate.with_computed_occupancy()),
        }
    )
    return _accept(
        graph=candidate,
        record=final_record,
        added_components=(transmitter,),
        added_connections=(link,),
    )


def insert_inline_control_valve(
    graph: DiagramGraph,
    *,
    rng: random.Random,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
) -> RewriteOutcome:
    """Split a process pipe with a control valve whose signal port is free."""
    operator = "insert_inline_control_valve"
    record = _base_record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters={},
        preconditions=("legal process pipe", "no existing junction on the split"),
        assumptions=("Control valve symbol inserted symbolically; no control tuning implied."),
    )
    hints = _hints(graph)
    candidates = [
        connection
        for connection in _process_edges_between_components(graph)
        if graph.endpoint_owner_id(connection.source) in hints
        and graph.endpoint_owner_id(connection.target) in hints
        and graph.endpoint_owner_id(connection.source) != graph.endpoint_owner_id(connection.target)
    ]
    if not candidates:
        return _reject(record, "no_legal_inline_process_edge")
    edge = rng.choice(sorted(candidates, key=lambda item: item.id))
    source_owner = graph.endpoint_owner_id(edge.source)
    target_owner = graph.endpoint_owner_id(edge.target)
    sx, sy = hints[source_owner]
    tx, ty = hints[target_owner]
    used = _ids(graph)
    valve_id = _new_id(used, "CVVW")
    tag = f"CV-RW{_tag_suffix(seed, attempt_index, rewrite_index)}"
    valve = Component(
        id=valve_id,
        type=ComponentType.CONTROL_VALVE,
        tag=tag,
        ports=(
            _port(valve_id, "in", PortRole.PROCESS_IN, PortMedium.PROCESS, "left"),
            _port(valve_id, "out", PortRole.PROCESS_OUT, PortMedium.PROCESS, "right"),
            _port(valve_id, "signal", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "top"),
        ),
        role="control valve",
        attributes={"current_state": "unknown"},
    )
    first = _pipe(_new_id(used, "LW"), edge.source, _port_endpoint(f"{valve_id}.in"))
    second = _pipe(_new_id(used, "LW"), _port_endpoint(f"{valve_id}.out"), edge.target)
    new_connections = (
        *tuple(connection for connection in graph.connections if connection.id != edge.id),
        first,
        second,
    )
    new_metadata = _metadata(
        graph,
        component_ids={item.id for item in graph.components} | {valve_id},
        junction_ids=set(graph.junction_map()),
        connection_ids={item.id for item in new_connections},
        positions={valve_id: ((sx + tx) / 2, (sy + ty) / 2)},
    )
    candidate = graph.model_copy(
        update={
            "components": (*graph.components, valve),
            "connections": new_connections,
            "metadata": new_metadata,
            "assumptions": (*graph.assumptions, *record.engineering_assumptions),
        }
    )
    final_record = record.model_copy(
        update={
            "parameters": {"edge_id": edge.id, "valve_id": valve_id, "tag": tag},
            "destination_graph_hash": semantic_graph_hash(candidate.with_computed_occupancy()),
        }
    )
    return _accept(
        graph=candidate,
        record=final_record,
        added_components=(valve,),
        added_connections=(first, second),
        removed_connections=(edge.id,),
    )


def attach_control_loop(
    graph: DiagramGraph,
    *,
    rng: random.Random,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
) -> RewriteOutcome:
    """Connect a free transmitter output to a free control-valve input via a controller."""
    operator = "attach_control_loop"
    record = _base_record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters={},
        preconditions=("free signal_out", "free control-valve signal_in", "distinct owners"),
        assumptions=("Symbolic control loop; no controller tuning or plant state is inferred."),
    )
    hints = _hints(graph)
    transmitters: list[tuple[Component, Port]] = []
    valves: list[tuple[Component, Port]] = []
    for component in graph.components:
        if component.id not in hints:
            continue
        for port in component.ports:
            if port.role is PortRole.SIGNAL_OUT and port.occupancy == 0:
                transmitters.append((component, port))
            if (
                component.type is ComponentType.CONTROL_VALVE
                and port.role is PortRole.SIGNAL_IN
                and port.occupancy == 0
            ):
                valves.append((component, port))
    if not transmitters or not valves:
        return _reject(record, "no_free_control_endpoints")
    transmitter, tx_port = rng.choice(sorted(transmitters, key=lambda item: item[0].id))
    valve, valve_port = rng.choice(sorted(valves, key=lambda item: item[0].id))
    if transmitter.id == valve.id:
        return _reject(record, "control_endpoints_share_owner")
    used = _ids(graph)
    controller_id = _new_id(used, "PICRW")
    tag = f"PIC-RW{_tag_suffix(seed, attempt_index, rewrite_index)}"
    controller = Component(
        id=controller_id,
        type=ComponentType.CONTROLLER,
        tag=tag,
        ports=(
            _port(controller_id, "in", PortRole.SIGNAL_IN, PortMedium.SIGNAL, "left"),
            _port(controller_id, "out", PortRole.SIGNAL_OUT, PortMedium.SIGNAL, "right"),
        ),
        role="indicating controller",
    )
    first = _signal(
        _new_id(used, "SW"), _port_endpoint(tx_port.id), _port_endpoint(f"{controller_id}.in")
    )
    second = _signal(
        _new_id(used, "SW"), _port_endpoint(f"{controller_id}.out"), _port_endpoint(valve_port.id)
    )
    new_connections = (*graph.connections, first, second)
    px, py = hints[transmitter.id]
    vx, vy = hints[valve.id]
    new_metadata = _metadata(
        graph,
        component_ids={item.id for item in graph.components} | {controller_id},
        junction_ids=set(graph.junction_map()),
        connection_ids={item.id for item in new_connections},
        positions={controller_id: ((px + vx) / 2, max(105.0, min(py, vy) - 60.0))},
    )
    candidate = graph.model_copy(
        update={
            "components": (*graph.components, controller),
            "connections": new_connections,
            "metadata": new_metadata,
            "assumptions": (*graph.assumptions, *record.engineering_assumptions),
        }
    )
    final_record = record.model_copy(
        update={
            "parameters": {
                "transmitter_id": transmitter.id,
                "signal_port_id": tx_port.id,
                "valve_id": valve.id,
                "controller_id": controller_id,
                "tag": tag,
            },
            "destination_graph_hash": semantic_graph_hash(candidate.with_computed_occupancy()),
        }
    )
    return _accept(
        graph=candidate,
        record=final_record,
        added_components=(controller,),
        added_connections=(first, second),
    )


def insert_valve_bypass(
    graph: DiagramGraph,
    *,
    rng: random.Random,
    seed: int,
    attempt_index: int,
    rewrite_index: int,
) -> RewriteOutcome:
    """Replace one process pipe with an explicit two-route valve bypass."""
    operator = "insert_valve_bypass"
    record = _base_record(
        graph=graph,
        operator=operator,
        seed=seed,
        attempt_index=attempt_index,
        rewrite_index=rewrite_index,
        parameters={},
        preconditions=(
            "legal process pipe between two components",
            "no existing bypass route",
            "both owners have layout hints",
        ),
        assumptions=(
            "Bypass is a depicted alternative route only; no valve open/closed state is implied.",
            "Both routes join at an explicit merge junction.",
        ),
    )
    if any(connection.service == "bypass route" for connection in graph.connections):
        return _reject(record, "bypass_already_present")
    hints = _hints(graph)
    candidates = [
        connection
        for connection in _process_edges_between_components(graph)
        if graph.endpoint_owner_id(connection.source) in hints
        and graph.endpoint_owner_id(connection.target) in hints
        and graph.endpoint_owner_id(connection.source) != graph.endpoint_owner_id(connection.target)
    ]
    if not candidates:
        return _reject(record, "no_legal_bypass_edge")
    edge = rng.choice(sorted(candidates, key=lambda item: item.id))
    source_owner = graph.endpoint_owner_id(edge.source)
    target_owner = graph.endpoint_owner_id(edge.target)
    sx, sy = hints[source_owner]
    tx, ty = hints[target_owner]
    tee_x = sx + (tx - sx) * 0.30
    merge_x = sx + (tx - sx) * 0.72
    main_x = sx + (tx - sx) * 0.50
    bypass_y = min(sy, ty) - 165.0
    if bypass_y < 115.0:
        return _reject(record, "bypass_lane_out_of_bounds")
    used = _ids(graph)
    tee_id = _new_id(used, "JWRWT")
    merge_id = _new_id(used, "JWRWM")
    main_valve_id = _new_id(used, "XVRWM")
    bypass_valve_id = _new_id(used, "XVRWB")
    if graph.metadata.get("marker_label_scheme") == "diagnostic_neutral_v1":
        used_tags = {junction.tag for junction in graph.junctions}

        def marker_tag(role: str) -> str:
            suffix = (
                1000
                + int(
                    canonical_hash([seed, attempt_index, rewrite_index, role, "junction-label"])[
                        :12
                    ],
                    16,
                )
                % 9000
            )
            while f"M-{suffix}" in used_tags:
                suffix = 1000 + (suffix - 999) % 9000
            value = f"M-{suffix}"
            used_tags.add(value)
            return value

        tee_tag = marker_tag("tee")
        merge_tag = marker_tag("merge")
    else:
        tee_tag = f"JW-RW{_tag_suffix(seed, attempt_index, rewrite_index)}a"
        merge_tag = f"JW-RW{_tag_suffix(seed, attempt_index, rewrite_index)}b"
    main_tag = f"XV-RW{_tag_suffix(seed, attempt_index, rewrite_index)}m"
    bypass_tag = f"XV-RW{_tag_suffix(seed, attempt_index, rewrite_index)}p"
    junctions = (
        Junction(id=tee_id, tag=tee_tag, kind="tee"),
        Junction(id=merge_id, tag=merge_tag, kind="merge"),
    )

    def valve(component_id: str, tag_value: str) -> Component:
        return Component(
            id=component_id,
            type=ComponentType.VALVE,
            tag=tag_value,
            ports=(
                _port(component_id, "in", PortRole.PROCESS_IN, PortMedium.PROCESS, "left"),
                _port(component_id, "out", PortRole.PROCESS_OUT, PortMedium.PROCESS, "right"),
            ),
            role="isolation valve",
            attributes={"current_state": "unknown"},
        )

    main_valve = valve(main_valve_id, main_tag)
    bypass_valve = valve(bypass_valve_id, bypass_tag)
    connections = (
        _pipe(_new_id(used, "LW"), edge.source, _junction_endpoint(tee_id), "process"),
        _pipe(
            _new_id(used, "LW"),
            _junction_endpoint(tee_id),
            _port_endpoint(f"{main_valve_id}.in"),
            "main route",
        ),
        _pipe(
            _new_id(used, "LW"),
            _port_endpoint(f"{main_valve_id}.out"),
            _junction_endpoint(merge_id),
            "main route",
        ),
        _pipe(
            _new_id(used, "LW"),
            _junction_endpoint(tee_id),
            _port_endpoint(f"{bypass_valve_id}.in"),
            "bypass route",
        ),
        _pipe(
            _new_id(used, "LW"),
            _port_endpoint(f"{bypass_valve_id}.out"),
            _junction_endpoint(merge_id),
            "bypass route",
        ),
        _pipe(_new_id(used, "LW"), _junction_endpoint(merge_id), edge.target, "process"),
    )
    new_connections = (
        tuple(connection for connection in graph.connections if connection.id != edge.id)
        + connections
    )
    main_y = (sy + ty) / 2
    positions = {
        tee_id: (tee_x, main_y),
        merge_id: (merge_x, main_y),
        main_valve_id: (main_x, main_y),
        bypass_valve_id: (main_x, bypass_y),
    }
    waypoint_map = {
        connections[1].id: [[tee_x, main_y], [main_x - 45.0, main_y]],
        connections[2].id: [[main_x + 45.0, main_y], [merge_x, main_y]],
        connections[3].id: [[tee_x, bypass_y], [main_x - 45.0, bypass_y]],
        connections[4].id: [[main_x + 45.0, bypass_y], [merge_x, bypass_y]],
    }
    new_metadata = _metadata(
        graph,
        component_ids={item.id for item in graph.components} | {main_valve_id, bypass_valve_id},
        junction_ids=set(graph.junction_map()) | {tee_id, merge_id},
        connection_ids={item.id for item in new_connections},
        positions=positions,
        extra_waypoints=waypoint_map,
    )
    candidate = graph.model_copy(
        update={
            "components": (*graph.components, main_valve, bypass_valve),
            "junctions": (*graph.junctions, *junctions),
            "connections": new_connections,
            "metadata": new_metadata,
            "assumptions": (*graph.assumptions, *record.engineering_assumptions),
        }
    )
    final_record = record.model_copy(
        update={
            "parameters": {
                "edge_id": edge.id,
                "tee_id": tee_id,
                "merge_id": merge_id,
                "main_valve_id": main_valve_id,
                "bypass_valve_id": bypass_valve_id,
                "main_tag": main_tag,
                "bypass_tag": bypass_tag,
            },
            "destination_graph_hash": semantic_graph_hash(candidate.with_computed_occupancy()),
        }
    )
    return _accept(
        graph=candidate,
        record=final_record,
        added_components=(main_valve, bypass_valve),
        added_junctions=junctions,
        added_connections=connections,
        removed_connections=(edge.id,),
    )


OPERATORS: dict[str, Callable[..., RewriteOutcome]] = {
    "insert_inline_isolation_valve": insert_inline_isolation_valve,
    "insert_measurement_association": insert_measurement_association,
    "insert_inline_control_valve": insert_inline_control_valve,
    "attach_control_loop": attach_control_loop,
    "insert_valve_bypass": insert_valve_bypass,
}

LEGACY_OPERATORS: tuple[str, ...] = (
    "insert_inline_isolation_valve",
    "insert_measurement_association",
    "insert_inline_control_valve",
    "attach_control_loop",
    "insert_valve_bypass",
)
EXPANDED_OPERATORS: tuple[str, ...] = (*LEGACY_OPERATORS, "insert_equipment_stage")
OPERATORS["insert_equipment_stage"] = insert_equipment_stage


def apply_rewrites(
    graph: DiagramGraph,
    *,
    seed: int,
    attempt_index: int,
    steps: int,
    max_components: int = 16,
    operators: Sequence[str] = LEGACY_OPERATORS,
) -> ComposedGraph:
    """Apply bounded, deterministic rewrites; stop on first precondition failure."""
    current = graph
    accepted: list[RewriteRecord] = []
    rejected: list[RewriteRecord] = []
    unknown = sorted(set(operators) - set(OPERATORS))
    if unknown:
        raise ValueError(f"unknown rewrite operators: {unknown}")
    next_index = 0
    for rewrite_index in range(steps):
        if len(current.components) >= max_components:
            break
        rng = random.Random(
            int(canonical_hash([seed, attempt_index, "rewrite", rewrite_index]), 16)
        )
        applied = False
        candidates = list(operators)
        rng.shuffle(candidates)
        for operator in candidates:
            outcome = OPERATORS[operator](
                current,
                rng=rng,
                seed=seed,
                attempt_index=attempt_index,
                rewrite_index=next_index,
            )
            if outcome.graph is not None:
                if len(outcome.graph.components) > max_components:
                    rejected.append(
                        outcome.record.model_copy(
                            update={
                                "status": "rejected",
                                "rejection_reason": "component_limit_exceeded",
                            }
                        )
                    )
                    continue
                current = outcome.graph
                accepted.append(outcome.record)
                next_index += 1
                applied = True
                break
            rejected.append(outcome.record)
        if not applied:
            break
        # Dependency closure: once a transmitter and a free control-valve signal
        # port coexist, always try to complete the symbolic control loop. This is
        # recorded as its own typed rewrite, not hidden inside another operator.
        if "attach_control_loop" in operators and len(current.components) + 1 <= max_components:
            closure = OPERATORS["attach_control_loop"](
                current,
                rng=rng,
                seed=seed,
                attempt_index=attempt_index,
                rewrite_index=next_index,
            )
            if closure.graph is not None:
                current = closure.graph
                accepted.append(closure.record)
                next_index += 1
            else:
                rejected.append(closure.record)
    if accepted:
        suffix = canonical_hash([record.destination_graph_hash for record in accepted])[:8]
        current = current.model_copy(update={"id": f"{graph.id}-rw{suffix}"})
        accepted[-1] = accepted[-1].model_copy(
            update={"destination_graph_hash": semantic_graph_hash(current)}
        )
    metadata_history = [record.model_dump(mode="json") for record in accepted]
    metadata_rejected = [record.model_dump(mode="json") for record in rejected]
    current = current.model_copy(
        update={
            "metadata": {
                **current.metadata,
                "rewrite_history": metadata_history,
                "rewrite_rejected_attempts": metadata_rejected,
                "rule_profile": RULE_PROFILE,
            }
        }
    )
    return ComposedGraph(
        graph=current, rewrite_history=tuple(accepted), rejected_attempts=tuple(rejected)
    )


__all__ = [
    "OPERATORS",
    "ComposedGraph",
    "RewriteOutcome",
    "RewriteRecord",
    "apply_rewrites",
]
