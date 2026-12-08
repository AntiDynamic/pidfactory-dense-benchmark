"""Typed semantic schema for a synthetic P&ID graph.

The graph is deliberately independent of coordinates, SVG markup, question text,
and model outputs. Every reference is a stable string ID assigned by the generator.
"""

from __future__ import annotations

from collections import Counter
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ComponentType(StrEnum):
    COLUMN = "column"
    VESSEL = "vessel"
    PUMP = "pump"
    VALVE = "valve"
    CONTROL_VALVE = "control_valve"
    EXCHANGER = "exchanger"
    INLET = "inlet"
    OUTLET = "outlet"
    PRESSURE_TRANSMITTER = "pressure_transmitter"
    CONTROLLER = "controller"


class PortRole(StrEnum):
    PROCESS_IN = "process_in"
    PROCESS_OUT = "process_out"
    MEASUREMENT = "measurement"
    SIGNAL_IN = "signal_in"
    SIGNAL_OUT = "signal_out"
    UTILITY_IN = "utility_in"
    UTILITY_OUT = "utility_out"


class PortMedium(StrEnum):
    PROCESS = "process"
    SIGNAL = "signal"
    UTILITY = "utility"


class EdgeKind(StrEnum):
    PROCESS_PIPE = "process_pipe"
    UTILITY_PIPE = "utility_pipe"
    MEASUREMENT_LINK = "measurement_link"
    CONTROL_SIGNAL = "control_signal"


class PatternId(StrEnum):
    TRANSFER = "transfer"
    SPLIT_MERGE = "split_merge"
    BYPASS = "bypass"
    MEASUREMENT_CONTROL = "measurement_control"
    COMPETING_INSTRUMENTATION = "competing_instrumentation"
    DENSE_PROCESS_SHEET = "dense_process_sheet"
    INDUSTRIAL_DENSE = "industrial_dense_v1"
    INDUSTRIAL_DENSE_V2 = "industrial_dense_v2"
    INDUSTRIAL_DENSE_V3 = "industrial_dense_v3"
    INDUSTRIAL_SCALE_V1 = "industrial_scale_v1"
    INDUSTRIAL_REGION_NETWORK_V1 = "industrial_region_network_v1"
    INDUSTRIAL_REGION_NETWORK_V2 = "industrial_region_network_v2"
    INDUSTRIAL_REGION_NETWORK_V3 = "industrial_region_network_v3"
    INDUSTRIAL_REGION_NETWORK_V4 = "industrial_region_network_v4"
    INDUSTRIAL_MESH_EXPERIMENT_V1 = "industrial_mesh_experiment_v1"
    EXCHANGER_BYPASS = "exchanger_bypass"
    CROSSING = "crossing"
    MULTI_STAGE = "multi_stage"
    PARALLEL_EQUIPMENT = "parallel_equipment"
    SERIAL_CHAIN = "serial_chain"
    SHARED_PARALLEL = "shared_parallel"
    NESTED_NETWORK = "nested_network"


class QuestionFamily(StrEnum):
    COUNT = "count"
    TAG = "tag"
    DIRECT = "direct"
    PATH = "path"
    BYPASS = "bypass"
    BRANCH = "branch"
    INSTRUMENT = "instrument"
    CONTROL = "control"
    CROSSING = "crossing"


class Port(BaseModel):
    """A typed connection point owned by exactly one component."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    component_id: str
    role: PortRole
    medium: PortMedium
    side: Literal["left", "right", "top", "bottom"] = "left"
    # Normalized position along the declared local side; 0 is the midpoint.
    # Distinct nonzero offsets allow multiple ports on one equipment side.
    offset: float = Field(default=0.0, ge=-0.45, le=0.45)
    circuit_id: str | None = Field(default=None, min_length=1)
    occupancy: int = Field(default=0, ge=0)


class InternalTransition(BaseModel):
    """An explicitly permitted traversal between ports inside one component."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    source_port_id: str
    target_port_id: str
    medium: PortMedium
    circuit_id: str


