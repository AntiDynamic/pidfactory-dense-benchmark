#!/usr/bin/env python3
"""Generate and validate a small heterogeneous process/instrument showcase."""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.domain.patterns import build_competing_instrumentation
from pidfactory.domain.schema import ComponentType, QuestionFamily
from pidfactory.oracle import generate_question
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph, validate_oracle
from pidfactory.visual_reconstruction import verify_png_raster_support, verify_svg_process_graph

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/competing_instrumentation_v1"


def build(output: Path = OUTPUT) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {output}")
    output.mkdir(parents=True)
    rows: list[dict[str, object]] = []

    for index, seed in enumerate((23, 41, 88), start=1):
        graph = build_competing_instrumentation(900 + index * 100, random.Random(seed))
        question = generate_question(
            graph,
            (QuestionFamily.INSTRUMENT,),
            seed=seed,
            sample_index=index,
            grammar_profile="diagnostic_v3",
            allowed_programs=("route_instrument_control_valve_v2",),
        )
        if question is None:
            raise RuntimeError(f"instrument route question unavailable for seed {seed}")

        source = next(item for item in graph.components if item.type is ComponentType.INLET)
        target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
        route_count = len(enumerate_process_paths(graph, source.id, target.id))
        if route_count != 2:
            raise RuntimeError(f"seed {seed} expected two process routes, got {route_count}")

        artifacts = render_graph(
            graph,
            svg_width=1700,
            svg_height=1100,
            font_size=18,
            png_width=1700,
            png_height=1100,
        )
        reports = validate_artifacts(
            artifacts,
            question,
            png_width=1700,
            png_height=1100,
            font_size=18,
            svg_ref=f"diagrams/network-{index:02d}.svg",
        )
        failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
        if (
            failed
            or not validate_graph(graph, spec=question).ok
            or not validate_oracle(graph, question).ok
        ):
            raise RuntimeError(f"seed {seed} failed validation: {failed}")

        # The SVG verifier independently reconstructs the depicted process
        # graph. It does not independently parse the instrument signal network;
        # those typed links currently receive geometry, line-style and raster
        # corroboration only.
        svg_audit = verify_svg_process_graph(graph, artifacts.svg_text)
        png_audit = verify_png_raster_support(artifacts.svg_text, artifacts.png_bytes)
        if not svg_audit.reconstruction.complete or not svg_audit.graph_relationships_match:
            raise RuntimeError(f"seed {seed} process SVG reconstruction failed: {svg_audit.issues}")
        if not png_audit.supported:
            raise RuntimeError(f"seed {seed} PNG corroboration failed: {png_audit.issues}")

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
        rows.append(
            {
                "seed": seed,
                "diagram": f"{stem}.png",
                "svg": f"{stem}.svg",
                "graph": f"{stem}.graph.json",
                "question": f"{stem}.question.json",
                "component_count": len(graph.components),
                "connection_count": len(graph.connections),
                "process_route_count": route_count,
                "instrument_chain_count": 2,
                "reference_program": question.program,
                "reference_answer": question.answer,
                "all_artifact_layers_passed": True,
                "process_svg_reconstruction_complete": svg_audit.reconstruction.complete,
                "process_svg_relationships_match": svg_audit.graph_relationships_match,
                "png_raster_corroboration_supported": png_audit.supported,
                "instrument_svg_reconstruction": "not_supported_by_current_independent_parser",
                "instrument_links_checked_by": [
                    "typed graph validation",
                    "SVG geometry",
                    "line style and PNG corroboration",
                ],
            }
        )

    manifest = {
        "schema_version": "competing-instrumentation-v1",
        "generator_source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "status": "generated and validation-gated showcase; human review pending",
        "seed_count": len(rows),
        "independent_seeded_instances": len(rows),
        "topology_classes": 1,
        "component_count_per_instance": 11,
        "process_route_count_per_instance": 2,
        "instrument_chains_per_instance": 2,
        "instances": rows,
        "verification_limit": "The independent SVG reconstruction covers process piping only. Instrument edges are checked against the typed graph, rendered geometry and raster visibility, not independently reconstructed from pixels.",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        "# Competing instrumentation generation v1\n\n"
        "Three independently seeded instances contain two directed process alternatives, two measured vessels, two transmitters, two controllers and two control valves. Each generated question first selects a process route by requiring one vessel and excluding the other, then traces its measurement link and typed controller signal chain to the associated control valve. The answer is computed by the executable `route_instrument_control_valve_v2` oracle, which derives the unique vessel from the route constraints.\n\n"
        "Each PNG/SVG passed graph, oracle, geometry, image, visual-quality and raster validation. Serialized SVG process relationships were independently reconstructed and matched. The current independent parser does not reconstruct measurement/control edges, so this showcase does not claim independent pixel-to-instrument-graph verification; those edges receive typed graph validation plus visual geometry and raster corroboration. The three samples are seeded instances of one topology class, not three independent topology classes. Human review is pending.\n\n"
        "Rebuild with `uv run python scripts/build_competing_instrumentation_evidence.py`. The script refuses to overwrite an existing evidence directory.\n",
        encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, sort_keys=True))
