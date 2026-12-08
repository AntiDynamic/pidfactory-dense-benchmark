"""Score frozen family-evaluation outputs without changing raw model records.

The strict score follows the declared JSON response schema. A second, explicitly
supplementary score accepts only exact quoted Boolean strings ("true"/"false")
from parsed JSON, while retaining the protocol violation count. Raw JSONL is never
rewritten.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from pidfactory.fingerprint_eval import score_exported_family_predictions

MODELS = ("2b", "4b")
CONDITIONS = ("image_question", "question_only", "graph_question")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def semantic_boolean_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Return scoring-only records, recovering exact quoted booleans from raw parsed JSON."""
    normalized: list[dict[str, Any]] = []
    recovered = 0
    for original in records:
        row = dict(original)
        if row.get("status") == "invalid_response":
            parsed = row.get("parsed_json")
            value = parsed.get("answer") if isinstance(parsed, dict) else None
            if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
                row["status"] = "ok"
                row["answer"] = value.strip().lower() == "true"
                recovered += 1
        normalized.append(row)
    return normalized, recovered


def summarize_score(report: dict[str, Any]) -> dict[str, Any]:
    families = report["family_reports"]
    answered = sum(item["answered_items"] for item in families.values())
    correct = sum(item["correct_items"] for item in families.values())
    return {
        "assigned_items": report["assigned_items"],
        "correct_items": correct,
        "assigned_item_accuracy": report["assigned_item_accuracy"],
        "answered_items": answered,
        "coverage": answered / report["assigned_items"] if report["assigned_items"] else None,
        "answered_accuracy": correct / answered if answered else None,
        "complete_families_correct": sum(
            item["complete_family_correct"] for item in families.values()
        ),
        "family_count": report["family_count"],
        "dependency_pattern_exact_families": sum(
            item["dependency_pattern_exact"] for item in families.values()
        ),
        "mean_closest_heuristic_hamming": _mean(
            min(
                (candidate["hamming_distance"] for candidate in item["closest_heuristics"]),
                default=None,
            )
            for item in families.values()
        ),
        "status_counts": {
            key: sum(item["status_counts"].get(key, 0) for item in families.values())
            for key in ("ok", "abstain", "invalid_response", "request_error", "not_run")
        },
        "families": families,
    }


def _mean(values: Any) -> float | None:
    concrete = [value for value in values if value is not None]
    return sum(concrete) / len(concrete) if concrete else None


