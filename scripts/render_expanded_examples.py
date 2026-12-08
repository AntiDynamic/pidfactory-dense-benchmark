"""Render a few expanded semantic graphs and persist per-layer validation."""

from __future__ import annotations

import json
import random
from pathlib import Path

from pidfactory.config import GeneratorConfig
from pidfactory.domain.patterns import build_multi_stage, build_parallel_equipment
from pidfactory.domain.rewrites import insert_equipment_stage
from pidfactory.domain.schema import QuestionFamily
from pidfactory.oracle import (
    generate_question,
    make_branch_route_comparison,
    make_shortest_route_length,
)
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph


def main() -> int:
    out = Path("docs/evidence/m18_rendered_examples")
    out.mkdir(parents=True, exist_ok=True)
    config = GeneratorConfig(count=1, output_dir="")
    examples = [
        ("multi_stage", build_multi_stage(880, random.Random(1))),
        ("parallel_equipment", build_parallel_equipment(890, random.Random(2))),
    ]
    rewrite = insert_equipment_stage(
        build_multi_stage(900, random.Random(3)),
        rng=random.Random(11),
        seed=42,
        attempt_index=0,
        rewrite_index=1,
    )
    if rewrite.graph is None:
        raise RuntimeError(f"stage rewrite rejected: {rewrite.rejection_reason}")
    examples.append(("multi_stage_with_inserted_stage", rewrite.graph))
    reports: list[dict[str, object]] = []
    for name, graph in examples:
        graph_report = validate_graph(graph)
        if not graph_report.ok:
            raise RuntimeError(f"{name} semantic validation failed: {graph_report.failed_codes()}")
        if name in {"multi_stage", "multi_stage_with_inserted_stage"}:
            spec = make_shortest_route_length(graph, random.Random(5))
        elif name == "parallel_equipment":
            spec = make_branch_route_comparison(graph, random.Random(5))
        else:
            spec = generate_question(
                graph,
                (QuestionFamily.BYPASS,),
                seed=42,
                sample_index=len(reports),
                grammar_profile="expanded_v2",
            )
        if spec is None:
            raise RuntimeError(f"no question for {name}")
        artifacts = render_graph(
            graph,
            svg_width=config.svg_width,
            svg_height=config.svg_height,
            font_size=config.font_size,
            png_width=config.image_width,
            png_height=config.image_height,
        )
        layers = validate_artifacts(
            artifacts,
            spec,
            png_width=config.image_width,
            png_height=config.image_height,
            font_size=config.font_size,
        )
        failed = {layer: report.failed_codes() for layer, report in layers.items() if not report.ok}
        (out / f"{name}.svg").write_text(artifacts.svg_text, encoding="utf-8")
        (out / f"{name}.png").write_bytes(artifacts.png_bytes)
        reports.append(
            {
                "name": name,
                "graph_id": graph.id,
                "graph_valid": graph_report.ok,
                "question": spec.prompt,
                "answer": spec.answer,
                "oracle_program": spec.program,
                "oracle_arguments": spec.arguments,
                "layer_results": {layer: report.ok for layer, report in layers.items()},
                "failed_codes": failed,
                "svg_sha256": artifacts.svg_hash,
                "png_sha256": artifacts.png_hash,
                "svg_path": f"{name}.svg",
                "png_path": f"{name}.png",
            }
        )
        if failed:
            raise RuntimeError(f"{name} rendered validation failed: {failed}")
    (out / "validation.json").write_text(
        json.dumps(reports, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            [{"name": item["name"], "passed_layers": item["layer_results"]} for item in reports]
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
