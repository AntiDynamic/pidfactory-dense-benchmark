#!/usr/bin/env python3
"""Generate instrumentation tasks whose answers require visible signal tracing."""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.domain.instrumentation_contract import instrumentation_evidence_contract
from pidfactory.domain.patterns import build_competing_instrumentation
from pidfactory.domain.schema import ComponentType, QuestionFamily
from pidfactory.oracle import generate_question
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph, validate_oracle
from pidfactory.visual_reconstruction import (
    audit_svg_typed_graph,
    verify_png_raster_support,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/competing_instrumentation_v2"
SEEDS = (0, 1, 5, 8)


def build(output: Path = OUTPUT) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {output}")
    output.mkdir(parents=True)
    rows: list[dict[str, object]] = []
    topology_classes: set[str] = set()

    for index, seed in enumerate(SEEDS, start=1):
        graph = build_competing_instrumentation(5000 + index * 100, random.Random(seed))
        question = generate_question(
            graph,
            (QuestionFamily.INSTRUMENT,),
            seed=seed + 700,
            sample_index=index,
            grammar_profile="diagnostic_v3",
            allowed_programs=("route_instrument_control_valve_v2",),
        )
        if question is None:
            raise RuntimeError(f"no evidence-contract-satisfying question for seed {seed}")
        contract = instrumentation_evidence_contract(graph, question.arguments)
        if not contract["accepted"]:
            raise RuntimeError(f"heterogeneous evidence contract failed at seed {seed}: {contract}")

        source = next(item for item in graph.components if item.type is ComponentType.INLET)
        target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
        route_count = len(enumerate_process_paths(graph, source.id, target.id))
        branch_count = sum(item.type is ComponentType.VESSEL for item in graph.components)
        if route_count != branch_count or branch_count not in {2, 3}:
            raise RuntimeError(f"unexpected route/branch count at seed {seed}")

        artifacts = render_graph(
            graph,
            svg_width=2700,
            svg_height=2100,
            font_size=18,
            png_width=1800,
            png_height=1575,
        )
        reports = validate_artifacts(
            artifacts,
            question,
            png_width=1800,
            png_height=1575,
            font_size=18,
            svg_ref=f"diagrams/network-{index:02d}.svg",
        )
        failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
        if (
            failed
            or not validate_graph(graph, spec=question).ok
            or not validate_oracle(graph, question).ok
        ):
            raise RuntimeError(f"seed {seed} failed graph or artifact gates: {failed}")

        typed, typed_match = audit_svg_typed_graph(graph, artifacts.svg_text)
        raster = verify_png_raster_support(artifacts.svg_text, artifacts.png_bytes)
        if not typed.complete or not typed_match:
            raise RuntimeError(f"seed {seed} typed SVG reconstruction failed: {typed.issues}")
        if not raster.supported:
            raise RuntimeError(f"seed {seed} raster corroboration failed: {raster.issues}")

        valves = [item for item in graph.components if item.type is ComponentType.CONTROL_VALVE]
        same_route = contract["predictions"]["same_route_valve_set"]
        valves_per_branch = len(valves) // branch_count
        topology_key = f"parallel_routes_{branch_count}_valves_{valves_per_branch}_each"
        topology_classes.add(topology_key)
        stem = f"network-{index:02d}"
        (output / f"{stem}.png").write_bytes(artifacts.png_bytes)
        (output / f"{stem}.svg").write_text(artifacts.svg_text, encoding="utf-8")
        (output / f"{stem}.graph.json").write_text(
            json.dumps(graph.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        (output / f"{stem}.question.json").write_text(
            json.dumps(question.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        (output / f"{stem}.contract.json").write_text(
            json.dumps(contract, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        rows.append(
            {
                "seed": seed,
                "diagram": f"{stem}.png",
                "svg": f"{stem}.svg",
                "graph": f"{stem}.graph.json",
                "question": f"{stem}.question.json",
                "contract": f"{stem}.contract.json",
                "component_count": len(graph.components),
                "control_valve_count": len(valves),
                "connection_count": len(graph.connections),
                "process_route_count": route_count,
                "distinct_process_only_valve_candidates": len(same_route),
                "correct_answer": question.answer,
                "predictions": contract["predictions"],
                "validation_gates": {name: report.ok for name, report in reports.items()},
                "typed_svg_reconstruction_complete": typed.complete,
                "typed_svg_relationships_match": typed_match,
                "png_raster_corroboration_supported": raster.supported,
                "independent_png_typed_reconstruction": "not_implemented",
            }
        )

    manifest = {
        "schema_version": "competing-instrumentation-v2",
        "generator_source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "status": "validated development examples; human and model review pending",
        "example_count": len(rows),
        "topology_classes": sorted(topology_classes),
        "topology_class_count": len(topology_classes),
        "construction_contract": (
            "Each selected process route contains two control valves. The typed controller chain "
            "selects the downstream valve; a process-only solver returns multiple candidates, "
            "and the nearest-valve baseline selects the upstream decoy."
        ),
        "examples": rows,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (output / "README.md").write_text(
        "# Instrumentation evidence v2\n\n"
        "This version uses two or three parallel process branches. Each branch has a vessel, two control valves, a transmitter, and a controller. The downstream valve is selected by the typed signal chain; process-only reasoning leaves both valves on the route as candidates. A geometry-based nearest-valve baseline selects the upstream decoy. Tags use random unique suffixes.\n\n"
        "Graph, question, SVG, PNG, typed SVG reconstruction, and raster corroboration checks are recorded per example. The SVG parser reconstructs process and colored/dashed typed links from visible geometry and symbol roles, without graph IDs or edge metadata. PNG raster checks still corroborate the serialized SVG; independent PNG typed-edge recovery is not implemented. Examples are two/three branch-count topology families, not a broad topology benchmark. Model and independent human evaluation remain pending.\n\n"
        "Rebuild with `uv run python scripts/build_instrumentation_evidence_v2.py`. The script refuses to overwrite existing evidence.\n"
    )
    return manifest


if __name__ == "__main__":
    result = build()
    print(
        json.dumps(
            {
                key: result[key]
                for key in ("example_count", "topology_classes", "topology_class_count")
            },
            indent=2,
        )
    )
