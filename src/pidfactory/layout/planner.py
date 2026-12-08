"""Topology-aware, deterministic component placement from layout hints."""

from __future__ import annotations

from hashlib import sha256
from math import ceil

from pidfactory.domain.schema import Component, ComponentType, DiagramGraph
from pidfactory.errors import LayoutError
from pidfactory.layout.geometry import Point, Rect

COMPONENT_SIZE: dict[ComponentType, tuple[float, float]] = {
    ComponentType.COLUMN: (120.0, 220.0),
    ComponentType.VESSEL: (110.0, 90.0),
    ComponentType.PUMP: (78.0, 58.0),
    ComponentType.VALVE: (66.0, 46.0),
    ComponentType.CONTROL_VALVE: (76.0, 50.0),
    ComponentType.EXCHANGER: (110.0, 66.0),
    ComponentType.INLET: (70.0, 44.0),
    ComponentType.OUTLET: (70.0, 44.0),
    ComponentType.PRESSURE_TRANSMITTER: (56.0, 44.0),
    ComponentType.CONTROLLER: (62.0, 44.0),
}


def component_dimensions(component: Component) -> tuple[float, float]:
    """Return final axis-aligned bounds for an optionally sized component."""
    component_type = component.type
    width, height = COMPONENT_SIZE[component_type]
    width = component.width or width
    height = component.height or height
    if component.orientation in {90, 270}:
        return height, width
    return width, height


def _hints(graph: DiagramGraph) -> dict[str, tuple[float, float]]:
    raw = graph.metadata.get("layout_hints", {})
    if not isinstance(raw, dict):
        return {}
    result: dict[str, tuple[float, float]] = {}
    for key, value in raw.items():
        if isinstance(key, str) and isinstance(value, (list, tuple)) and len(value) == 2:
            result[key] = (float(value[0]), float(value[1]))
    return result


def adaptive_canvas_size(
    graph: DiagramGraph, *, canvas_width: int, canvas_height: int
) -> tuple[int, int]:
    """Expand the logical canvas for compositional hints instead of clamping them.

    This applies only to graphs with a composition contract. Their hints are
    absolute coordinates emitted by the tree compiler, so silently clamping a
    component center to a fixed canvas can reorder shared modules and force
    backward routes through unrelated branches.
    """
    if not isinstance(graph.metadata.get("composition_contract"), dict):
        return canvas_width, canvas_height
    hints = _hints(graph)
    if not hints:
        return canvas_width, canvas_height
    extents: list[tuple[float, float, float, float]] = []
    for component in graph.components:
        point = hints.get(component.id)
        if point is None:
            continue
        width, height = component_dimensions(component)
        # Reserve component glyph half-extents plus routing and label channels.
        label_half_width = max(50.0, len(component.tag) * 7.5)
        extents.append(
            (
                point[0] - max(width / 2, label_half_width) - 48,
                point[1] - height / 2 - 156,
                point[0] + max(width / 2, label_half_width) + 48,
                point[1] + height / 2 + 156,
            )
        )
    for junction in graph.junctions:
        point = hints.get(junction.id)
        if point is not None:
            extents.append((point[0] - 72, point[1] - 48, point[0] + 72, point[1] + 48))
    if not extents:
        return canvas_width, canvas_height
    required_width = max(canvas_width, ceil(max(item[2] for item in extents) + 8))
    required_height = max(canvas_height, ceil(max(item[3] for item in extents) + 8))
    # Keep enough logical height for the configured sheet aspect. Otherwise
    # the content frame cannot include the expanded width at raster aspect and
    # will crop boundary labels even though the geometry canvas itself fits.
    aspect_height = ceil(required_width * canvas_height / canvas_width * 1.02)
    required_height = max(required_height, aspect_height)
    return required_width, required_height


def _waypoints(graph: DiagramGraph) -> dict[str, tuple[tuple[float, float], ...]]:
    raw = graph.metadata.get("route_waypoints", {})
    if not isinstance(raw, dict):
        return {}
    result: dict[str, tuple[tuple[float, float], ...]] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, (list, tuple)):
            continue
        points: list[tuple[float, float]] = []
        for item in value:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                points.append((float(item[0]), float(item[1])))
        result[key] = tuple(points)
    return result


def is_mirrored(layout_key: str) -> bool:
    """Return whether a layout is the meaning-preserving mirrored variant."""
    return layout_key == "mirror"


def transform_y(y: float, canvas_height: float, layout_key: str) -> float:
    """Apply a layout-only vertical mirror."""
    return canvas_height - y if is_mirrored(layout_key) else y


def _layout_shift(layout_key: str) -> tuple[float, float]:
    """Deterministic bounded offset for alternate layouts; base/mirror are fixed."""
    if layout_key in {"base", "mirror"}:
        return (0.0, 0.0)
    digest = sha256(layout_key.encode("utf-8")).digest()
    return (float((digest[0] % 5) - 2) * 28.0, float((digest[1] % 5) - 2) * 22.0)


def _composition_y_shift(graph: DiagramGraph, *, canvas_height: float, layout_key: str) -> float:
    """Center composition hints in the usable canvas instead of pinning y=1000."""
    if not isinstance(graph.metadata.get("composition_contract"), dict):
        return 0.0
    values = [transform_y(point[1], canvas_height, layout_key) for point in _hints(graph).values()]
    if not values:
        return 0.0
    _, layout_shift_y = _layout_shift(layout_key)
    center = (min(values) + max(values)) / 2.0 + layout_shift_y
    # Keep a reserved footer for the project legend while centering the
    # network in the remaining sheet area.
    target_center = (canvas_height - 150.0) / 2.0
    return target_center - center


