#!/usr/bin/env python3
"""Freeze and validate one answer-changing industrial mesh family."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops

from pidfactory.domain.industrial_mesh import build_irregular_industrial_network
from pidfactory.domain.schema import ComponentType, DiagramGraph, QuestionFamily
from pidfactory.layout.routing import build_geometry, reconcile_crossing_declarations
from pidfactory.oracle import AnswerType, QuestionSpec, make_count
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pairs import make_edge_removal_counterfactual_specs
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _select_family(
    graph: DiagramGraph,
) -> tuple[str, tuple[QuestionSpec, QuestionSpec, DiagramGraph]]:
    vessels = sorted(
        (item for item in graph.components if item.type is ComponentType.VESSEL),
        key=lambda item: item.id,
    )
    for edge in graph.connections:
        if "bypass" not in edge.service:
            continue
        source_id = graph.endpoint_owner_id(edge.source)
        target_id = graph.endpoint_owner_id(edge.target)
        for vessel in vessels:
            result = make_edge_removal_counterfactual_specs(
                graph,
                edge_id=edge.id,
                source_id=source_id,
                target_id=target_id,
                avoid_id=vessel.id,
            )
            if result is not None:
                return edge.id, result
    raise RuntimeError("No pivotal bypass-edge intervention found for this seed")


def _make_global_route_questions(
    base: DiagramGraph, changed: DiagramGraph
) -> tuple[QuestionSpec, QuestionSpec]:
    """Ask a multi-hop shortest-route question over the complete drawing."""
    inlets = sorted(
        (item for item in base.components if item.type is ComponentType.INLET),
        key=lambda item: item.id,
    )
    outlets = sorted(
        (item for item in base.components if item.type is ComponentType.OUTLET),
        key=lambda item: item.id,
    )
    if not inlets or not outlets:
        raise RuntimeError("Global route question requires an inlet and outlet")
    source, target = inlets[0], outlets[0]
    arguments: dict[str, object] = {"source_id": source.id, "target_id": target.id}
    prompt = (
        f"How many depicted process-pipe segments are on the shortest directed route "
        f"from {source.tag} to {target.tag}?"
    )
    base_result = evaluate_oracle(base, "shortest_process_route_length", arguments)
    changed_result = evaluate_oracle(changed, "shortest_process_route_length", arguments)
    if base_result.answer == changed_result.answer:
        raise RuntimeError("The bypass removal did not change global shortest route length")
    if not isinstance(base_result.answer, int) or not isinstance(changed_result.answer, int):
        raise RuntimeError("Shortest-route oracle returned a non-integer result")
    if (
        len(base_result.edge_ids) != base_result.answer
        or len(changed_result.edge_ids) != changed_result.answer
    ):
        raise RuntimeError("Shortest-route witness length does not match the oracle answer")
    if min(base_result.answer, changed_result.answer) < 20:
        raise RuntimeError("Global route question did not require a sufficiently long path")

    def make_spec(answer: int, result: Any) -> QuestionSpec:
        return QuestionSpec(
            family=QuestionFamily.PATH,
            prompt=prompt,
            answer=answer,
            answer_type=AnswerType.INTEGER,
            accepted_answers=(answer,),
            solution=f"The shortest depicted directed route contains {answer} pipe segments.",
            program="shortest_process_route_length",
            arguments=arguments,
            component_ids=tuple(result.component_ids),
            edge_ids=tuple(result.edge_ids),
            difficulty={"hops": answer, "relevant_branches": 4, "crossings": 0},
        )

    return make_spec(base_result.answer, base_result), make_spec(
        changed_result.answer, changed_result
    )


def build(output: Path, *, seed: int = 670, width: int = 5000) -> dict[str, Any]:
    if output.exists() and any(output.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty output: {output}")
    output.mkdir(parents=True, exist_ok=True)

    graph = build_irregular_industrial_network(
        seed,
        target_symbols=50,
        layout_style="dense_hybrid",
        topology_style="dense_hybrid",
    )
    edge_id, family = _select_family(graph)
    base_spec, changed_spec, changed_graph = family
    base_global_spec, changed_global_spec = _make_global_route_questions(graph, changed_graph)
    if base_spec.prompt != changed_spec.prompt:
        raise RuntimeError("Pair questions differ")
    invariant_spec = make_count(graph, random.Random(seed + 1))
    if invariant_spec is None:
        raise RuntimeError("Could not construct the answer-preserving control question")
    invariant_base = evaluate_oracle(graph, invariant_spec.program, invariant_spec.arguments)
    invariant_changed = evaluate_oracle(
        changed_graph, invariant_spec.program, invariant_spec.arguments
    )
    if invariant_base.answer != invariant_changed.answer:
        raise RuntimeError("The selected control question is not invariant under edge removal")

    canvas_width = graph.metadata.get("canvas_width_hint")
    canvas_height = graph.metadata.get("canvas_height_hint")
    if not isinstance(canvas_width, int) or not isinstance(canvas_height, int):
        raise RuntimeError("Graph is missing integer canvas dimensions")
    height = round(width * canvas_height / canvas_width)
    font_size = 16

    # The two graph states differ in one process edge. Reconcile crossings
    # independently because removing a pipe may change which crossings exist.
    base_graph, base_crossings = reconcile_crossing_declarations(
        graph,
        build_geometry(
            graph,
            svg_width=canvas_width,
            svg_height=canvas_height,
            font_size=font_size,
            layout_key=graph.layout_key,
        ),
    )
    changed_graph, changed_crossings = reconcile_crossing_declarations(
        changed_graph,
        build_geometry(
            changed_graph,
            svg_width=canvas_width,
            svg_height=canvas_height,
            font_size=font_size,
            layout_key=changed_graph.layout_key,
        ),
    )

    states = (
        ("base", base_graph, base_spec, base_global_spec, base_crossings),
        ("edge_removed", changed_graph, changed_spec, changed_global_spec, changed_crossings),
    )
    public_records: list[dict[str, Any]] = []
    private_records: list[dict[str, Any]] = []
    for state_name, state_graph, spec, global_spec, crossing_status in states:
        if not validate_graph(state_graph, spec=spec).ok:
            raise RuntimeError(f"Graph validation failed for state {state_name}")
        if not validate_graph(state_graph, spec=invariant_spec).ok:
            raise RuntimeError(f"Invariant-question graph validation failed for {state_name}")
        independent = evaluate_oracle(state_graph, spec.program, spec.arguments)
        if independent.answer != spec.answer:
            raise RuntimeError(f"Oracle mismatch for state {state_name}")
        artifacts = render_graph(
            state_graph,
            svg_width=canvas_width,
            svg_height=canvas_height,
            font_size=font_size,
            png_width=width,
            png_height=height,
            profile="industrial_cad",
        )
        reports = validate_artifacts(
            artifacts,
            spec,
            png_width=width,
            png_height=height,
            font_size=font_size,
            svg_ref=f"{state_name}.svg",
        )
        failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
        state_dir = output / state_name
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "diagram.png").write_bytes(artifacts.png_bytes)
        (state_dir / "diagram.svg").write_text(artifacts.svg_text, encoding="utf-8")
        _write_json(state_dir / "graph.json", state_graph.model_dump(mode="json"))
        _write_json(
            state_dir / "validation.json",
            {
                "reports": {name: report.to_dict() for name, report in reports.items()},
                "crossing_reconciliation": crossing_status,
                "all_passed": not failed,
                "failures": failed,
            },
        )
        public_records.append(
            {
                "state": state_name,
                "question": spec.prompt,
                "answer_type": spec.answer_type.value,
                "invariant_question": invariant_spec.prompt,
                "invariant_answer_type": invariant_spec.answer_type.value,
                "global_route_question": global_spec.prompt,
                "global_route_answer_type": global_spec.answer_type.value,
                "image": f"{state_name}/diagram.png",
                "image_sha256": artifacts.png_hash,
                "svg_sha256": artifacts.svg_hash,
                "graph_sha256": _sha256(
                    json.dumps(state_graph.model_dump(mode="json"), sort_keys=True).encode("utf-8")
                ),
                "validation_passed": not failed,
                "validation_failures": failed,
            }
        )
        private_records.append(
            {
                "state": state_name,
                "answer": spec.answer,
                "accepted_answers": list(spec.accepted_answers),
                "oracle_program": spec.program,
                "oracle_arguments": spec.arguments,
                "changed_edge_ids": [edge_id] if state_name == "edge_removed" else [],
                "invariant_answer": invariant_spec.answer,
                "invariant_oracle_program": invariant_spec.program,
                "invariant_oracle_arguments": invariant_spec.arguments,
                "global_route_answer": global_spec.answer,
                "global_route_oracle_program": global_spec.program,
                "global_route_oracle_arguments": global_spec.arguments,
                "global_route_witness_edge_ids": list(global_spec.edge_ids),
            }
        )

    if (
        public_records[0]["validation_passed"] is not True
        or public_records[1]["validation_passed"] is not True
    ):
        raise RuntimeError("One or more rendered states failed validation; inspect saved reports")
    if private_records[0]["answer"] is not True or private_records[1]["answer"] is not False:
        raise RuntimeError("Expected pivotal true-to-false answer change was not established")

    with Image.open(output / "base" / "diagram.png") as base_image:
        base_pixels = base_image.convert("RGB")
    with Image.open(output / "edge_removed" / "diagram.png") as changed_image:
        changed_pixels = changed_image.convert("RGB")
    if base_pixels.size != changed_pixels.size:
        raise RuntimeError("Pair images have different raster dimensions")
    delta = ImageChops.difference(base_pixels, changed_pixels)
    threshold_channels = [
        Image.eval(channel, lambda value: 255 if value > 50 else 0) for channel in delta.split()
    ]
    changed_mask = ImageChops.lighter(
        ImageChops.lighter(threshold_channels[0], threshold_channels[1]), threshold_channels[2]
    )
    changed_box = changed_mask.getbbox()
    changed_pixel_count = sum(changed_mask.histogram()[1:])
    padded_box: tuple[int, int, int, int] | None = None
    if changed_box is not None:
        left, top, right, bottom = changed_box
        pad = 36
        padded_box = (
            max(0, left - pad),
            max(0, top - pad),
            min(base_pixels.width, right + pad),
            min(base_pixels.height, bottom + pad),
        )
        crop = base_pixels.crop(padded_box)
        target_width = min(1600, crop.width * 2)
        target_height = max(1, round(crop.height * target_width / crop.width))
        crop_size = (target_width, target_height)
        resample = getattr(Image, "Resampling", Image).LANCZOS
        crop.resize(crop_size, resample).save(output / "base" / "changed_region.png")
        changed_pixels.crop(padded_box).resize(crop_size, resample).save(
            output / "edge_removed" / "changed_region.png"
        )

    manifest = {
        "experiment": "industrial_mesh_pivotal_edge_removal_v2",
        "seed": seed,
        "component_count": len(graph.components),
        "junction_count": len(graph.junctions),
        "base_connection_count": len(graph.connections),
        "changed_connection_count": len(changed_graph.connections),
        "changed_edge_count": 1,
        "pixel_comparison": {
            "threshold_per_rgb_channel": 50,
            "substantially_changed_pixels": changed_pixel_count,
            "changed_pixel_fraction": round(
                changed_pixel_count / (base_pixels.width * base_pixels.height), 8
            ),
            "changed_region_bbox_pixels": list(changed_box) if changed_box is not None else None,
            "closeup_crop_bbox_pixels": list(padded_box) if padded_box is not None else None,
        },
        "question": base_spec.prompt,
        "invariant_question": invariant_spec.prompt,
        "invariant_answer_type": invariant_spec.answer_type.value,
        "global_route_question": base_global_spec.prompt,
        "global_route_answer_type": base_global_spec.answer_type.value,
        "states": public_records,
        "model_evaluation": "not_run",
        "human_review": "not_run",
    }
    _write_json(output / "manifest.json", manifest)
    _write_json(output / "private" / "answer_key.json", private_records)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=670)
    parser.add_argument("--width", type=int, default=5000)
    args = parser.parse_args()
    print(json.dumps(build(args.out, seed=args.seed, width=args.width), indent=2))
