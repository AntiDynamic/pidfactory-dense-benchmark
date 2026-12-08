"""Generate a reproducible, code-authored dense P&ID-style research example."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from pidfactory.canonical import sha256_hex
from pidfactory.domain.patterns import build_dense_process_sheet
from pidfactory.oracle import make_route_instrument_control_valve
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("docs/evidence/dense_process_sheet_v1"),
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    output_dir: Path = args.output_dir
    diagrams = output_dir / "diagrams"
    diagrams.mkdir(parents=True, exist_ok=True)
    graph = build_dense_process_sheet(4000, random.Random(args.seed))
    question = make_route_instrument_control_valve(graph, random.Random(args.seed ^ 0x51A7))
    if question is None:
        raise RuntimeError("dense process sheet did not support its combined reasoning question")
    graph_report = validate_graph(graph)
    if not graph_report.ok:
        raise RuntimeError(f"semantic graph validation failed: {graph_report.failed_codes()}")

    artifacts = render_graph(
        graph,
        svg_width=3000,
        svg_height=2200,
        font_size=16,
        png_width=2400,
        png_height=1800,
    )
    reports = validate_artifacts(
        artifacts,
        question,
        png_width=2400,
        png_height=1800,
        font_size=16,
        svg_ref="diagrams/dense-process-sheet.svg",
    )
    failed = {name: report.failed_codes() for name, report in reports.items() if not report.ok}
    if failed:
        raise RuntimeError(f"saved artifact validation failed: {failed}")

    png_path = diagrams / "dense-process-sheet.png"
    svg_path = diagrams / "dense-process-sheet.svg"
    graph_path = diagrams / "dense-process-sheet.graph.json"
    question_path = output_dir / "question.json"
    png_path.write_bytes(artifacts.png_bytes)
    svg_path.write_text(artifacts.svg_text, encoding="utf-8")
    graph_path.write_text(
        json.dumps(graph.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    question_path.write_text(
        json.dumps(question.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    manifest = {
        "schema_version": "1.0",
        "generator": "pidfactory.domain.patterns.build_dense_process_sheet",
        "seed": args.seed,
        "graph_id": graph.id,
        "pattern_id": graph.pattern_id.value,
        "question_program": question.program,
        "question": question.prompt,
        "reference_answer": question.answer,
        "counts": {
            "components": len(graph.components),
            "connections": len(graph.connections),
            "process_routes": 6,
            "junctions": len(graph.junctions),
            "process_trains": 3,
        },
        "validation": {name: report.ok for name, report in reports.items()},
        "artifacts": {
            "png": {
                "path": "diagrams/dense-process-sheet.png",
                "sha256": sha256_hex(artifacts.png_bytes),
            },
            "svg": {
                "path": "diagrams/dense-process-sheet.svg",
                "sha256": sha256_hex(artifacts.svg_text.encode("utf-8")),
            },
            "graph": {
                "path": "diagrams/dense-process-sheet.graph.json",
                "sha256": sha256_hex(graph_path.read_bytes()),
            },
            "question": {"path": "question.json", "sha256": sha256_hex(question_path.read_bytes())},
        },
        "scope": (
            "Synthetic educational schematic. Its graph and question are generated and validated "
            "by PIDFactory; symbols are project-owned simplified glyphs, not an industrial standard."
        ),
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
