#!/usr/bin/env python3
"""Render a reproducible industrial-scale gallery and answer-free requests."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageOps

from pidfactory.diversity import topology_classes
from pidfactory.domain.industrial_scale import build_industrial_scale_v1
from pidfactory.domain.schema import ComponentType, EdgeKind
from pidfactory.oracle import (
    QuestionSpec,
    make_multi_constraint_route_question,
    make_port_aware_path,
)
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts

SCALES = (
    ("D1", 3, 6, 26),
    ("D2", 5, 8, 52),
    ("D3", 8, 10, 98),
    ("D4", 12, 11, 158),
)
ARCHITECTURES = (
    "parallel_headers",
    "independent_trains",
    "dual_feed_groups",
    "dual_product_groups",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _question_for_graph(graph: Any, seed: int, target_answer: bool) -> QuestionSpec:
    chains = graph.metadata["instrumentation_chains"]
    feed_groups = graph.metadata["feed_groups"]
    product_groups = graph.metadata["product_groups"]
    inlets = sorted(
        (item for item in graph.components if item.type is ComponentType.INLET),
        key=lambda item: item.id,
    )
    outlets = sorted(
        (item for item in graph.components if item.type is ComponentType.OUTLET),
        key=lambda item: item.id,
    )
    for chain in chains:
        row = chain["train_index"]
        feed_index = next(index for index, group in enumerate(feed_groups) if row in group)
        product_index = next(index for index, group in enumerate(product_groups) if row in group)
        if target_answer:
            other = next(
                (
                    candidate
                    for candidate in chains
                    if candidate["train_index"] != row
                    and (
                        graph.metadata["architecture"] == "independent_trains"
                        or (
                            candidate["train_index"] in feed_groups[feed_index]
                            and candidate["train_index"] in product_groups[product_index]
                        )
                    )
                ),
                None,
            )
            if other is None:
                continue
            excluded_id = other["control_valve_id"]
        else:
            excluded_id = chain["control_valve_id"]
        question = make_multi_constraint_route_question(
            graph,
            source_id=inlets[feed_index].id,
            target_id=outlets[product_index].id,
            required_ids=(chain["vessel_id"],),
            excluded_ids=(excluded_id,),
        )
        if question.answer is target_answer:
            return question
    fallback_question = make_port_aware_path(graph, random.Random(seed))
    if fallback_question is None:
        raise RuntimeError(f"no supported question could be constructed for {graph.id}")
    return fallback_question


def _draw_contact_sheet(records: list[dict[str, Any]], output: Path) -> None:
    columns = len(ARCHITECTURES)
    cell_width, cell_height, header_height = 800, 620, 48
    rows = len(SCALES)
    sheet = Image.new("RGB", (columns * cell_width, rows * cell_height), "white")
    draw = ImageDraw.Draw(sheet)
    for record in records:
        source = Image.open(record["png_path"]).convert("RGB")
        thumb = ImageOps.contain(source, (cell_width - 24, cell_height - header_height - 18))
        row = record["scale_index"]
        column = record["architecture_index"]
        cell_x, cell_y = column * cell_width, row * cell_height
        label = (
            f"{record['difficulty_band']}  |  {record['component_count']} components  |  "
            f"{record['architecture']}"
        )
        draw.text((cell_x + 12, cell_y + 12), label, fill="#152238")
        x = cell_x + (cell_width - thumb.width) // 2
        y = cell_y + header_height + (cell_height - header_height - thumb.height) // 2
        sheet.paste(thumb, (x, y))
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output, format="PNG", optimize=True)


def generate_gallery(output: Path, seed: int) -> dict[str, Any]:
    started_all = time.monotonic()
    records: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []
    answer_key: dict[str, Any] = {}
    output.mkdir(parents=True, exist_ok=True)

    for scale_index, (band, trains, equipment_per_train, _) in enumerate(SCALES):
        for architecture_index, architecture in enumerate(ARCHITECTURES):
            case_seed = seed + 1009 * scale_index + 97 * architecture_index
            build_started = time.monotonic()
            graph = build_industrial_scale_v1(
                case_seed,
                trains=trains,
                equipment_per_train=equipment_per_train,
                architecture=architecture,
            )
            desired_answer = (scale_index + architecture_index) % 2 == 0
            question = _question_for_graph(graph, case_seed, desired_answer)
            oracle = evaluate_oracle(graph, question.program, question.arguments)
            if oracle.answer != question.answer:
                raise RuntimeError(f"question/oracle disagreement for {graph.id}")

            svg_width = 3500
            svg_height = max(1800, int(320 + 230 * trains + 500))
            png_width = 2400
            png_height = max(1200, round(png_width * svg_height / svg_width))
            artifacts = render_graph(
                graph,
                svg_width=svg_width,
                svg_height=svg_height,
                font_size=14,
                png_width=png_width,
                png_height=png_height,
                profile="industrial_cad",
            )
            reports = validate_artifacts(
                artifacts,
                question,
                png_width=png_width,
                png_height=png_height,
                font_size=14,
                svg_ref=f"diagrams/{graph.id}.svg",
            )
            failed = [name for name, report in reports.items() if not report.ok]
            if failed:
                raise RuntimeError(f"saved-artifact validation failed for {graph.id}: {failed}")

            request_id = _sha256(f"{graph.id}\0{question.prompt}".encode())[:16]
            image_path = output / "images" / f"{request_id}.png"
            svg_path = output / "diagrams" / f"{request_id}.svg"
            graph_path = output / "graphs" / f"{request_id}.json"
            task_path = output / "tasks" / f"{request_id}.json"
            validation_path = output / "validation" / f"{request_id}.json"
            image_path.parent.mkdir(parents=True, exist_ok=True)
            svg_path.parent.mkdir(parents=True, exist_ok=True)
            image_path.write_bytes(artifacts.png_bytes)
            svg_path.write_text(artifacts.svg_text, encoding="utf-8")
            _write_json(graph_path, graph.model_dump(mode="json"))
            _write_json(task_path, question.model_dump(mode="json"))
            _write_json(
                validation_path,
                {name: report.model_dump(mode="json") for name, report in reports.items()},
            )

            type_counts: dict[str, int] = {}
            for component in graph.components:
                type_counts[component.type.value] = type_counts.get(component.type.value, 0) + 1
            edge_counts = {
                kind.value: sum(edge.kind is kind for edge in graph.connections)
                for kind in EdgeKind
            }
            record = {
                "request_id": request_id,
                "difficulty_band": band,
                "architecture": architecture,
                "seed": case_seed,
                "component_count": len(graph.components),
                "junction_count": len(graph.junctions),
                "connection_count": len(graph.connections),
                "components_by_type": type_counts,
                "connections_by_type": edge_counts,
                "question_program": question.program,
                "answer_type": question.answer_type.value,
                "png": f"images/{request_id}.png",
                "svg": f"diagrams/{request_id}.svg",
                "graph": f"graphs/{request_id}.json",
                "validation": f"validation/{request_id}.json",
                "png_sha256": artifacts.png_hash,
                "svg_sha256": artifacts.svg_hash,
                "graph_sha256": _sha256(graph_path.read_bytes()),
                "generation_seconds": round(time.monotonic() - build_started, 3),
                "validation_layers": {name: report.ok for name, report in reports.items()},
            }
            records.append(record)
            answer_key[request_id] = {
                "answer": question.answer,
                "answer_type": question.answer_type.value,
                "program": question.program,
                "arguments": question.arguments,
                "family": question.family.value,
                "architecture": architecture,
                "difficulty_band": band,
            }
            requests.append(
                {
                    "request_id": request_id,
                    "image": f"images/{request_id}.png",
                    "question": question.prompt,
                    "response_format": "Answer only. For a Boolean task, respond true or false.",
                }
            )
            record["png_path"] = image_path
            record["scale_index"] = scale_index
            record["architecture_index"] = architecture_index

    classes = topology_classes(
        [
            build_industrial_scale_v1(
                record["seed"],
                trains=SCALES[record["scale_index"]][1],
                equipment_per_train=SCALES[record["scale_index"]][2],
                architecture=record["architecture"],
            )
            for record in records
        ]
    )
    _draw_contact_sheet(records, output / "contact-sheet.png")
    for record in records:
        record.pop("png_path")
        record.pop("scale_index")
        record.pop("architecture_index")
    (output / "inference").mkdir(parents=True, exist_ok=True)
    (output / "inference" / "requests.jsonl").write_text(
        "".join(json.dumps(item, sort_keys=True) + "\n" for item in requests),
        encoding="utf-8",
    )
    _write_json(output / "private" / "answer_key.json", answer_key)
    manifest = {
        "dataset_id": "industrial_scale_gallery_v2",
        "profile": "industrial_scale_v1",
        "seed": seed,
        "render_profile": "industrial_cad",
        "planned_cases": len(SCALES) * len(ARCHITECTURES),
        "accepted_cases": len(records),
        "full_validation_acceptance": f"{len(records)}/{len(records)} planned cases",
        "typed_topology_classes": len(classes),
        "total_generation_seconds": round(time.monotonic() - started_all, 3),
        "difficulty_bands": [
            {
                "band": band,
                "requested_components": requested,
                "accepted_component_counts": sorted(
                    item["component_count"] for item in records if item["difficulty_band"] == band
                ),
            }
            for band, _, _, requested in SCALES
        ],
        "architectures": list(ARCHITECTURES),
        "validation_layers": ["graph", "oracle", "geometry", "image", "visual_quality", "raster"],
        "records": records,
        "limitations": [
            "These are synthetic process schematics, not operational plant P&IDs.",
            "The scale grammar uses repeated process lanes; architecture variation is currently bounded to header groupings and independent trains.",
            "The industrial CAD profile is an engineering-inspired renderer, not a standards implementation.",
            "Difficulty bands describe construction scale, not measured model difficulty.",
            "The listed acceptance rate applies only to the declared 16-case seed and architecture matrix.",
        ],
    }
    _write_json(output / "manifest.json", manifest)
    readme = """# Industrial-scale generator gallery v2\n\nThis gallery contains original synthetic diagrams generated by `industrial_scale_v1`. Its four architecture variants use shared feed and collection headers, independent process trains, two feed groups, or two product groups. Each public record includes the semantic graph, question, validation report, SVG and PNG. The answer-free model requests are in `inference/requests.jsonl`. Full answer-bearing task records and the owner answer key are generated locally under `tasks/` and `private/`; repository ignore rules keep them out of Git.\n\n![Generated industrial-scale diagrams](contact-sheet.png)\n\nRun from the repository root:\n\n```sh\nuv run python scripts/generate_industrial_scale_gallery.py --output docs/evidence/industrial_scale_gallery_v2 --seed 31415\n```\n\nThe four construction bands contain 26-30, 52-60, 98-112 and 158-180 semantic components, respectively. All 16 planned cases must pass graph, oracle, geometry, image, visual-quality and raster checks before the gallery is accepted. The measured acceptance statement is limited to this fixed matrix. These are not professional engineering drawings or certified P&IDs.\n"""
    (output / "README.md").write_text(readme, encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/evidence/industrial_scale_gallery_v2"),
    )
    parser.add_argument("--seed", type=int, default=31415)
    args = parser.parse_args()
    manifest = generate_gallery(args.output, args.seed)
    print(
        f"accepted={manifest['accepted_cases']}/{manifest['planned_cases']} "
        f"typed_topology_classes={manifest['typed_topology_classes']} "
        f"runtime_s={manifest['total_generation_seconds']:.3f} "
        f"output={args.output}"
    )


if __name__ == "__main__":
    main()
