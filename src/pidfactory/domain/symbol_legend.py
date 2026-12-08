"""Project-owned, simplified P&ID symbol and line-style legend.

These are original educational glyph definitions. They are not copied standards
figures and do not establish ISO/ISA/DEXPI compliance.
"""

from __future__ import annotations

from typing import Literal

from pidfactory.domain.schema import ComponentType, EdgeKind

DRAWING_PROFILE = "synthetic_schematic_v1"
SYMBOL_LEGEND_VERSION = "pidfactory-legend-1.0"

EDGE_STYLE: dict[EdgeKind, dict[str, object]] = {
    EdgeKind.PROCESS_PIPE: {
        "stroke": "#111827",
        "width": 3.0,
        "dasharray": "",
        "legend": "Process pipe (solid)",
    },
    EdgeKind.UTILITY_PIPE: {
        "stroke": "#b45309",
        "width": 2.4,
        "dasharray": "10 4 2 4",
        "legend": "Utility line (amber dash-dot)",
    },
    EdgeKind.MEASUREMENT_LINK: {
        "stroke": "#15803d",
        "width": 2.0,
        "dasharray": "2 5",
        "legend": "Measurement link (green dotted)",
    },
    EdgeKind.CONTROL_SIGNAL: {
        "stroke": "#2563eb",
        "width": 2.0,
        "dasharray": "8 5",
        "legend": "Control signal (blue dashed)",
    },
}

COMPONENT_CAPTION: dict[ComponentType, str] = {
    ComponentType.COLUMN: "Separation column (simplified)",
    ComponentType.VESSEL: "Vessel",
    ComponentType.PUMP: "Pump",
    ComponentType.VALVE: "Valve",
    ComponentType.CONTROL_VALVE: "Control valve",
    ComponentType.EXCHANGER: "Exchanger",
    ComponentType.INLET: "Off-page process boundary (inlet)",
    ComponentType.OUTLET: "Off-page process boundary (outlet)",
    ComponentType.PRESSURE_TRANSMITTER: "Pressure transmitter",
    ComponentType.CONTROLLER: "Controller",
}

LEGEND_TEXT: tuple[str, ...] = (
    "Solid black: depicted process-pipe route",
    "Green dotted: measurement association",
    "Blue dashed: control signal",
    "Filled dot = connected junction",
    "Open circle = process-line crossing, NOT connected",
    "Different line styles remain separate at intersections",
    "Double bar = off-page process boundary; pipe ends at outer bar",
    "Design arrows show the declared drawing direction only",
    "SYNTHETIC — NOT FOR ENGINEERING USE",
)

CROSSING_MARKER: Literal["x"] = "x"
