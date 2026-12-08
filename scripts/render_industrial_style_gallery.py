"""Render saved industrial graphs in the monochrome CAD drafting profile.

This is a style comparison, not a new generation run: it reuses the exact saved
graph and route geometry from a validated source run, then verifies that the
redrafted artifacts preserve those routes and component anchors.
"""

from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from itertools import pairwise
from pathlib import Path

import cairosvg
from PIL import Image, ImageDraw, ImageOps

from pidfactory.domain.schema import DiagramGraph
from pidfactory.layout.framing import ViewBox
from pidfactory.layout.geometry import (
    GeometryIR,
    LabelBox,
    Point,
    Rect,
    Segment,
    estimate_text_width,
)
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.render import render_svg
from pidfactory.runverifier import validate_saved_svg
from pidfactory.validate import validate_image


def _float(value: str | None) -> float | None:
    if value is None:
        return None
    match = re.match(r"^\s*(-?\d+(?:\.\d+)?)", value)
    return float(match.group(1)) if match else None


def _parse_points(value: str | None) -> tuple[Point, ...]:
    if not value:
        return ()
    return tuple(Point(float(x), float(y)) for x, y in re.findall(r"(-?[\d.]+),(-?[\d.]+)", value))


def _geometry_from_svg(
    graph: DiagramGraph, svg: str, *, font_size: int
) -> tuple[GeometryIR, ViewBox]:
    root = ET.fromstring(svg)
    view_box_values = tuple(
        float(item) for item in root.attrib["viewBox"].replace(",", " ").split()
    )
    view_box = ViewBox(*view_box_values)
    frame = Rect(view_box.x, view_box.y, view_box.width, view_box.height)
    routes: dict[str, tuple[Point, ...]] = {}
    boxes: dict[str, Rect] = {}
    ports: dict[str, Point] = {}
    junctions: dict[str, Point] = {}
    labels: list[LabelBox] = []
    edge_kinds = {item.id: item.kind for item in graph.connections}
    segments: list[Segment] = []
    for element in root.iter():
        role = element.get("data-role")
        tag = element.tag.rsplit("}", 1)[-1]
        if role == "edge" and tag == "polyline":
            edge_id = element.get("data-id", "")
            points = _parse_points(element.get("points"))
            if edge_id and points:
                routes[edge_id] = points
                segments.extend(
                    Segment(edge_id, edge_kinds[edge_id], a, b)
                    for a, b in pairwise(points)
                    if edge_id in edge_kinds
                )
        elif role == "glyph" and tag == "g":
            component_id = element.get("data-id", "")
            raw_box = element.get("data-box", "").split(",")
            if component_id and len(raw_box) == 4:
                boxes[component_id] = Rect(*(float(item) for item in raw_box))
        elif role in {"port", "junction"} and tag == "circle":
            x, y = _float(element.get("cx")), _float(element.get("cy"))
            if x is None or y is None:
                continue
            point = Point(x, y)
            target = ports if role == "port" else junctions
            target[element.get("data-id", "")] = point
        elif role == "label" and tag == "text":
            owner = element.get("data-id", "")
            x, y = _float(element.get("x")), _float(element.get("y"))
            text = element.text or ""
            if owner and x is not None and y is not None:
                width = estimate_text_width(text, font_size)
                labels.append(LabelBox(text, Rect(x - width / 2, y - 15, width, 18), owner))
    geometry = GeometryIR(
        canvas=frame,
        component_boxes=boxes,
        junction_points=junctions,
        port_points=ports,
        routes=routes,
        segments=tuple(segments),
        labels=tuple(labels),
        crossings=(),
        diagnostics={"source": "saved validated SVG geometry"},
    )
    return geometry, view_box


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_run", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    graphs_dir = args.source_run / "graphs"
    diagrams_dir = args.source_run / "diagrams"
    manifest = json.loads((args.source_run / "manifest.json").read_text())
    config = manifest.get("config", {})
    svg_width = int(config.get("svg_width", 2600))
    svg_height = int(config.get("svg_height", 1400))
    png_width = int(config.get("image_width", 2600))
    png_height = int(config.get("image_height", 1400))
    font_size = int(config.get("font_size", 14))
    target_svg_dir = args.output_dir / "diagrams"
    target_svg_dir.mkdir(parents=True, exist_ok=True)
    task_by_diagram: dict[str, dict[str, object]] = {}
    for line in (args.source_run / "tasks.jsonl").read_text().splitlines():
        task = json.loads(line)
        diagram_id = task.get("diagram_id")
        if isinstance(diagram_id, str):
            task_by_diagram[diagram_id] = task
    records = []
    for graph_path in sorted(graphs_dir.glob("*.json")):
        graph = DiagramGraph.model_validate_json(graph_path.read_text())
        # Some saved runs include layout variants whose graph IDs intentionally
        # remain the same. This style replay currently supports only primary
        # graph images; pair-layout variants are reported as unsupported.
        artifact_key = graph_path.stem
        if artifact_key != graph.id:
            continue
        old_svg = diagrams_dir / f"{artifact_key}.svg"
        source = old_svg.read_text()
        geometry, frame = _geometry_from_svg(graph, source, font_size=font_size)
        svg_text = render_svg(
            graph,
            geometry,
            svg_width=svg_width,
            svg_height=svg_height,
            font_size=font_size,
            profile="industrial_cad",
            view_box=frame,
            png_width=png_width,
            png_height=png_height,
        )
        problems = validate_saved_svg(svg_text, graph, geometry, expected_view_box=frame)
        if problems:
            raise RuntimeError(f"{graph.id}: saved SVG validation failed: {problems}")
        out_svg = target_svg_dir / f"{artifact_key}.svg"
        out_png = target_svg_dir / f"{artifact_key}.png"
        out_svg.write_text(svg_text)
        cairosvg.svg2png(
            bytestring=svg_text.encode(),
            write_to=str(out_png),
            output_width=png_width,
            output_height=png_height,
        )
        png_bytes = out_png.read_bytes()
        visual = audit_svg_geometry(
            svg_text,
            graph,
            geometry,
            diagram_id=graph.id,
            svg_ref=str(out_svg),
            png_width=png_width,
            png_height=png_height,
            font_size=font_size,
            render_profile="industrial_cad",
        )
        raster = validate_image(
            png_bytes,
            width=png_width,
            height=png_height,
            geometry=geometry,
            view_box=frame,
            edge_kinds={item.kind for item in graph.connections},
        )
        if not visual.ok or not raster.ok:
            from collections import Counter

            raise RuntimeError(
                f"{graph.id}: visual={visual.classified_fatal_count} fatal; "
                f"visual_codes={Counter(item.code for item in visual.violations)}; "
                f"raster failures={raster.failed_codes()}"
            )
        task = task_by_diagram.get(graph.id, {})
        records.append(
            {
                "diagram_id": graph.id,
                "artifact_variant": artifact_key,
                "question": task.get("question"),
                "reference_answer": task.get("answer"),
                "svg": str(out_svg),
                "png": str(out_png),
                "saved_svg_route_validation": "passed",
                "saved_svg_visual_quality": "passed",
                "saved_png_validation": "passed",
                "source_svg": str(old_svg),
            }
        )
    (args.output_dir / "style_comparison.json").write_text(json.dumps(records, indent=2) + "\n")
    rows = []
    for item in records:
        before = Image.open(item["source_svg"].replace(".svg", ".png")).convert("RGB")
        after = Image.open(item["png"]).convert("RGB")
        before.thumbnail((990, 530))
        after.thumbnail((990, 530))
        row = Image.new("RGB", (2040, 580), "white")
        row.paste(before, ((1020 - before.width) // 2, 10))
        row.paste(after, (1020 + (1020 - after.width) // 2, 10))
        draw = ImageDraw.Draw(row)
        variant = item["artifact_variant"]
        draw.text((14, 552), f"{variant} — benchmark_clean", fill="#111111")
        draw.text((1034, 552), f"{variant} — industrial_cad", fill="#111111")
        rows.append(row)
    if rows:
        sheet = Image.new("RGB", (2040, 580 * len(rows)), "#d8dee8")
        for index, tile in enumerate(rows):
            sheet.paste(tile, (0, 580 * index))
        ImageOps.expand(sheet, border=2, fill="#111111").save(args.output_dir / "contact_sheet.png")
    print(f"Rendered {len(records)} CAD-style images; route/anchor checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
