"""Build one fully validated, reproducible CAD-style industrial example."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.schema import PatternId, QuestionFamily
from pidfactory.oracle import generate_question
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=620)
    parser.add_argument("--attempt", type=int, default=0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    graph = compose_graph_detailed(
        PatternId.INDUSTRIAL_DENSE_V3,
        seed=args.seed,
        attempt_index=args.attempt,
        rewrite_steps=0,
        grammar_profile="industrial_dense_v3",
    ).graph
    question = generate_question(
        graph,
        (QuestionFamily.INSTRUMENT,),
        seed=args.seed,
        sample_index=args.attempt,
        grammar_profile="industrial_dense_v3",
    )
    if question is None:
        raise RuntimeError("seed did not produce a supported instrumentation question")
    recomputed = evaluate_oracle(graph, question.program, question.arguments)
    if recomputed.answer != question.answer:
        raise RuntimeError("independent oracle result differs from constructed question")
    artifacts = render_graph(
        graph,
        svg_width=2600,
        svg_height=1400,
        font_size=14,
        png_width=2600,
        png_height=1400,
        profile="industrial_cad",
    )
    reports = validate_artifacts(
        artifacts,
        question,
        png_width=2600,
        png_height=1400,
        font_size=14,
        svg_ref=f"{graph.id}.svg",
    )
    failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
    if failed:
        raise RuntimeError(f"candidate did not pass artifact gates: {failed}")

    diagrams = args.out / "diagrams"
    graphs = args.out / "graphs"
    diagrams.mkdir(parents=True, exist_ok=True)
    graphs.mkdir(parents=True, exist_ok=True)
    svg_path = diagrams / f"{graph.id}.svg"
    png_path = diagrams / f"{graph.id}.png"
    graph_path = graphs / f"{graph.id}.json"
    svg_path.write_text(artifacts.svg_text)
    png_path.write_bytes(artifacts.png_bytes)
    graph_path.write_text(graph.model_dump_json(indent=2) + "\n")
    (args.out / "question_with_reference_answer.json").write_text(
        json.dumps(
            {
                "diagram_id": graph.id,
                "question": question.prompt,
                "reference_answer": question.answer,
                "answer_type": question.answer_type.value,
                "oracle_program": question.program,
                "oracle_arguments": question.arguments,
                "evidence_components": question.component_ids,
                "evidence_connections": question.edge_ids,
                "warning": "Reference answer is generated and independently recomputed; no model response was run.",
            },
            indent=2,
        )
        + "\n"
    )
    (args.out / "validation.json").write_text(
        json.dumps({name: report.to_dict() for name, report in reports.items()}, indent=2) + "\n"
    )
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unknown"
    manifest = {
        "source_commit": commit,
        "seed": args.seed,
        "attempt": args.attempt,
        "grammar_profile": "industrial_dense_v3",
        "render_profile": "industrial_cad",
        "topology_variation": graph.metadata["topology_variation"],
        "component_count": len(graph.components),
        "connection_count": len(graph.connections),
        "svg_sha256": artifacts.svg_hash,
        "png_sha256": artifacts.png_hash,
        "semantic_oracle_recomputed": True,
        "all_validation_layers_passed": True,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
