#!/usr/bin/env python3
"""Generate a validated gallery from the branched-region network grammar."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any, cast

from PIL import Image, ImageDraw, ImageOps

from pidfactory.diversity import topology_classes
from pidfactory.domain.industrial_network import (
    IndustrialArchitecture,
    build_industrial_region_network_v4,
)
from pidfactory.domain.schema import DiagramGraph, EdgeKind, PortMedium
from pidfactory.oracle import QuestionSpec, make_multi_constraint_route_question
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph

SCALES = (("D1", 25), ("D2", 50), ("D3", 100), ("D4", 150))
ARCHITECTURES: tuple[IndustrialArchitecture, ...] = (
    "separation_recovery",
    "pump_distribution",
    "heat_recovery",
    "interconnected_regions",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _list_length(value: object) -> int:
    return len(value) if isinstance(value, list) else 0


def _process_only(graph: DiagramGraph) -> DiagramGraph:
    process_components = []
    for component in graph.components:
        ports = tuple(port for port in component.ports if port.medium is PortMedium.PROCESS)
        if not ports:
            continue
        transitions = tuple(
            transition
            for transition in component.internal_transitions
            if transition.medium is PortMedium.PROCESS
        )
        process_components.append(
            component.model_copy(update={"ports": ports, "internal_transitions": transitions})
        )
    process_edges = tuple(edge for edge in graph.connections if edge.kind is EdgeKind.PROCESS_PIPE)
    referenced_junctions = {
        endpoint.id
        for edge in process_edges
        for endpoint in (edge.source, edge.target)
        if endpoint.kind == "junction"
    }
    return graph.model_copy(
        update={
            "components": tuple(process_components),
            "connections": process_edges,
            "junctions": tuple(
                junction for junction in graph.junctions if junction.id in referenced_junctions
            ),
        }
    )


def _question(graph: DiagramGraph, seed: int, positive: bool) -> QuestionSpec:
    chains = graph.metadata["instrumentation_chains"]
    if not isinstance(chains, list) or len(chains) < 2:
        raise ValueError("branch network needs two instrument chains for a matched question")
    start = seed % len(chains)
    ordered = chains[start:] + chains[:start]
    for required_chain in ordered:
        excluded_candidates = (
            [required_chain]
            if not positive
            else [chain for chain in ordered if chain is not required_chain]
        )
        for excluded_chain in excluded_candidates:
            question = make_multi_constraint_route_question(
                graph,
                source_id="INLET",
                target_id="OUTLET",
                required_ids=(str(required_chain["vessel_id"]),),
                excluded_ids=(str(excluded_chain["control_valve_id"]),),
            )
            if question.answer is not positive:
                continue
            result = evaluate_oracle(graph, question.program, question.arguments)
            if result.answer != question.answer:
                raise ValueError("question constructor and executable oracle disagree")
            return question
    raise ValueError("could not construct the requested constrained-route answer class")


def _contact_sheet(records: list[dict[str, Any]], destination: Path) -> None:
    cell_width, cell_height, header_height = 900, 680, 46
    sheet = Image.new("RGB", (len(ARCHITECTURES) * cell_width, len(SCALES) * cell_height), "white")
    draw = ImageDraw.Draw(sheet)
    for record in records:
        with Image.open(destination / record["png"]) as source:
            thumbnail = ImageOps.contain(
                source.convert("RGB"),
                (cell_width - 28, cell_height - header_height - 20),
            )
        row = record["scale_index"]
        column = record["architecture_index"]
        left, top = column * cell_width, row * cell_height
        caption = (
            f"{record['band']} | {record['component_count']} components | "
            f"{record['architecture']} | {record['answer']}"
        )
        draw.text((left + 14, top + 12), caption, fill="#142033")
        x = left + (cell_width - thumbnail.width) // 2
        y = top + header_height + (cell_height - header_height - thumbnail.height) // 2
        sheet.paste(thumbnail, (x, y))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination / "contact_sheet.png", format="PNG", optimize=True)


def generate(output: Path, seed: int, max_attempts: int) -> dict[str, Any]:
    started = time.monotonic()
    output.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []
    private_answers: dict[str, Any] = {}
    rejects: list[dict[str, Any]] = []

    for scale_index, (band, target_components) in enumerate(SCALES):
        for architecture_index, architecture in enumerate(ARCHITECTURES):
            accepted = False
            for attempt in range(max_attempts):
                case_seed = (
                    seed + scale_index * 10_007 + architecture_index * 1_009 + attempt * 97_409
                )
                try:
                    graph = build_industrial_region_network_v4(
                        case_seed,
                        target_components=target_components,
                        architecture=architecture,
                    )
                except (ValueError, RuntimeError) as error:
                    rejects.append(
                        {
                            "band": band,
                            "architecture": architecture,
                            "seed": case_seed,
                            "stage": "construction",
                            "reason": str(error),
                        }
                    )
                    continue
                graph_report = validate_graph(graph)
                if not graph_report.ok:
                    rejects.append(
                        {
                            "band": band,
                            "architecture": architecture,
                            "seed": case_seed,
                            "stage": "graph",
                            "codes": graph_report.failed_codes(),
                        }
                    )
                    continue
                try:
                    positive = (scale_index + architecture_index) % 2 == 0
                    question = _question(graph, case_seed, positive)
                except (ValueError, RuntimeError) as error:
                    rejects.append(
                        {
                            "band": band,
                            "architecture": architecture,
                            "seed": case_seed,
                            "stage": "question",
                            "reason": str(error),
                        }
                    )
                    continue

                grid = cast(dict[str, object], graph.metadata["grid"])
                svg_width = cast(int, grid["canvas_width_hint"])
                svg_height = cast(int, grid["canvas_height_hint"])
                png_width = 4000
                png_height = round(png_width * svg_height / svg_width)
                build_started = time.monotonic()
                artifacts = render_graph(
                    graph,
                    svg_width=svg_width,
                    svg_height=svg_height,
                    font_size=17,
                    png_width=png_width,
                    png_height=png_height,
                    profile="industrial_cad",
                )
                reports = validate_artifacts(
                    artifacts,
                    question,
                    png_width=png_width,
                    png_height=png_height,
                    font_size=17,
                    svg_ref=f"diagrams/{graph.id}.svg",
                )
                failed = [name for name, report in reports.items() if not report.ok]
                if failed:
                    rejects.append(
                        {
                            "band": band,
                            "architecture": architecture,
                            "seed": case_seed,
                            "stage": "saved_artifacts",
                            "codes": {name: reports[name].failed_codes() for name in failed},
                        }
                    )
                    continue

                request_id = _sha256(
                    f"{graph.id}\0{question.prompt}\0{artifacts.png_hash}".encode()
                )[:16]
                png_path = f"images/{request_id}.png"
                svg_path = f"diagrams/{request_id}.svg"
                graph_path = f"graphs/{request_id}.json"
                report_path = f"validation/{request_id}.json"
                task_path = f"private/tasks/{request_id}.json"
                for relative in (png_path, svg_path, graph_path, report_path, task_path):
                    (output / relative).parent.mkdir(parents=True, exist_ok=True)
                (output / png_path).write_bytes(artifacts.png_bytes)
                (output / svg_path).write_text(artifacts.svg_text, encoding="utf-8")
                _write_json(output / graph_path, graph.model_dump(mode="json"))
                _write_json(
                    output / report_path,
                    {name: report.model_dump(mode="json") for name, report in reports.items()},
                )
                _write_json(output / task_path, question.model_dump(mode="json"))
                requests.append(
                    {
                        "request_id": request_id,
                        "image": png_path,
                        "image_sha256": artifacts.png_hash,
                        "question": question.prompt,
                        "response_format": "Return only the answer value.",
                    }
                )
                private_answers[request_id] = {
                    "answer": question.answer,
                    "answer_type": question.answer_type.value,
                    "task": task_path,
                    "oracle_program": question.program,
                    "oracle_arguments": question.arguments,
                }

                components_by_type: dict[str, int] = {}
                for component in graph.components:
                    components_by_type[component.type.value] = (
                        components_by_type.get(component.type.value, 0) + 1
                    )
                edge_counts = {
                    kind.value: sum(edge.kind is kind for edge in graph.connections)
                    for kind in EdgeKind
                }
                records.append(
                    {
                        "request_id": request_id,
                        "band": band,
                        "scale_index": scale_index,
                        "architecture_index": architecture_index,
                        "architecture": architecture,
                        "seed": case_seed,
                        "component_count": len(graph.components),
                        "junction_count": len(graph.junctions),
                        "connection_count": len(graph.connections),
                        "region_count": graph.metadata["region_count"],
                        "branch_counts": graph.metadata["branch_counts"],
                        "stage_topologies": graph.metadata["stage_topologies"],
                        "local_bypasses": graph.metadata["local_bypass_count"],
                        "cross_region_bypasses": _list_length(
                            graph.metadata["cross_region_bypass_ids"]
                        ),
                        "declared_crossings": _list_length(graph.metadata["crossing_ids"]),
                        "instrument_chains": graph.metadata["instrument_chain_count"],
                        "components_by_type": components_by_type,
                        "connections_by_type": edge_counts,
                        "question": question.prompt,
                        "difficulty": question.difficulty,
                        "png": png_path,
                        "svg": svg_path,
                        "graph": graph_path,
                        "validation": report_path,
                        "png_sha256": artifacts.png_hash,
                        "svg_sha256": artifacts.svg_hash,
                        "graph_sha256": _sha256((output / graph_path).read_bytes()),
                        "generation_and_validation_seconds": round(
                            time.monotonic() - build_started, 3
                        ),
                        "validation_layers": {name: report.ok for name, report in reports.items()},
                        "process_only_topology_graph": _process_only(graph).model_dump(mode="json"),
                    }
                )
                accepted = True
                break
            if not accepted:
                raise RuntimeError(
                    f"no validated image for {band}/{architecture} after {max_attempts} attempts"
                )

    process_topologies: dict[str, int] = {}
    full_topologies: dict[str, int] = {}
    for scale_index, (band, _) in enumerate(SCALES):
        band_records = [item for item in records if item["scale_index"] == scale_index]
        process_graphs = [
            DiagramGraph.model_validate(item["process_only_topology_graph"])
            for item in band_records
        ]
        full_graphs = [
            DiagramGraph.model_validate(json.loads((output / item["graph"]).read_text()))
            for item in band_records
        ]
        process_topologies[band] = len(topology_classes(process_graphs))
        full_topologies[band] = len(topology_classes(full_graphs))
        for item in band_records:
            item.pop("process_only_topology_graph")

    request_bytes = "".join(json.dumps(item, sort_keys=True) + "\n" for item in requests)
    (output / "inference_requests.jsonl").write_text(request_bytes, encoding="utf-8")
    _write_json(output / "private" / "answer_key.json", private_answers)
    _write_json(output / "rejections.json", rejects)
    _contact_sheet(records, output)

    report = {
        "profile": "industrial_region_network_v4",
        "seed": seed,
        "target_cells": [{"band": band, "requested_components": count} for band, count in SCALES],
        "architectures": list(ARCHITECTURES),
        "attempted_cells": len(SCALES) * len(ARCHITECTURES) + len(rejects),
        "accepted_images": len(records),
        "rejected_attempts": len(rejects),
        "acceptance_rate": round(len(records) / (len(records) + len(rejects)), 4),
        "total_wall_seconds": round(time.monotonic() - started, 3),
        "process_only_topology_classes_by_band": process_topologies,
        "complete_typed_topology_classes_by_band": full_topologies,
        "records": records,
        "answer_free_request_sha256": _sha256(request_bytes.encode()),
    }
    _write_json(output / "manifest.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/evidence/industrial_region_network_gallery_v4"),
    )
    parser.add_argument("--seed", type=int, default=627)
    parser.add_argument("--max-attempts", type=int, default=4)
    args = parser.parse_args()
    report = generate(args.output, args.seed, args.max_attempts)
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "accepted_images",
                    "rejected_attempts",
                    "acceptance_rate",
                    "total_wall_seconds",
                    "process_only_topology_classes_by_band",
                    "complete_typed_topology_classes_by_band",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