def _svg_chart(summary: dict[str, Any]) -> str:
    width, height = 900, 430
    left, top, chart_w, chart_h = 90, 55, 770, 290
    colors = {"strict": "#3567a8", "semantic": "#d48b27"}
    entries = [(model, condition) for model in MODELS for condition in CONDITIONS]
    group_w = chart_w / len(entries)
    bars = []
    labels = []
    for index, (model, condition) in enumerate(entries):
        metrics = summary["results"][model][condition]
        x0 = left + index * group_w
        for offset, kind in ((0, "strict"), (group_w * 0.38, "semantic")):
            accuracy = metrics[kind]["assigned_item_accuracy"]
            if accuracy is not None:
                bar_h = chart_h * accuracy
                bars.append(
                    f'<rect x="{x0 + offset:.1f}" y="{top + chart_h - bar_h:.1f}" width="{group_w * 0.28:.1f}" height="{bar_h:.1f}" fill="{colors[kind]}"/>'
                )
                bars.append(
                    f'<text x="{x0 + offset + group_w * 0.14:.1f}" y="{top + chart_h - bar_h - 7:.1f}" text-anchor="middle" font-size="12">{accuracy:.0%}</text>'
                )
        labels.append(
            f'<text x="{x0 + group_w * 0.31:.1f}" y="{top + chart_h + 24}" text-anchor="middle" font-size="11">{model.upper()} {condition.replace("_question", "")}</text>'
        )
    grid = []
    for pct in (0, 25, 50, 75, 100):
        y = top + chart_h * (1 - pct / 100)
        grid.append(
            f'<line x1="{left}" x2="{left + chart_w}" y1="{y:.1f}" y2="{y:.1f}" stroke="#d8dee8"/>'
        )
        grid.append(
            f'<text x="{left - 12}" y="{y + 4:.1f}" text-anchor="end" font-size="11">{pct}%</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        '<rect width="100%" height="100%" fill="white"/>'
        '<text x="450" y="27" text-anchor="middle" font-family="sans-serif" font-size="17">Qwen3-VL development family accuracy (n=24 per condition)</text>'
        + "".join(grid)
        + f'<line x1="{left}" x2="{left}" y1="{top}" y2="{top + chart_h}" stroke="#344054"/>'
        + f'<line x1="{left}" x2="{left + chart_w}" y1="{top + chart_h}" y2="{top + chart_h}" stroke="#344054"/>'
        + "".join(bars)
        + "".join(labels)
        + '<rect x="270" y="390" width="14" height="14" fill="#3567a8"/><text x="290" y="402" font-size="12">Strict schema score</text>'
        + '<rect x="445" y="390" width="14" height="14" fill="#d48b27"/><text x="465" y="402" font-size="12">Supplementary quoted-Boolean recovery</text>'
        + "</svg>"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument(
        "--package-root", type=Path, required=True, help="Frozen input-package root"
    )
    parser.add_argument(
        "--result-root",
        type=Path,
        required=True,
        help="Directory containing MODEL/development_v2/*.jsonl",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    owner = json.loads(args.owner_key.read_text(encoding="utf-8"))
    owner_rows = {
        (str(row["input_condition"]), str(row["request_id"])): row for row in owner["packages"]
    }
    question_rows = read_jsonl(args.package_root / "question_only" / "requests.jsonl")
    answer_sets: dict[str, set[bool]] = {}
    for row in question_rows:
        answer_sets.setdefault(str(row["question"]), set()).add(
            bool(owner_rows[("question_only", str(row["request_id"]))]["answer"])
        )
    ambiguous_question_ids = {
        str(row["request_id"])
        for row in question_rows
        if len(answer_sets[str(row["question"])]) > 1
    }
    summary: dict[str, Any] = {
        "label": "exploratory development; blind review pending",
        "results": {},
    }
    for model in MODELS:
        summary["results"][model] = {}
        for condition in CONDITIONS:
            path = args.result_root / model / "development_v2" / f"{condition}.jsonl"
            rows = read_jsonl(path)
            if len(rows) != 24:
                raise ValueError(f"expected 24 predictions in {path}, found {len(rows)}")
            strict_report = score_exported_family_predictions(
                args.owner_key, rows, input_condition=condition
            )
            semantic_rows, recovered = semantic_boolean_records(rows)
            semantic_report = score_exported_family_predictions(
                args.owner_key, semantic_rows, input_condition=condition
            )
            strict = summarize_score(strict_report)
            semantic = summarize_score(semantic_report)
            status_counts = Counter(str(row.get("status")) for row in rows)
            correct_abstentions = sum(
                row.get("status") == "abstain"
                and condition == "question_only"
                and str(row["request_id"]) in ambiguous_question_ids
                for row in rows
            )
            summary["results"][model][condition] = {
                "strict": strict,
                "semantic": semantic,
                "quoted_boolean_recoveries": recovered,
                "raw_status_counts": dict(sorted(status_counts.items())),
                "question_only_ambiguous_items": len(ambiguous_question_ids)
                if condition == "question_only"
                else 0,
                "correct_abstentions": correct_abstentions,
                "appropriate_abstention_rate": (
                    correct_abstentions / len(ambiguous_question_ids)
                    if condition == "question_only" and ambiguous_question_ids
                    else None
                ),
                "mean_latency_ms": round(
                    sum(int(row.get("latency_ms") or 0) for row in rows) / len(rows), 2
                ),
                "max_cuda_memory_bytes": max(
                    int(row.get("cuda_peak_memory_allocated_bytes") or 0) for row in rows
                ),
            }
            (args.out / f"{model}_{condition}_strict_score.json").write_text(
                json.dumps(strict_report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            (args.out / f"{model}_{condition}_semantic_sensitivity.json").write_text(
                json.dumps(semantic_report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (args.out / "accuracy.svg").write_text(_svg_chart(summary), encoding="utf-8")
    print(
        json.dumps(
            {
                model: {
                    condition: {
                        "strict_accuracy": metrics["strict"]["assigned_item_accuracy"],
                        "strict_coverage": metrics["strict"]["coverage"],
                        "semantic_accuracy": metrics["semantic"]["assigned_item_accuracy"],
                        "appropriate_abstentions": metrics["correct_abstentions"],
                        "raw_status_counts": metrics["raw_status_counts"],
                        "quoted_boolean_recoveries": metrics["quoted_boolean_recoveries"],
                    }
                    for condition, metrics in conditions.items()
                }
                for model, conditions in summary["results"].items()
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
