"""Deterministic force-directed placement for isolated topology experiments."""

from __future__ import annotations

import random
from hashlib import sha256
from math import hypot, sqrt

from pidfactory.domain.schema import DiagramGraph, EdgeKind


def force_layout_hints(
    graph: DiagramGraph,
    *,
    target_width: int = 4000,
    target_height: int = 2800,
    margin: float = 240.0,
    iterations: int = 160,
) -> tuple[dict[str, list[float]], int, int]:
    """Place equipment and junctions from connectivity, not prebuilt rows.

    The stable graph ID seeds a spring/repulsion layout. Process edges shape
    the main network, while instrument and signal edges contribute a weaker
    attraction so controls remain near their associated equipment.
    """
    node_ids: set[str] = set()
    edges: dict[tuple[str, str], float] = {}
    for component in sorted(graph.components, key=lambda item: item.id):
        node_ids.add(component.id)
    for junction in sorted(graph.junctions, key=lambda item: item.id):
        node_ids.add(junction.id)
    ports = graph.port_map()
    for connection in sorted(graph.connections, key=lambda item: item.id):
        weight = 1.0 if connection.kind is EdgeKind.PROCESS_PIPE else 0.28
        source = (
            connection.source.id
            if connection.source.kind == "junction"
            else ports[connection.source.id].component_id
        )
        target = (
            connection.target.id
            if connection.target.kind == "junction"
            else ports[connection.target.id].component_id
        )
        pair = (source, target) if source <= target else (target, source)
        edges[pair] = edges.get(pair, 0.0) + weight

    seed = int.from_bytes(sha256(graph.id.encode("utf-8")).digest()[:4], "big")
    node_order = sorted(node_ids)
    rng = random.Random(seed)
    positions = {node: [rng.random(), rng.random()] for node in node_order}
    optimal_distance = 1.4 / sqrt(max(1, len(node_order)))
    temperature = 0.12
    cooling = temperature / max(1, iterations)
    for _ in range(iterations):
        forces = {node: [0.0, 0.0] for node in node_order}
        for index, first in enumerate(node_order):
            first_x, first_y = positions[first]
            for second in node_order[index + 1 :]:
                dx = first_x - positions[second][0]
                dy = first_y - positions[second][1]
                distance = max(hypot(dx, dy), 1e-4)
                magnitude = optimal_distance**2 / distance
                fx, fy = dx / distance * magnitude, dy / distance * magnitude
                forces[first][0] += fx
                forces[first][1] += fy
                forces[second][0] -= fx
                forces[second][1] -= fy
        for (source, target), weight in sorted(edges.items()):
            dx = positions[source][0] - positions[target][0]
            dy = positions[source][1] - positions[target][1]
            distance = max(hypot(dx, dy), 1e-4)
            magnitude = distance**2 / optimal_distance * min(weight, 2.5)
            fx, fy = dx / distance * magnitude, dy / distance * magnitude
            forces[source][0] -= fx
            forces[source][1] -= fy
            forces[target][0] += fx
            forces[target][1] += fy
        for node in node_order:
            fx, fy = forces[node]
            magnitude = max(hypot(fx, fy), 1e-4)
            step = min(magnitude, temperature)
            positions[node][0] = min(1.0, max(0.0, positions[node][0] + fx / magnitude * step))
            positions[node][1] = min(1.0, max(0.0, positions[node][1] + fy / magnitude * step))
        temperature -= cooling

    min_x = min(positions[node][0] for node in node_order)
    max_x = max(positions[node][0] for node in node_order)
    min_y = min(positions[node][1] for node in node_order)
    max_y = max(positions[node][1] for node in node_order)
    span_x, span_y = max(max_x - min_x, 1e-6), max(max_y - min_y, 1e-6)
    scale = min((target_width - 2 * margin) / span_x, (target_height - 2 * margin) / span_y)
    offset_x = (target_width - span_x * scale) / 2
    offset_y = (target_height - span_y * scale) / 2
    hints = {
        node: [
            round(offset_x + (float(positions[node][0]) - min_x) * scale, 2),
            round(offset_y + (max_y - float(positions[node][1])) * scale, 2),
        ]
        for node in node_order
    }
    return hints, target_width, target_height
