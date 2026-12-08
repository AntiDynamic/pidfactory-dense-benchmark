#!/usr/bin/env python3
"""Build verified larger networks with interacting route constraints."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, cast

from PIL import Image, ImageDraw

from pidfactory.advanced_synthesis import (
    synthesize_interacting_route_constraints,
    synthesize_witness_first_route_family,
)
from pidfactory.canonical import canonical_hash
from pidfactory.diversity import topology_classes
from pidfactory.domain.composition import (
    CompositionSpec,
    WitnessFirstSpec,
    synthesize_process_network,
)
from pidfactory.layout.planner import adaptive_canvas_size
from pidfactory.layout.routing import build_geometry
from pidfactory.marker_labels import neutralize_marker_labels
from pidfactory.pipeline import (
    audit_artifact_quality,
    prepare_graph_geometry,
    render_graph,
    validate_artifacts,
)
from pidfactory.runverifier import validate_saved_svg
from pidfactory.validate import validate_graph
from pidfactory.visual_reconstruction import (
    verify_png_raster_support,
    verify_svg_process_graph,
)

SEEDS = (512, 517, 525, 549)
REJECTED_LAYOUT_PROBES = (516,)
SVG_WIDTH = 5000
SVG_HEIGHT = 1000
FONT_SIZE = 26
PNG_WIDTH = 5000


def raster_dimensions(
    logical_width: float,
    logical_height: float,
    *,
    raster_width: int = PNG_WIDTH,
) -> tuple[int, int]:
    """Fit the raster to the expanded logical canvas without clipping its aspect ratio."""
    if logical_width <= 0 or logical_height <= 0 or raster_width <= 0:
        raise ValueError("logical canvas and raster width must be positive")
    return raster_width, max(1, round(raster_width * logical_height / logical_width))


def build_showcase(
    output: Path,
    *,
    seeds: tuple[int, ...] = SEEDS,
    requests: tuple[tuple[int, int, int, int], ...] | None = None,
    construction: str = "graph_first",
) -> dict[str, Any]:
    """Generate, serialize, and independently audit advanced route tasks."""
    if requests is None and not seeds:
        raise ValueError("at least one deterministic seed is required")
    specifications = (
        requests if requests is not None else tuple((seed, 6, 18, 24) for seed in seeds)
    )
    if not specifications:
        raise ValueError("at least one composition request is required")
    if construction not in {"graph_first", "witness_first"}:
        raise ValueError("construction must be graph_first or witness_first")
    directories = {name: output / name for name in ("diagrams", "graphs", "questions")}
    for directory in directories.values():
        directory.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    graphs = []
    thumbnails: list[tuple[str, Image.Image]] = []
    rejected_layout_candidates: list[dict[str, Any]] = []
    for seed in REJECTED_LAYOUT_PROBES:
        probe_graph = synthesize_process_network(
            5000 + seed,
            CompositionSpec(
                route_count=6,
                min_equipment_count=18,
                max_equipment_count=24,
                min_parallel_depth=2,
                max_parallel_depth=3,
                seed=seed,
            ),
        )
        probe_geometry = build_geometry(
            probe_graph,
            svg_width=SVG_WIDTH,
            svg_height=SVG_HEIGHT,
            font_size=FONT_SIZE,
        )
        conflicts = probe_geometry.diagnostics["hard_conflict_edges"]
        if conflicts:
            rejected_layout_candidates.append(
                {
                    "seed": seed,
                    "status": "rejected",
                    "reason": "router produced hard segment-contact conflicts",
                    "conflicting_edges": conflicts,
                    "crossings": [
                        {
                            "id": crossing.id,
                            "edge_ids": crossing.edge_ids,
                            "point": crossing.point.as_list(),
                        }
                        for crossing in probe_geometry.crossings
                    ],
                }
            )
    for index, (seed, route_count, min_equipment, max_equipment) in enumerate(
        specifications, start=1
    ):
        stem = f"network-{index:02d}"
        try:
            base = 5000 + seed
            if construction == "witness_first":
                example = synthesize_witness_first_route_family(
                    base,
                    WitnessFirstSpec(
                        route_count=route_count,
                        min_equipment_count=min_equipment,
                        max_equipment_count=max_equipment,
                        min_parallel_depth=2,
                        max_parallel_depth=4,
                        seed=seed,
                    ),
                )
                graph, family = example.graph, example.family
            else:
                graph = synthesize_process_network(
                    base,
                    CompositionSpec(
                        route_count=route_count,
                        min_equipment_count=min_equipment,
                        max_equipment_count=max_equipment,
                        min_parallel_depth=2,
                        max_parallel_depth=4,
                        seed=seed,
                    ),
                )
                family = None
            graph, crossing_status = prepare_graph_geometry(
                graph,
                svg_width=SVG_WIDTH,
                svg_height=SVG_HEIGHT,
                font_size=FONT_SIZE,
            )
            graph = neutralize_marker_labels(graph, seed)
            graph, crossing_status = prepare_graph_geometry(
                graph,
                svg_width=SVG_WIDTH,
                svg_height=SVG_HEIGHT,
                font_size=FONT_SIZE,
            )
            logical_width, logical_height = adaptive_canvas_size(
                graph, canvas_width=SVG_WIDTH, canvas_height=SVG_HEIGHT
            )
            png_width, png_height = raster_dimensions(logical_width, logical_height)
            if family is None:
                family = synthesize_interacting_route_constraints(graph)
            graph_report = validate_graph(graph)
            if not graph_report.ok:
                raise RuntimeError(
                    f"seed {seed} graph validation failed: {graph_report.failed_codes()}"
                )
            artifacts = render_graph(
                graph,
                svg_width=SVG_WIDTH,
                svg_height=SVG_HEIGHT,
                font_size=FONT_SIZE,
                png_width=png_width,
                png_height=png_height,
            )
            # Save each rendered candidate before auditing it. Rejected images
            # remain inspectable alongside the rejection record so a visual
            # failure can be diagnosed and reproduced.
            png_path = directories["diagrams"] / f"{stem}.png"
            svg_path = directories["diagrams"] / f"{stem}.svg"
            graph_path = directories["graphs"] / f"{stem}.json"
            png_path.write_bytes(artifacts.png_bytes)
            svg_path.write_text(artifacts.svg_text, encoding="utf-8")
            graph_path.write_text(graph.model_dump_json(indent=2) + "\n", encoding="utf-8")
            quality = audit_artifact_quality(
                artifacts,
                png_width=png_width,
                png_height=png_height,
                font_size=FONT_SIZE,
                svg_ref=f"diagrams/{stem}.svg",
            )
            reports = validate_artifacts(
                artifacts,
                family.primary,
                png_width=png_width,
                png_height=png_height,
                font_size=FONT_SIZE,
                svg_ref=f"diagrams/{stem}.svg",
                quality=quality,
            )
            failed = {
                name: result.failed_codes() for name, result in reports.items() if not result.ok
            }
            if failed or not quality.ok:
                raise RuntimeError(
                    f"{stem} failed artifact validation: {failed}; "
                    f"quality_violations={[item.model_dump(mode='json') for item in quality.violations]}"
                )

            saved_svg_errors = validate_saved_svg(
                svg_path.read_text(encoding="utf-8"),
                graph,
                artifacts.geometry,
                expected_view_box=artifacts.view_box,
            )
            if saved_svg_errors:
                raise RuntimeError(f"{stem} serialized SVG failed: {saved_svg_errors}")

            raster = verify_png_raster_support(artifacts.svg_text, artifacts.png_bytes)
            if not raster.supported:
                raise RuntimeError(f"{stem} PNG raster verification failed: {raster.issues}")
            question_records: list[dict[str, Any]] = []
            for question_index, question in enumerate(family.questions, start=1):
                visual = verify_svg_process_graph(graph, artifacts.svg_text, question)
                if (
                    not visual.reconstruction.complete
                    or not visual.graph_relationships_match
                    or visual.answer_matches is not True
                ):
                    raise RuntimeError(
                        f"{stem} question {question_index} visual verification failed: "
                        f"{visual.issues}; raster={raster.issues}"
                    )
                question_path = directories["questions"] / f"{stem}-q{question_index}.json"
                question_path.write_text(
                    question.model_dump_json(indent=2) + "\n", encoding="utf-8"
                )
                question_records.append(
                    {
                        "question_file": f"questions/{question_path.name}",
                        "prompt": question.prompt,
                        "answer": question.answer,
                        "arguments": question.arguments,
                        "difficulty_features": question.difficulty,
                        "svg_reconstructed_answer": visual.recomputed_answer,
                        "png_raster_supported": raster.supported,
                    }
                )

            contract_key = (
                "witness_first_contract"
                if construction == "witness_first"
                else "composition_contract"
            )
            contract = cast(dict[str, object], graph.metadata[contract_key])
            crossing_ids = graph.metadata.get("crossing_ids", [])
            declared_crossing_count = len(crossing_ids) if isinstance(crossing_ids, list) else 0
            record = {
                "stem": stem,
                "seed": seed,
                "construction": construction,
                "requested": {
                    "route_count": route_count,
                    "equipment_count": [min_equipment, max_equipment],
                    "parallel_depth": [2, 4],
                    "interacting_constraints": 3,
                },
                "achieved": {
                    "route_count": contract["achieved_route_count"],
                    "equipment_count": contract["achieved_equipment_count"],
                    "component_count": len(graph.components),
                    "parallel_depth": contract["achieved_parallel_depth"],
                    "junction_count": len(graph.junctions),
                    "connection_count": len(graph.connections),
                    "declared_unconnected_crossings": declared_crossing_count,
                    "logical_canvas": [logical_width, logical_height],
                    "png_dimensions": [png_width, png_height],
                },
                "graph_hash": canonical_hash(graph.canonical_dict()),
                "png_sha256": hashlib.sha256(png_path.read_bytes()).hexdigest(),
                "svg_sha256": hashlib.sha256(svg_path.read_bytes()).hexdigest(),
                "validation": {
                    "graph": graph_report.ok,
                    "artifact_layers": {name: result.ok for name, result in reports.items()},
                    "visual_quality": quality.ok,
                    "saved_svg": not saved_svg_errors,
                    "crossing_declarations": crossing_status,
                },
                "constraint_certificate": family.certificate,
                "questions": question_records,
            }
            preview = Image.open(png_path).convert("RGB")
            preview.thumbnail((1500, 420))
            thumbnails.append((stem, preview.copy()))
            records.append(record)
            graphs.append(graph)
        except (RuntimeError, ValueError, AssertionError) as error:
            preserved = sorted(
                str(path.relative_to(output))
                for directory in directories.values()
                for path in directory.glob(f"{stem}*")
                if path.is_file()
            )
            rejected_layout_candidates.append(
                {
                    "seed": seed,
                    "requested": {
                        "route_count": route_count,
                        "equipment_count": [min_equipment, max_equipment],
                    },
                    "status": "rejected",
                    "reason": f"{type(error).__name__}: {error}",
                    "preserved_partial_artifacts": preserved,
                }
            )

    classes = topology_classes(graphs)
    class_for_index = {
        member: group_index + 1 for group_index, group in enumerate(classes) for member in group
    }
    for graph_index, record in enumerate(records):
        record["untyped_topology_class"] = class_for_index[graph_index]

    tile_width = 1540
    tile_height = 470
    sheet = Image.new("RGB", (tile_width, tile_height * max(1, len(thumbnails))), "white")
    draw = ImageDraw.Draw(sheet)
    if not thumbnails:
        draw.text((16, 16), "No candidates passed the configured validation gates", fill="black")
    for i, (stem, preview) in enumerate(thumbnails):
        y = i * tile_height
        draw.text((16, y + 8), stem, fill="black")
        sheet.paste(preview, (16, y + 36))
    sheet.save(output / "contact-sheet.png")

    report = {
        "schema_version": "advanced-composition-showcase-v2",
        "status": (
            "no_valid_candidates"
            if not records
            else "accepted_with_rejections"
            if rejected_layout_candidates
            else "accepted"
        ),
        "description": (
            f"Seeded {construction} process networks with exact route counts, randomized "
            "equipment identifiers, a negative constrained-route question and same-image "
            "single-exclusion positive controls."
        ),
        "render": {
            "svg_canvas": [SVG_WIDTH, SVG_HEIGHT],
            "png_width": PNG_WIDTH,
            "png_height_policy": "preserve expanded logical canvas aspect ratio",
            "font_size": FONT_SIZE,
        },
        "topology_class_count": len(classes),
        "rejected_request_count": sum(
            "requested" in candidate for candidate in rejected_layout_candidates
        ),
        "rejected_layout_candidates": rejected_layout_candidates,
        "records": records,
    }
    (output / "manifest.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    cards = "\n".join(
        f'<section><h2>{record["stem"]}</h2><img src="diagrams/{record["stem"]}.png" '
        f'alt="Generated process network {record["stem"]}"><p>{record["questions"][0]["prompt"]}'
        f" <b>Answer: {record['questions'][0]['answer']}</b></p></section>"
        for record in records
    )
    (output / "index.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>Advanced composition showcase</title>"
        "<style>body{font:16px system-ui;max-width:1500px;margin:2rem auto}img{max-width:100%;"
        "height:auto;border:1px solid #bbb}section{margin:3rem 0}</style>"
        f"<h1>Advanced composition showcase</h1>{cards}",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/evidence/advanced_composition_v2"),
    )
    parser.add_argument(
        "--request",
        action="append",
        nargs=4,
        type=int,
        metavar=("SEED", "ROUTES", "MIN_EQUIPMENT", "MAX_EQUIPMENT"),
        help=(
            "append an exact seeded synthesis request; repeat to build a varied showcase "
            "(defaults to the historical four-network request set)"
        ),
    )
    parser.add_argument(
        "--construction",
        choices=("graph_first", "witness_first"),
        default="graph_first",
        help="construct a graph first or build the route witnesses before graph expansion",
    )
    args = parser.parse_args()
    requests = tuple(tuple(values) for values in args.request) if args.request else None
    report = build_showcase(args.output, requests=requests, construction=args.construction)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "networks": len(report["records"]),
                "rejected_requests": report["rejected_request_count"],
                "status": report["status"],
                "untyped_topology_classes": report["topology_class_count"],
                "all_valid": bool(report["records"])
                and all(all(record["validation"].values()) for record in report["records"]),
            },
            sort_keys=True,
        )
    )
    return 0 if report["records"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
