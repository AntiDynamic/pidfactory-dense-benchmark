"""Re-audit saved SVG bytes with the current visual-quality classifier.

Usage::

    uv run python scripts/audit_saved_quality.py runs/m3_42 docs/evidence/m3_42_quality.json

The run directory is read-only. The output records raw contacts, classified
fatal codes and per-image details for reproducible post-hoc comparison.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from pidfactory.config import GeneratorConfig
from pidfactory.domain.schema import DiagramGraph
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.layout.routing import build_geometry
from pidfactory.pipeline import prepare_graph_geometry, render_graph
from pidfactory.tasks import load_tasks


def audit_run(run: Path, *, mode: str = "saved") -> dict[str, Any]:
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    config = GeneratorConfig.model_validate(manifest["config"])
    images: list[dict[str, Any]] = []
    fatal_by_code: Counter[str] = Counter()
    warning_by_code: Counter[str] = Counter()
    for task in load_tasks(run):
        graph_path = run / "graphs" / f"{task.diagram_id}.json"
        svg_path = run / task.image_ref.replace(".png", ".svg")
        graph = DiagramGraph.model_validate(json.loads(graph_path.read_text(encoding="utf-8")))
        if mode == "saved":
            geometry = build_geometry(
                graph,
                svg_width=config.svg_width,
                svg_height=config.svg_height,
                font_size=config.font_size,
                layout_key=graph.layout_key,
            )
            svg_text = svg_path.read_text(encoding="utf-8")
        else:
            graph, _ = prepare_graph_geometry(
                graph,
                svg_width=config.svg_width,
                svg_height=config.svg_height,
                font_size=config.font_size,
                layout_key=graph.layout_key,
            )
            artifacts = render_graph(
                graph,
                svg_width=config.svg_width,
                svg_height=config.svg_height,
                font_size=config.font_size,
                png_width=config.image_width,
                png_height=config.image_height,
                profile=config.image_profile,
                debug_overlays=config.debug_overlays,
            )
            svg_text, geometry = artifacts.svg_text, artifacts.geometry
        report = audit_svg_geometry(
            svg_text,
            graph,
            geometry,
            diagram_id=graph.id,
            svg_ref=svg_path.relative_to(run).as_posix(),
            png_width=config.image_width,
            png_height=config.image_height,
            font_size=config.font_size,
            render_profile=config.image_profile,
        )
        fatal_by_code.update(
            item.code for item in report.violations if item.severity.value == "fatal"
        )
        warning_by_code.update(
            item.code for item in report.violations if item.severity.value == "warning"
        )
        images.append(
            {
                "task_id": task.task_id,
                "diagram_id": graph.id,
                "classified_fatal_count": report.classified_fatal_count,
                "raw_segment_pair_intersections": report.raw_segment_pair_intersections,
                "raw_box_segment_contacts": report.raw_box_segment_contacts,
                "authorized_port_contacts": report.authorized_port_contacts,
                "declared_crossings": report.declared_crossings,
                "codes": sorted({item.code for item in report.violations}),
            }
        )
    return {
        "schema_version": "1.0",
        "claim": "structural classification; not human visual sign-off",
        "mode": mode,
        "run": run.name,
        "images_audited": len(images),
        "classified_fatal_violations": sum(fatal_by_code.values()),
        "fatal_counts_by_code": dict(sorted(fatal_by_code.items())),
        "warning_counts_by_code": dict(sorted(warning_by_code.items())),
        "images": images,
    }


def main() -> None:
    if len(sys.argv) not in (3, 4):
        raise SystemExit("usage: audit_saved_quality.py RUN_DIR OUTPUT_JSON [saved|regenerate]")
    run = Path(sys.argv[1])
    output = Path(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) == 4 else "saved"
    if mode not in {"saved", "regenerate"}:
        raise SystemExit("mode must be 'saved' or 'regenerate'")
    payload = audit_run(run, mode=mode)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    )
    print(
        f"audited {payload['images_audited']} images from {run}: "
        f"{payload['classified_fatal_violations']} classified fatal violations "
        f"-> {output}"
    )


if __name__ == "__main__":
    main()
