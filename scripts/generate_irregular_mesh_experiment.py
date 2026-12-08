#!/usr/bin/env python3
"""Generate a bounded, graph-first gallery for the irregular mesh experiment."""

from __future__ import annotations

import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageOps

from pidfactory.domain.industrial_mesh import build_irregular_industrial_network
from pidfactory.layout.framing import compute_content_view_box
from pidfactory.layout.routing import build_geometry, reconcile_crossing_declarations
from pidfactory.layout.topology_layout_experiment import force_layout_hints
from pidfactory.oracle import make_count
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import RenderArtifacts, validate_artifacts
from pidfactory.render import render_png, render_svg
from pidfactory.validate import validate_graph

TARGETS = (50, 100, 150, 200, 250)
SEED = 620
PNG_WIDTH = 5000


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _contact_sheet(output: Path, records: list[dict[str, Any]]) -> None:
    cell_w, cell_h, header = 1000, 760, 44
    sheet = Image.new("RGB", (cell_w * 2, cell_h * 3), "white")
    draw = ImageDraw.Draw(sheet)
    for index, record in enumerate(records):
        with Image.open(output / record["png"]) as source:
            thumb = ImageOps.contain(source.convert("RGB"), (cell_w - 24, cell_h - header - 20))
        x, y = (index % 2) * cell_w, (index // 2) * cell_h
        draw.text(
            (x + 14, y + 12),
            f"{record['target_symbols']} symbols | {record['status']}",
            fill="#142033",
        )
        sheet.paste(thumb, (x + (cell_w - thumb.width) // 2, y + header + 8))
    sheet.save(output / "contact_sheet.png", format="PNG", optimize=True)


def generate(
    output: Path,
    targets: tuple[int, ...] = TARGETS,
    *,
    layout_strategy: str = "regions",
    topology_strategy: str = "regional",
) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []

    for target in targets:
        started = time.monotonic()
        seed = SEED + target
        print(f"[{target}] building semantic graph", flush=True)
        graph = build_irregular_industrial_network(
            seed,
            target_symbols=target,
            layout_style="dense_hybrid" if layout_strategy == "dense_hybrid" else "regions",
            topology_style=("dense_hybrid" if topology_strategy == "dense_hybrid" else "regional"),
        )
        if layout_strategy == "force":
            hints, width, height = force_layout_hints(graph)
            graph = graph.model_copy(
                update={
                    "metadata": {
                        **graph.metadata,
                        "layout_engine": "industrial_mesh_force_experiment_v1",
                        "layout_hints": hints,
                        "route_waypoints": {},
                        "canvas_width_hint": width,
                        "canvas_height_hint": height,
                        "placement_method": "experimental unconstrained spring/repulsion layout over typed graph connectivity",
                    }
                }
            )
        question = make_count(graph, random.Random(seed))
        if question is None:
            raise RuntimeError(f"count question could not be constructed at target {target}")
        independent = evaluate_oracle(graph, question.program, question.arguments)
        if independent.answer != question.answer:
            raise RuntimeError(f"independent oracle mismatch at target {target}")
        graph_report = validate_graph(graph, spec=question)

        width_value = graph.metadata.get("canvas_width_hint")
        height_value = graph.metadata.get("canvas_height_hint")
        if not isinstance(width_value, int) or not isinstance(height_value, int):
            raise RuntimeError(f"graph has invalid canvas hints at target {target}")
        width = width_value
        height = height_value
        png_height = round(PNG_WIDTH * height / width)
        print(
            f"[{target}] routing {len(graph.connections)} edges on {width}x{height} canvas",
            flush=True,
        )
        geometry = build_geometry(
            graph,
            svg_width=width,
            svg_height=height,
            font_size=16,
            layout_key=graph.layout_key,
        )
        hint_rejections = geometry.diagnostics.get("hint_rejections")
        if isinstance(hint_rejections, list) and hint_rejections:
            print(
                f"[{target}] rejected waypoint hints: {len(hint_rejections)}",
                flush=True,
            )
        graph, crossing_status = reconcile_crossing_declarations(graph, geometry)
        frame = compute_content_view_box(geometry, png_width=PNG_WIDTH, png_height=png_height)
        svg = render_svg(
            graph,
            geometry,
            svg_width=width,
            svg_height=height,
            font_size=16,
            profile="industrial_cad",
            debug_overlays=False,
            view_box=frame,
            png_width=PNG_WIDTH,
            png_height=png_height,
        )
        png = render_png(svg, width=PNG_WIDTH, height=png_height)
        artifacts = RenderArtifacts(
            graph=graph,
            geometry=geometry,
            svg_text=svg,
            svg_hash=_sha256(svg.encode("utf-8")),
            png_bytes=png,
            png_hash=_sha256(png),
            render_profile="industrial_cad",
            view_box=frame,
        )
        # Keep the detailed geometry audit, including any fatal crossing or
        # attachment findings, alongside the independent validation layers.
        from pidfactory.pipeline import audit_artifact_quality

        quality_report = audit_artifact_quality(
            artifacts,
            png_width=PNG_WIDTH,
            png_height=png_height,
            font_size=16,
            svg_ref=f"{target}_{seed}.svg",
        )
        quality_details = [
            f"{item.code}: {item.detail}"
            for item in quality_report.violations
            if item.severity.value == "fatal"
        ]
        reports = validate_artifacts(
            artifacts,
            question,
            png_width=PNG_WIDTH,
            png_height=png_height,
            font_size=16,
            svg_ref=f"{target}_{seed}.svg",
            quality=quality_report,
        )
        failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
        directory = f"samples/{target}"
        for child in ("images", "diagrams", "graphs", "geometry", "validation", "private"):
            (output / directory / child).mkdir(parents=True, exist_ok=True)
        base = output / directory
        (base / "images" / f"{target}.png").write_bytes(png)
        (base / "diagrams" / f"{target}.svg").write_text(svg, encoding="utf-8")
        _write_json(base / "graphs" / f"{target}.json", graph.model_dump(mode="json"))
        _write_json(base / "geometry" / f"{target}.json", geometry.to_dict())
        _write_json(
            base / "validation" / f"{target}.json",
            {
                "reports": {name: report.to_dict() for name, report in reports.items()},
                "quality_violations": [
                    item.model_dump(mode="json") for item in quality_report.violations
                ],
                "geometry_diagnostics": geometry.diagnostics,
            },
        )
        _write_json(
            base / "private" / f"{target}_answer_key.json",
            {
                "seed": seed,
                "question": question.model_dump(mode="json"),
                "independent_oracle_answer": independent.answer,
            },
        )
        status = (
            "accepted" if graph_report.ok and not failed and not quality_details else "rejected"
        )
        record = {
            "target_symbols": target,
            "seed": seed,
            "component_count": len(graph.components),
            "junction_count": len(graph.junctions),
            "connection_count": len(graph.connections),
            "regional_modules": graph.metadata["module_count"],
            "crossings": len(geometry.crossings),
            "crossing_reconciliation": crossing_status,
            "graph_valid": graph_report.ok,
            "failed_layers": failed,
            "fatal_visual_findings": quality_details,
            "png": f"{directory}/images/{target}.png",
            "svg": f"{directory}/diagrams/{target}.svg",
            "graph": f"{directory}/graphs/{target}.json",
            "private_answer_key": f"{directory}/private/{target}_answer_key.json",
            "image_sha256": artifacts.png_hash,
            "svg_sha256": artifacts.svg_hash,
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "status": status,
        }
        records.append(record)
        print(
            f"[{target}] {status}; graph={graph_report.ok}; failures={failed}; "
            f"visual_fatal={len(quality_details)}; elapsed={record['elapsed_seconds']}s",
            flush=True,
        )

    manifest = {
        "experiment": "industrial_mesh_experiment_v2",
        "layout_strategy": layout_strategy,
        "topology_strategy": topology_strategy,
        "seed_base": SEED,
        "targets": list(targets),
        "png_width": PNG_WIDTH,
        "samples": records,
    }
    _write_json(output / "manifest.json", manifest)
    _contact_sheet(output, records)
    return manifest


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("runs/irregular_network_experiment_v1"),
    )
    parser.add_argument(
        "--topology",
        choices=("regional", "dense_hybrid"),
        default="regional",
    )
    parser.add_argument("--target", type=int, choices=TARGETS)
    parser.add_argument(
        "--layout",
        choices=("regions", "dense_hybrid", "authored", "force"),
        default="regions",
    )
    args = parser.parse_args()
    generate(
        args.out,
        (args.target,) if args.target is not None else TARGETS,
        layout_strategy=args.layout,
        topology_strategy=args.topology,
    )
