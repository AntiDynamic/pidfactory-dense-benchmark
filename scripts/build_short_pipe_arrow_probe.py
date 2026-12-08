#!/usr/bin/env python3
"""Rerender the incomplete instrument/control SVG cases after compact-arrow repair."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image

from pidfactory.domain.schema import DiagramGraph
from pidfactory.pipeline import render_graph
from pidfactory.visual_reconstruction import reconstruct_svg_typed_graph

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "docs/evidence/research_v4_common_development_20261203"
AUDIT = ROOT / "docs/evidence/research_v4_svg_reconstruction_audit_v1"
DEFAULT_OUT = ROOT / "docs/evidence/svg_compact_arrow_repair_probe_v1"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_probe(output: Path) -> dict[str, Any]:
    """Rerender audited incomplete cases and reconstruct from the new SVG bytes."""
    if output.exists():
        raise FileExistsError(f"refusing to overwrite evidence directory: {output}")
    tasks = {
        row["task_id"]: row
        for row in (
            json.loads(line)
            for line in (RUN / "tasks.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    with (AUDIT / "failure_table.csv").open(encoding="utf-8", newline="") as stream:
        failures = list(csv.DictReader(stream))
    selected = [
        row
        for row in failures
        if row["question_family"] in {"instrument", "control"}
        and row["status"] != "fully_reconstructed_exact_match"
    ]
    if len(selected) != 11:
        raise ValueError(f"expected 11 incomplete instrument/control records; got {len(selected)}")

    image_dir = output / "images"
    image_dir.mkdir(parents=True)
    records: list[dict[str, Any]] = []
    for failure in selected:
        task_id = failure["task_id"]
        task = tasks[task_id]
        graph_path = RUN / "graphs" / f"{task['diagram_id']}.json"
        graph = DiagramGraph.model_validate_json(graph_path.read_bytes())
        rendered = render_graph(
            graph,
            svg_width=1200,
            svg_height=900,
            font_size=14,
            png_width=1200,
            png_height=900,
        )
        recovered = reconstruct_svg_typed_graph(rendered.svg_text)
        labels = {item.id: item.tag for item in graph.components}
        labels.update({item.id: item.tag for item in graph.junctions})
        expected = []
        for connection in graph.connections:
            source = labels[graph.endpoint_owner_id(connection.source)]
            target = labels[graph.endpoint_owner_id(connection.target)]
            if connection.kind.value == "measurement_link":
                source, target = sorted((source, target))
            expected.append({"kind": connection.kind.value, "source": source, "target": target})
        observed = [
            {"kind": edge.kind, "source": edge.source_label, "target": edge.target_label}
            for edge in recovered.edges
        ]
        expected.sort(key=lambda edge: (edge["kind"], edge["source"], edge["target"]))
        observed.sort(key=lambda edge: (edge["kind"], edge["source"], edge["target"]))
        stem = task_id
        svg_path = image_dir / f"{stem}.svg"
        png_path = image_dir / f"{stem}.png"
        svg_bytes = rendered.svg_text.encode("utf-8")
        svg_path.write_bytes(svg_bytes)
        png_path.write_bytes(rendered.png_bytes)
        with Image.open(png_path) as image:
            image.verify()
            dimensions = list(image.size)
        records.append(
            {
                "task_id": task_id,
                "question_family": failure["question_family"],
                "source_task_png_sha256": task["provenance"]["png_hash"],
                "rerendered_png_sha256": _sha(rendered.png_bytes),
                "rerendered_svg_sha256": _sha(svg_bytes),
                "png_dimensions": dimensions,
                "expected_relationships": expected,
                "reconstructed_relationships": observed,
                "exact_relationship_match": not recovered.issues and expected == observed,
                "parser_issues": list(recovered.issues),
            }
        )

    exact = sum(bool(item["exact_relationship_match"]) for item in records)
    manifest = {
        "schema_version": "svg-compact-arrow-repair-probe-v1",
        "status": "renderer regression probe; not an updated benchmark archive",
        "source_run": str(RUN.relative_to(ROOT)),
        "source_audit": str(AUDIT.relative_to(ROOT)),
        "tasks": len(records),
        "exact_reconstructions": exact,
        "limitations": [
            "Graphs are used to rerender each source case and compare results only after SVG-only reconstruction.",
            "The reconstruction call receives serialized SVG text only.",
            "One source case has ambiguous visible label-to-symbol associations and remains incomplete.",
            "This probe does not modify or replace the immutable source PNGs or the foundational benchmark.",
            "The result is SVG reconstruction coverage, not independent PNG-to-graph reconstruction.",
        ],
    }
    (output / "records.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        "# Compact process-arrow rerender probe\n\n"
        f"The renderer change was applied to the 11 incomplete instrument/control records from the SVG audit. "
        f"Fresh saved SVG and PNG artifacts independently reconstructed exactly on {exact}/{len(records)} records. "
        "The parser received only each serialized SVG; the source graph was used to construct a fresh render and "
        "to compare relationships after reconstruction. The remaining incomplete case has ambiguous visible "
        "label-to-symbol association. This does not revise the immutable source dataset or the earlier 61/96 "
        "saved-SVG audit. It is not a PNG parser result.\n\n"
        "Reproduce with `uv run python scripts/build_short_pipe_arrow_probe.py`.\n",
        encoding="utf-8",
    )
    checksum_paths = sorted(
        path for path in output.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
    )
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{_sha(path.read_bytes())}  {path.relative_to(output).as_posix()}\n"
            for path in checksum_paths
        ),
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    result = build_probe(args.out)
    print(
        f"Rerendered {result['tasks']} cases; exact SVG reconstruction "
        f"{result['exact_reconstructions']}/{result['tasks']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