def _process_degree(graph: DiagramGraph) -> dict[str, int]:
    """Count incident process connections per component for placement priority."""
    degree: dict[str, int] = {}
    for connection in graph.connections:
        if connection.kind.value != "process_pipe":
            continue
        for endpoint in (connection.source, connection.target):
            if endpoint.kind != "port":
                continue
            port = graph.port_map().get(endpoint.id)
            if port is not None:
                degree[port.component_id] = degree.get(port.component_id, 0) + 1
    return degree


def _placement_offsets() -> tuple[tuple[float, float], ...]:
    """Deterministic bounded lattice, nearest offsets first.

    The old short offset list had an unchecked fallback that could place boxes on
    top of each other. This lattice is still finite and reproducible but gives
    the planner enough room to resolve dense rewritten components honestly.
    """
    steps = range(-16, 17)
    offsets = [(float(dx * 32), float(dy * 32)) for dx in steps for dy in steps]
    return tuple(
        sorted(
            offsets,
            key=lambda item: (
                item[0] ** 2 + item[1] ** 2,
                abs(item[1]),
                abs(item[0]),
                item[1],
                item[0],
            ),
        )
    )


def plan_boxes(
    graph: DiagramGraph,
    *,
    canvas_width: float,
    canvas_height: float,
    layout_key: str = "base",
) -> dict[str, Rect]:
    """Place components from hints, resolving overlaps deterministically.

    Hint positions are retained when possible. Hub components (those with more
    incident process pipes) are placed first so that leaves — typically added by
    typed rewrites — move into a free lane instead of displacing the reviewed
    seed layout. Junction hints are treated as obstacles.
    """
    hints = _hints(graph)
    shift_x, shift_y = _layout_shift(layout_key)
    shift_y += _composition_y_shift(graph, canvas_height=canvas_height, layout_key=layout_key)
    junction_obstacles = [
        (
            item.id,
            hints[item.id][0] + shift_x,
            transform_y(hints[item.id][1], canvas_height, layout_key) + shift_y,
        )
        for item in sorted(graph.junctions, key=lambda value: value.id)
        if item.id in hints
    ]
    attached_junctions: dict[str, set[str]] = {}
    for connection in graph.connections:
        endpoints = (connection.source, connection.target)
        junction_ids = [item.id for item in endpoints if item.kind == "junction"]
        component_ids = [
            graph.port_map()[item.id].component_id for item in endpoints if item.kind == "port"
        ]
        for component_id in component_ids:
            attached_junctions.setdefault(component_id, set()).update(junction_ids)
    degree = _process_degree(graph)
    ordered = sorted(
        graph.components,
        key=lambda item: (-degree.get(item.id, 0), item.id),
    )
    boxes: dict[str, Rect] = {}
    for index, component in enumerate(ordered):
        width, height = component_dimensions(component)
        if component.id in hints:
            base_x, base_y = hints[component.id]
        else:
            base_x = 160.0 + (index % 4) * 240.0
            base_y = 220.0 + (index // 4) * 150.0
        base_y = transform_y(base_y, canvas_height, layout_key) + shift_y
        base_x += shift_x
        best: Rect | None = None
        for offset_x, offset_y in _placement_offsets():
            center_x = min(
                max(width / 2 + 8.0, base_x + offset_x),
                canvas_width - width / 2 - 8.0,
            )
            center_y = min(
                max(height / 2 + 8.0, base_y + offset_y),
                canvas_height - height / 2 - 8.0,
            )
            candidate = Rect(
                x=center_x - width / 2,
                y=center_y - height / 2,
                width=width,
                height=height,
            )
            if any(candidate.overlaps(other, padding=10.0) for other in boxes.values()):
                continue
            if any(
                candidate.overlaps(
                    Rect(jx - 1.0, jy - 1.0, 2.0, 2.0),
                    padding=4.0
                    if junction_id in attached_junctions.get(component.id, set())
                    else 48.0,
                )
                for junction_id, jx, jy in junction_obstacles
            ):
                continue
            best = candidate
            break
        if best is None:
            raise LayoutError(
                "layout_infeasible",
                f"No non-overlapping placement for {component.id} on the bounded lattice.",
                {"component_id": component.id, "canvas": [canvas_width, canvas_height]},
            )
        boxes[component.id] = best
    return boxes


def plan_junctions(
    graph: DiagramGraph,
    *,
    canvas_height: float,
    layout_key: str = "base",
) -> dict[str, Point]:
    """Return junction points using the same layout transform as components."""
    hints = _hints(graph)
    shift_x, shift_y = _layout_shift(layout_key)
    shift_y += _composition_y_shift(graph, canvas_height=canvas_height, layout_key=layout_key)
    result: dict[str, Point] = {}
    for junction in sorted(graph.junctions, key=lambda item: item.id):
        center_x, center_y = hints.get(junction.id, (400.0, 330.0))
        result[junction.id] = Point(
            center_x + shift_x,
            transform_y(center_y, canvas_height, layout_key) + shift_y,
        )
    return result


def pattern_waypoints(
    graph: DiagramGraph,
    *,
    canvas_height: float,
    layout_key: str = "base",
) -> dict[str, tuple[tuple[float, float], ...]]:
    """Return route waypoints with the layout transform applied."""
    result: dict[str, tuple[tuple[float, float], ...]] = {}
    shift_x, shift_y = _layout_shift(layout_key)
    shift_y += _composition_y_shift(graph, canvas_height=canvas_height, layout_key=layout_key)
    for edge_id, points in _waypoints(graph).items():
        result[edge_id] = tuple(
            (x + shift_x, transform_y(y, canvas_height, layout_key) + shift_y) for x, y in points
        )
    return result
