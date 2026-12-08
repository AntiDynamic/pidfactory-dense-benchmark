"""Import annotated P&ID drawing graphs as structure-preserving redraw seeds.

PID2Graph GraphML is an annotation graph: its edges describe connections among
detected symbols, connectors, arrows, and crossings.  It is not a port-aware,
directed process graph.  This module deliberately preserves that distinction.
It extracts class labels and source positions for visual redraw and factual
annotation questions, without inventing process direction or circuit meaning.
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from html import escape
from io import BytesIO
from itertools import pairwise
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import networkx as nx


@dataclass(frozen=True)
class SeedNode:
    id: str
    label: str
    xmin: float
    ymin: float
    xmax: float
    ymax: float
    degree: int

    @property
    def center(self) -> tuple[float, float]:
        return ((self.xmin + self.xmax) / 2, (self.ymin + self.ymax) / 2)

    @property
    def width(self) -> float:
        return self.xmax - self.xmin

    @property
    def height(self) -> float:
        return self.ymax - self.ymin


@dataclass(frozen=True)
class SeedEdge:
    source: str
    target: str
    label: str


@dataclass(frozen=True)
class PhysicalSeedEdge:
    id: str
    source: str
    target: str
    label: str
    path_ids: tuple[str, ...]


PHYSICAL_LABELS = frozenset({"valve", "pump", "instrumentation", "general", "tank", "inlet/outlet"})
TRANSIT_LABELS = frozenset({"connector", "arrow"})
AUXILIARY_LABELS = frozenset({"connector", "crossing", "background", "border-node", "arrow"})


@dataclass(frozen=True)
class Pid2GraphSeed:
    path: str
    sha256: str
    nodes: tuple[SeedNode, ...]
    edges: tuple[SeedEdge, ...]
    width: float
    height: float

    def class_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for node in self.nodes:
            counts[node.label] = counts.get(node.label, 0) + 1
        return dict(sorted(counts.items()))

    def physical_nodes(self) -> tuple[SeedNode, ...]:
        """Return detected object classes after excluding graph-only markers."""
        return tuple(node for node in self.nodes if node.label in PHYSICAL_LABELS)

    def physical_class_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for node in self.physical_nodes():
            counts[node.label] = counts.get(node.label, 0) + 1
        return dict(sorted(counts.items()))

    def as_annotation_graph(self) -> dict[str, Any]:
        """Return the imported annotation graph, not a process-graph claim."""
        return {
            "schema_version": "pid2graph-seed-1",
            "source_path": self.path,
            "source_sha256": self.sha256,
            "source_graph_semantics": "undirected_symbol_and_connector_annotations",
            "direction_policy": "unknown; no flow direction imported",
            "width": self.width,
            "height": self.height,
            "class_counts": self.class_counts(),
            "physical_class_counts": self.physical_class_counts(),
            "nodes": [asdict(node) for node in self.nodes],
            "edges": [asdict(edge) for edge in self.edges],
        }


def load_pid2graph_seed(path: str | Path) -> Pid2GraphSeed:
    """Load a PID2Graph GraphML file with strict geometry and edge checks."""
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(source)
    raw = nx.read_graphml(source)
    if raw.is_directed():
        raise ValueError("PID2Graph seed import expects an undirected annotation graph")

    nodes: list[SeedNode] = []
    for node_id, attrs in raw.nodes(data=True):
        label = str(attrs.get("label", "")).strip().lower()
        if not label:
            raise ValueError(f"node {node_id!r} is missing its class label")
        try:
            xmin = float(attrs["xmin"])
            xmax = float(attrs["xmax"])
            ymin = float(attrs["ymin"])
            ymax = float(attrs["ymax"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"node {node_id!r} has incomplete bounding-box geometry") from exc
        values = (xmin, ymin, xmax, ymax)
        if not all(math.isfinite(value) for value in values) or xmax < xmin or ymax < ymin:
            raise ValueError(f"node {node_id!r} has invalid bounding-box geometry")
        nodes.append(
            SeedNode(str(node_id), label, xmin, ymin, xmax, ymax, int(raw.degree(node_id)))
        )

    edges: list[SeedEdge] = []
    if raw.is_multigraph():
        edge_iter = raw.edges(keys=True, data=True)
        for source_id, target_id, _key, attrs in edge_iter:
            edges.append(
                SeedEdge(str(source_id), str(target_id), str(attrs.get("edge_label", "solid")))
            )
    else:
        for source_id, target_id, attrs in raw.edges(data=True):
            edges.append(
                SeedEdge(str(source_id), str(target_id), str(attrs.get("edge_label", "solid")))
            )

    if not nodes or not edges:
        raise ValueError("seed must contain at least one annotated node and edge")
    visible = [node for node in nodes if node.label != "background"]
    if not visible:
        raise ValueError("seed contains no visible nodes")
    min_x = min(node.xmin for node in visible)
    min_y = min(node.ymin for node in visible)
    max_x = max(node.xmax for node in visible)
    max_y = max(node.ymax for node in visible)
    return Pid2GraphSeed(
        path=source.name,
        sha256=sha256(source.read_bytes()).hexdigest(),
        nodes=tuple(sorted(nodes, key=lambda item: item.id)),
        edges=tuple(sorted(edges, key=lambda item: (item.source, item.target, item.label))),
        width=max(1.0, max_x - min_x),
        height=max(1.0, max_y - min_y),
    )


def collapse_pid2graph_topology(
    seed: Pid2GraphSeed,
    *,
    max_states: int = 1_000_000,
    max_edges: int = 50_000,
) -> tuple[PhysicalSeedEdge, ...]:
    """Contract connector-only chains between detected physical objects.

    Crossing nodes are barriers and are not traversed. The source graph is
    undirected, so resulting edges remain undirected and carry no flow meaning.
    If the bounded search is exceeded, fail explicitly rather than silently
    returning a partial topology.
    """
    nodes = {node.id: node for node in seed.nodes}
    physical_ids = {node.id for node in seed.physical_nodes()}
    adjacency: dict[str, list[tuple[str, str]]] = {node.id: [] for node in seed.nodes}
    for edge in seed.edges:
        adjacency[edge.source].append((edge.target, edge.label))
        adjacency[edge.target].append((edge.source, edge.label))

    paths: dict[tuple[str, ...], tuple[str, str]] = {}
    explored = 0
    for source_id in sorted(physical_ids):
        for neighbor_id, _ in adjacency[source_id]:
            if neighbor_id in physical_ids:
                if neighbor_id != source_id:
                    direct_path = (source_id, neighbor_id)
                    canonical = min(direct_path, tuple(reversed(direct_path)))
                    paths[canonical] = (canonical[0], canonical[-1])
                continue
            if nodes[neighbor_id].label not in TRANSIT_LABELS:
                continue
            stack: list[tuple[str, tuple[str, ...], frozenset[str]]] = [
                (neighbor_id, (source_id, neighbor_id), frozenset({source_id, neighbor_id}))
            ]
            while stack:
                current, enumerated_path, visited = stack.pop()
                explored += 1
                if explored > max_states:
                    raise ValueError(
                        f"connector collapse exceeded max_states={max_states}; no partial result returned"
                    )
                for next_id, _ in adjacency[current]:
                    if next_id in visited:
                        continue
                    next_path = (*enumerated_path, next_id)
                    if next_id in physical_ids:
                        if next_id != source_id:
                            canonical = min(next_path, tuple(reversed(next_path)))
                            paths[canonical] = (canonical[0], canonical[-1])
                            if len(paths) > max_edges:
                                raise ValueError(
                                    f"connector collapse exceeded max_edges={max_edges}; no partial result returned"
                                )
                    elif nodes[next_id].label in TRANSIT_LABELS:
                        stack.append((next_id, next_path, visited | {next_id}))

    edge_label_by_pair: dict[frozenset[str], list[str]] = {}
    for edge in seed.edges:
        edge_label_by_pair.setdefault(frozenset({edge.source, edge.target}), []).append(
            edge.label.lower()
        )
    result: list[PhysicalSeedEdge] = []
    for index, (edge_path, pair) in enumerate(sorted(paths.items()), start=1):
        if edge_path[0] != pair[0]:
            edge_path = tuple(reversed(edge_path))
        labels = [
            label
            for left, right in pairwise(edge_path)
            for label in edge_label_by_pair.get(frozenset({left, right}), ["solid"])
        ]
        counts: dict[str, int] = {}
        for label in labels:
            counts[label] = counts.get(label, 0) + 1
        majority = min(counts, key=lambda label: (-counts[label], label)) if counts else "solid"
        result.append(
            PhysicalSeedEdge(
                id=f"SE{index:05d}",
                source=pair[0],
                target=pair[1],
                label=majority,
                path_ids=edge_path,
            )
        )
    return tuple(result)


_TAG_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _generated_tags(seed: Pid2GraphSeed, seed_value: int) -> dict[str, str]:
    rng = random.Random(seed_value ^ 0x5A17)
    used: set[str] = set()
    result: dict[str, str] = {}
    for node in seed.physical_nodes():
        if node.label == "arrow":
            continue
        while True:
            tag = (
                "".join(rng.choice(_TAG_LETTERS) for _ in range(2)) + f"-{rng.randrange(100, 9999)}"
            )
            if tag not in used:
                used.add(tag)
                result[node.id] = tag
                break
    return result


def _edge_exit(node: SeedNode, other: SeedNode) -> tuple[float, float]:
    cx, cy = node.center
    ox, oy = other.center
    dx, dy = ox - cx, oy - cy
    if abs(dx) >= abs(dy):
        return (node.xmax if dx >= 0 else node.xmin), cy
    return cx, (node.ymax if dy >= 0 else node.ymin)


def _line_path(start: tuple[float, float], end: tuple[float, float]) -> str:
    x1, y1 = start
    x2, y2 = end
    if abs(x1 - x2) < abs(y1 - y2):
        bend_y = (y1 + y2) / 2
        return f"M{x1:.2f},{y1:.2f} V{bend_y:.2f} H{x2:.2f} V{y2:.2f}"
    bend_x = (x1 + x2) / 2
    return f"M{x1:.2f},{y1:.2f} H{bend_x:.2f} V{y2:.2f} H{x2:.2f}"


def _symbol(node: SeedNode, tag: str | None) -> str:
    cx, cy = node.center
    width = max(16.0, min(node.width, 180.0))
    height = max(14.0, min(node.height, 120.0))
    x, y = cx - width / 2, cy - height / 2
    common = 'fill="white" stroke="#17212b" stroke-width="1.8"'
    kind = node.label
    parts = [f'<g data-node="{escape(node.id)}" data-class="{escape(kind)}">']
    if kind == "valve":
        parts.append(
            f'<path d="M{x:.2f},{cy:.2f} L{cx:.2f},{y:.2f} L{cx:.2f},{cy + height / 2:.2f} Z '
            f'M{cx:.2f},{y:.2f} L{x + width:.2f},{cy:.2f} L{cx:.2f},{cy + height / 2:.2f}" {common}/>'
        )
    elif kind == "pump":
        radius = min(width, height) / 2
        parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" {common}/>')
        parts.append(
            f'<path d="M{cx - radius * 0.35:.2f},{cy - radius * 0.55:.2f} '
            f'L{cx + radius * 0.52:.2f},{cy:.2f} L{cx - radius * 0.35:.2f},{cy + radius * 0.55:.2f} Z" '
            'fill="none" stroke="#17212b" stroke-width="1.5"/>'
        )
    elif kind in {"instrumentation", "controller"}:
        radius = min(width, height) / 2
        parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" {common}/>')
        parts.append(
            f'<text x="{cx:.2f}" y="{cy + 4:.2f}" text-anchor="middle" '
            'font-family="DejaVu Sans,Arial,sans-serif" font-size="10" fill="#17212b">I</text>'
        )
    elif kind == "tank":
        parts.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" rx="{min(12, height * 0.18):.2f}" {common}/>'
        )
        parts.append(
            f'<path d="M{x + 3:.2f},{cy:.2f} H{x + width - 3:.2f}" stroke="#17212b" stroke-width="1"/>'
        )
    elif kind == "inlet/outlet":
        tip = min(10.0, width * 0.22)
        parts.append(
            f'<path d="M{x:.2f},{y:.2f} H{x + width - tip:.2f} L{x + width:.2f},{cy:.2f} '
            f'L{x + width - tip:.2f},{y + height:.2f} H{x:.2f} Z" {common}/>'
        )
    elif kind == "crossing":
        radius = max(3.0, min(7.0, min(width, height) / 2))
        parts.append(
            f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" fill="white" stroke="#17212b" stroke-width="1.3"/>'
        )
    elif kind == "arrow":
        # GraphML does not encode arrow orientation. Use a neutral marker so
        # this class is not mistaken for a generated process-flow direction.
        size = max(5.0, min(8.0, width / 2, height / 2))
        parts.append(
            f'<path d="M{cx:.2f},{cy - size:.2f} L{cx + size:.2f},{cy:.2f} '
            f'L{cx:.2f},{cy + size:.2f} L{cx - size:.2f},{cy:.2f} Z" '
            'fill="white" stroke="#17212b" stroke-width="1.2"/>'
        )
    elif kind == "connector":
        if node.degree >= 3:
            parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="3.1" fill="#17212b"/>')
    elif kind == "background":
        pass
    else:  # General or previously unseen equipment class: state it generically.
        parts.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{width:.2f}" height="{height:.2f}" {common}/>'
        )
        if kind not in {"general", "inlet/outlet"}:
            parts.append(
                f'<text x="{cx:.2f}" y="{cy + 3:.2f}" text-anchor="middle" '
                'font-family="DejaVu Sans,Arial,sans-serif" font-size="8" fill="#17212b">?'
                "</text>"
            )
    if tag:
        label_width = max(34.0, len(tag) * 6.4 + 4)
        label_height = 13.0
        label_x = cx - label_width / 2
        label_y = y - label_height - 2
        parts.append(
            f'<rect x="{label_x:.2f}" y="{label_y:.2f}" '
            f'width="{label_width:.2f}" height="{label_height:.2f}" fill="white"/>'
        )
        parts.append(
            f'<text x="{cx:.2f}" y="{label_y + 10:.2f}" text-anchor="middle" '
            'font-family="DejaVu Sans,Arial,sans-serif" font-size="10" fill="#17212b">'
            f"{escape(tag)}</text>"
        )
    parts.append("</g>")
    return "".join(parts)


def _route_for_seed_edge(
    edge: PhysicalSeedEdge,
    nodes: dict[str, SeedNode],
) -> tuple[tuple[float, float], ...]:
    source, target = nodes[edge.source], nodes[edge.target]
    waypoints = [nodes[node_id].center for node_id in edge.path_ids[1:-1]]
    if waypoints:
        return (
            _edge_exit(source, nodes[edge.path_ids[1]]),
            *waypoints,
            _edge_exit(target, nodes[edge.path_ids[-2]]),
        )
    start, end = _edge_exit(source, target), _edge_exit(target, source)
    x1, y1 = start
    x2, y2 = end
    if abs(x1 - x2) < 1e-6 or abs(y1 - y2) < 1e-6:
        return (start, end)
    if abs(x1 - x2) >= abs(y1 - y2):
        return (start, (x2, y1), end)
    return (start, (x1, y2), end)


def _polyline_path(points: tuple[tuple[float, float], ...]) -> str:
    if len(points) < 2:
        return ""
    first = points[0]
    commands = [f"M{first[0]:.2f},{first[1]:.2f}"]
    commands.extend(f"L{x:.2f},{y:.2f}" for x, y in points[1:])
    return " ".join(commands)


def render_seed_redraw(
    seed: Pid2GraphSeed,
    *,
    seed_value: int = 1,
    position_jitter: float = 3.0,
) -> tuple[str, dict[str, Any]]:
    """Collapse annotation markers and redraw a seeded physical-object graph.

    Component classes and relative positions come from the seed. Connector
    chains become typed-by-source-label links, crossings are barriers, and
    positions receive a small deterministic displacement. The graph remains
    undirected; this is not an import of process direction or DEXPI semantics.
    """
    physical_edges = collapse_pid2graph_topology(seed)
    raw_nodes = {node.id: node for node in seed.nodes}
    layout_rng = random.Random(seed_value ^ 0xC0FFEE)
    displayed: dict[str, SeedNode] = {}
    for node in seed.physical_nodes():
        dx = layout_rng.uniform(-position_jitter, position_jitter)
        dy = layout_rng.uniform(-position_jitter, position_jitter)
        displayed[node.id] = replace(
            node,
            xmin=node.xmin + dx,
            xmax=node.xmax + dx,
            ymin=node.ymin + dy,
            ymax=node.ymax + dy,
        )
    tags = _generated_tags(seed, seed_value)
    routes = {
        edge.id: _route_for_seed_edge(edge, {**raw_nodes, **displayed}) for edge in physical_edges
    }
    arrow_nodes = [node for node in seed.nodes if node.label == "arrow"]
    all_points = (
        [point for points in routes.values() for point in points]
        + [
            point
            for node in displayed.values()
            for point in ((node.xmin, node.ymin), (node.xmax, node.ymax))
        ]
        + [
            point
            for node in arrow_nodes
            for point in ((node.xmin, node.ymin), (node.xmax, node.ymax))
        ]
    )
    min_x = min(point[0] for point in all_points) - 42
    min_y = min(point[1] for point in all_points) - 48
    max_x = max(point[0] for point in all_points) + 42
    max_y = max(point[1] for point in all_points) + 52
    width, height = max_x - min_x, max_y - min_y
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{math.ceil(width)}" '
        f'height="{math.ceil(height)}" viewBox="{min_x:.2f} {min_y:.2f} {width:.2f} {height:.2f}">',
        '<rect x="-100000" y="-100000" width="200000" height="200000" fill="white"/>',
        '<g fill="none" stroke="#17212b" stroke-width="1.55" stroke-linejoin="round" stroke-linecap="round">',
    ]
    for edge in physical_edges:
        dash = ' stroke-dasharray="5 4"' if edge.label in {"non-solid", "dashed"} else ""
        parts.append(f'<path data-edge="{edge.id}" d="{_polyline_path(routes[edge.id])}"{dash}/>')
    parts.append("</g>")
    for node in displayed.values():
        parts.append(_symbol(node, tags.get(node.id)))
    for node in arrow_nodes:
        parts.append(_symbol(node, None))
    parts.extend(
        [
            '<text x="' + f"{min_x + 8:.2f}" + '" y="' + f"{max_y - 10:.2f}" + '" '
            'font-family="DejaVu Sans,Arial,sans-serif" font-size="10" fill="#52606d">'
            "SYNTHETIC TOPOLOGY-SEEDED REDRAW • NOT FOR CONSTRUCTION</text>",
            "</svg>",
        ]
    )
    metadata: dict[str, Any] = {
        "profile": "pid2graph_seed_redraw_v1",
        "seed": seed_value,
        "source_graph_sha256": seed.sha256,
        "source_graph_semantics": "undirected_symbol_and_connector_annotations",
        "generated_topology_semantics": "undirected physical-object graph after connector contraction",
        "crossing_policy": "crossing nodes are barriers and are removed",
        "direction_policy": "unknown; no flow direction imported or added",
        "annotation_class_counts": seed.class_counts(),
        "class_counts": seed.physical_class_counts(),
        "annotation_node_count": len(seed.nodes),
        "annotation_edge_count": len(seed.edges),
        "component_count": len(displayed),
        "physical_edge_count": len(physical_edges),
        "arrow_annotation_count": len(arrow_nodes),
        "position_jitter_source_units": position_jitter,
        "rendered_positions": {node_id: node.center for node_id, node in displayed.items()},
        "rendered_width": math.ceil(width),
        "rendered_height": math.ceil(height),
        "tag_policy": "generated neutral tags, independent of source node IDs and classes",
        "generated_tags": tags,
    }
    return "".join(parts), metadata


def write_seed_redraw(
    graphml_path: str | Path,
    output_dir: str | Path,
    *,
    seed_value: int = 1,
    question_class: str | None = None,
) -> dict[str, Any]:
    """Save SVG, PNG, answer-free request, private answer key, and provenance."""
    from pidfactory.render import render_png

    source = Path(graphml_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    seed = load_pid2graph_seed(source)
    svg_text, metadata = render_seed_redraw(seed, seed_value=seed_value)
    png_width = 2400
    png_height = max(
        900, round(png_width * metadata["rendered_height"] / metadata["rendered_width"])
    )
    svg_path, png_path = output / "diagram.svg", output / "diagram.png"
    svg_path.write_text(svg_text, encoding="utf-8")
    png_bytes = render_png(svg_text, width=png_width, height=png_height)
    png_path.write_bytes(png_bytes)

    # Verify the persisted vector object groups against the imported annotation
    # graph, then decode the actual saved raster. This checks saved artifacts;
    # it is not independent pixel-to-graph reconstruction.
    saved_root = ElementTree.parse(svg_path).getroot()
    rendered_nodes = {
        element.attrib["data-node"]: element.attrib.get("data-class", "")
        for element in saved_root.iter()
        if element.attrib.get("data-node")
    }
    physical_ids = {node.id for node in seed.physical_nodes()}
    expected_nodes = {
        node.id: node.label
        for node in seed.nodes
        if node.id in physical_ids or node.label == "arrow"
    }
    if rendered_nodes != expected_nodes:
        raise ValueError("saved SVG object groups or classes differ from the collapsed seed graph")
    from PIL import Image, ImageChops

    with Image.open(BytesIO(png_bytes)) as image:
        image.verify()
    with Image.open(png_path) as image:
        ink = ImageChops.difference(image.convert("RGB"), Image.new("RGB", image.size, "white"))
        if image.size != (png_width, png_height) or ink.getbbox() is None:
            raise ValueError("saved PNG failed size or nonblank-raster validation")

    counts = seed.physical_class_counts()
    candidate_classes = (
        (question_class,)
        if question_class
        else ("pump", "valve", "tank", "instrumentation", "general")
    )
    selected_class = next(
        (label for label in candidate_classes if label and counts.get(label, 0) > 0), None
    )
    if selected_class is None:
        raise ValueError("seed has no supported visible class for a factual count question")
    question = f"How many {selected_class.replace('/', ' or ')} symbols are shown in this drawing?"
    answer = counts[selected_class]
    request = {
        "schema_version": "pidfactory-seed-request-1",
        "request_id": f"seed-{seed.sha256[:12]}",
        "question": question,
        "image": "diagram.png",
        "response_type": "integer",
    }
    annotation_graph = seed.as_annotation_graph()
    physical_edges = collapse_pid2graph_topology(seed)
    physical_graph = {
        "schema_version": "pidfactory-seed-topology-1",
        "source_sha256": seed.sha256,
        "semantics": "undirected physical-object graph after connector contraction",
        "crossing_policy": "crossing nodes are barriers and are removed",
        "direction_policy": "unknown; do not use for directed process questions",
        "nodes": [
            {
                "id": node.id,
                "class": node.label,
                "center": metadata["rendered_positions"][node.id],
                "tag": metadata["generated_tags"].get(node.id),
            }
            for node in seed.physical_nodes()
        ],
        "edges": [asdict(edge) for edge in physical_edges],
    }
    (output / "request.json").write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
    (output / "private_answer.json").write_text(
        json.dumps({"request_id": request["request_id"], "answer": answer}, indent=2) + "\n",
        encoding="utf-8",
    )
    (output / "annotation_graph.json").write_text(
        json.dumps(annotation_graph, indent=2) + "\n", encoding="utf-8"
    )
    (output / "seeded_physical_graph.json").write_text(
        json.dumps(physical_graph, indent=2) + "\n", encoding="utf-8"
    )
    metadata.update(
        {
            "question": question,
            "answer": answer,
            "question_class": selected_class,
            "saved_svg_annotation_match": True,
            "saved_png_decoded": True,
            "png_dimensions": [png_width, png_height],
            "png_sha256": sha256(png_bytes).hexdigest(),
            "svg_sha256": sha256(svg_text.encode("utf-8")).hexdigest(),
        }
    )
    public_metadata = {key: value for key, value in metadata.items() if key != "answer"}
    (output / "provenance.json").write_text(
        json.dumps(public_metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return metadata


__all__ = [
    "Pid2GraphSeed",
    "SeedEdge",
    "SeedNode",
    "load_pid2graph_seed",
    "render_seed_redraw",
    "write_seed_redraw",
]
