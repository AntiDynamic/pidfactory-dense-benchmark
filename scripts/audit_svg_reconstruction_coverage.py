#!/usr/bin/env python3
"""Audit saved SVG reconstruction coverage against saved graphs after parsing.

The visual reconstructor receives only SVG text. The semantic graph is loaded
afterward as an audit reference, never passed into the reconstruction call.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from pidfactory.domain.schema import DiagramGraph
from pidfactory.visual_reconstruction import audit_svg_typed_graph


def _expected_edges(graph: DiagramGraph) -> list[dict[str, str]]:
    labels = {item.id: item.tag for item in graph.components}
    labels.update({item.id: item.tag for item in graph.junctions})
    edges: list[dict[str, str]] = []
    for connection in graph.connections:
        source = labels[graph.endpoint_owner_id(connection.source)]
        target = labels[graph.endpoint_owner_id(connection.target)]
        if connection.kind.value == "measurement_link":
            source, target = sorted((source, target))
        edges.append({"kind": connection.kind.value, "source": source, "target": target})
    return sorted(edges, key=lambda item: (item["kind"], item["source"], item["target"]))


def audit_run(run_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Audit every task's serialized SVG and write machine-readable results."""
    tasks_path = run_dir / "tasks.jsonl"
    if not tasks_path.is_file():
        raise FileNotFoundError(f"missing task manifest: {tasks_path}")

    records: list[dict[str, Any]] = []
    by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for line_number, line in enumerate(tasks_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        task = json.loads(line)
        task_id = str(task["task_id"])
        question_value = task.get("question")
        family_value = task.get("question_family")
        if family_value is None and isinstance(question_value, dict):
            family_value = question_value.get("family")
        family = str(family_value or "unknown")
        diagram_id = str(task["diagram_id"])
        image_ref = Path(str(task["image_ref"]))
        svg_ref = image_ref.with_suffix(".svg")
        graph_path = run_dir / "graphs" / f"{diagram_id}.json"
        svg_path = run_dir / svg_ref
        if not graph_path.is_file() or not svg_path.is_file():
            raise FileNotFoundError(
                f"task line {line_number} lacks saved graph/SVG: {graph_path}, {svg_path}"
            )

        graph = DiagramGraph.model_validate_json(graph_path.read_bytes())
        svg_text = svg_path.read_text(encoding="utf-8")
        recovered, matches = audit_svg_typed_graph(graph, svg_text)
        expected = _expected_edges(graph)
        observed = [
            {"kind": edge.kind, "source": edge.source_label, "target": edge.target_label}
            for edge in recovered.edges
        ]
        expected_counts = Counter(
            (edge["kind"], edge["source"], edge["target"]) for edge in expected
        )
        observed_counts = Counter(
            (edge["kind"], edge["source"], edge["target"]) for edge in observed
        )
        missing = [
            {"kind": kind, "source": source, "target": target}
            for (kind, source, target), count in sorted((expected_counts - observed_counts).items())
            for _ in range(count)
        ]
        extra = [
            {"kind": kind, "source": source, "target": target}
            for (kind, source, target), count in sorted((observed_counts - expected_counts).items())
            for _ in range(count)
        ]
        if recovered.complete and matches:
            status = "fully_reconstructed_exact_match"
        elif recovered.complete:
            status = "reconstruction_disagreement"
        elif recovered.nodes or recovered.edges:
            status = "partially_reconstructed"
        else:
            status = "unsupported"

        record = {
            "task_id": task_id,
            "question_family": family,
            "diagram_id": diagram_id,
            "question": task.get("question"),
            "image": str(image_ref),
            "svg": str(svg_ref),
            "status": status,
            "complete": recovered.complete,
            "exact_graph_match": matches,
            "visible_node_count": len(recovered.nodes),
            "expected_relationships": expected,
            "recovered_relationships": observed,
            "missing_relationships": missing,
            "extra_relationships": extra,
            "parser_issues": list(recovered.issues),
        }
        records.append(record)
        by_family[family][status] += 1

    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "records.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    columns = (
        "task_id",
        "question_family",
        "diagram_id",
        "status",
        "image",
        "missing_relationships",
        "extra_relationships",
        "parser_issues",
    )
    with (output_dir / "failure_table.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in records:
            writer.writerow(
                {
                    "task_id": row["task_id"],
                    "question_family": row["question_family"],
                    "diagram_id": row["diagram_id"],
                    "status": row["status"],
                    "image": row["image"],
                    "missing_relationships": json.dumps(row["missing_relationships"]),
                    "extra_relationships": json.dumps(row["extra_relationships"]),
                    "parser_issues": json.dumps(row["parser_issues"]),
                }
            )

    statuses = Counter(row["status"] for row in records)
    summary = {
        "schema_version": "svg-reconstruction-coverage-v1",
        "input_run": str(run_dir),
        "tasks_audited": len(records),
        "statuses": dict(sorted(statuses.items())),
        "exact_reconstruction_count": statuses["fully_reconstructed_exact_match"],
        "exact_reconstruction_fraction": (
            statuses["fully_reconstructed_exact_match"] / len(records) if records else None
        ),
        "by_question_family": {
            family: dict(sorted(counts.items())) for family, counts in sorted(by_family.items())
        },
        "limitations": [
            "The saved graph is used only after SVG reconstruction as an audit comparator.",
            "This checks exact typed relationship recovery, not question-answer recomputation.",
            "It reads saved SVG, not PNG pixels; raster reconstruction is a separate capability.",
            "Task and topology variants may be related; counts are coverage records, not independent samples.",
        ],
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", type=Path, required=True, help="saved run with tasks, graphs and SVGs"
    )
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    summary = audit_run(args.run, args.out)
    print(
        f"Audited {summary['tasks_audited']} tasks; exact SVG reconstruction: "
        f"{summary['exact_reconstruction_count']}/{summary['tasks_audited']}"
    )


if __name__ == "__main__":
    main()