class Component(BaseModel):
    """A process or instrument item with explicit typed ports."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    type: ComponentType
    tag: str
    ports: tuple[Port, ...]
    role: str = ""
    attributes: dict[str, str] = Field(default_factory=dict)
    width: float | None = Field(default=None, gt=0, le=1000)
    height: float | None = Field(default=None, gt=0, le=1000)
    orientation: Literal[0, 90, 180, 270] = 0
    internal_transitions: tuple[InternalTransition, ...] = ()


class Junction(BaseModel):
    """A first-class process connection point; never inferred from a crossing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    tag: str
    kind: Literal["tee", "merge"] = "tee"
    medium: PortMedium = PortMedium.PROCESS


class Endpoint(BaseModel):
    """A connection endpoint resolving to a port or a first-class junction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["port", "junction"]
    id: str


class Connection(BaseModel):
    """A typed edge between two explicit endpoints."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    kind: EdgeKind
    source: Endpoint
    target: Endpoint
    design_direction: bool = True
    service: str = ""


class DiagramGraph(BaseModel):
    """Canonical semantic graph for one generated drawing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    pattern_id: PatternId
    schema_version: Literal["1.0", "2.0"] = "1.0"
    components: tuple[Component, ...]
    junctions: tuple[Junction, ...]
    connections: tuple[Connection, ...]
    assumptions: tuple[str, ...]
    profile: str
    legend_version: str
    layout_key: str = "base"
    metadata: dict[str, object] = Field(default_factory=dict)

    def component_map(self) -> dict[str, Component]:
        """Return components keyed by stable ID."""
        return {component.id: component for component in self.components}

    def port_map(self) -> dict[str, Port]:
        """Return all ports keyed by stable ID."""
        return {port.id: port for component in self.components for port in component.ports}

    def junction_map(self) -> dict[str, Junction]:
        """Return junctions keyed by stable ID."""
        return {junction.id: junction for junction in self.junctions}

    def connection_map(self) -> dict[str, Connection]:
        """Return connections keyed by stable ID."""
        return {connection.id: connection for connection in self.connections}

    def endpoint_owner_id(self, endpoint: Endpoint) -> str:
        """Resolve an endpoint to the component or junction that owns it."""
        if endpoint.kind == "junction":
            return endpoint.id
        port = self.port_map().get(endpoint.id)
        if port is None:
            return endpoint.id
        return port.component_id

    def with_computed_occupancy(self) -> DiagramGraph:
        """Return a copy whose port occupancy matches the saved connections.

        Occupancy is derived, not authored: a port's value is the number of
        connection endpoints that actually reference it. This makes typed port
        occupancy an independently checkable invariant after every rewrite.
        """
        counts = Counter(
            endpoint.id
            for connection in self.connections
            for endpoint in (connection.source, connection.target)
            if endpoint.kind == "port"
        )
        components = tuple(
            component.model_copy(
                update={
                    "ports": tuple(
                        port.model_copy(update={"occupancy": counts.get(port.id, 0)})
                        for port in component.ports
                    )
                }
            )
            for component in self.components
        )
        return self.model_copy(update={"components": components})

    def canonical_dict(self) -> dict[str, object]:
        """Return semantic content only, excluding layout and run provenance."""
        components = []
        for component in sorted(self.components, key=lambda item: item.id):
            data = component.model_dump(mode="json")
            if self.schema_version == "1.0":
                data.pop("width")
                data.pop("height")
                data.pop("orientation")
                data.pop("internal_transitions")
                for port in data["ports"]:
                    port.pop("offset")
                    port.pop("circuit_id")
            components.append(data)
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "pattern_id": self.pattern_id.value,
            "profile": self.profile,
            "legend_version": self.legend_version,
            "components": components,
            "junctions": [
                junction.model_dump(mode="json")
                for junction in sorted(self.junctions, key=lambda item: item.id)
            ],
            "connections": [
                connection.model_dump(mode="json")
                for connection in sorted(self.connections, key=lambda item: item.id)
            ],
            "assumptions": sorted(self.assumptions),
        }
