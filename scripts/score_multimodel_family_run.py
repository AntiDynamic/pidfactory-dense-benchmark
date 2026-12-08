#!/usr/bin/env python3
"""Create a key-free aggregate report from stored model-family predictions."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from pidfactory.fingerprint_eval import score_exported_family_predictions

_RELAXED_OBJECT = re.compile(
    r"\{\s*answer:\s*(true|false)\s*(?:,\s*confidence:\s*(?:\d+(?:\.\d+)?|null)\s*)?\}",
    flags=re.IGNORECASE,
)


def _relaxed_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map only exact plain YES/NO or simple unquoted answer objects to booleans."""
    normalized: list[dict[str, Any]] = []
    for original in records:
        record = dict(original)
        if record.get("status") == "invalid_response":
            raw = str(record.get("raw_response", "")).strip()
            if raw.casefold() in {"yes", "no"}:
                record["status"] = "ok"
                record["answer"] = raw.casefold() == "yes"
            else:
                match = _RELAXED_OBJECT.fullmatch(raw)
                if match:
                    record["status"] = "ok"
                    record["answer"] = match.group(1).casefold() == "true"
        normalized.append(record)
    return normalized


def _summarize(
    owner_key: Path, model_dir: Path, condition: str, *, normalization: str
) -> dict[str, Any]:
    records_path = model_dir / f"{condition}.jsonl"
    if not records_path.is_file():
        raise FileNotFoundError(records_path)
    records = [
        json.loads(line)
        for line in records_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if normalization == "relaxed_v1":
        records = _relaxed_records(records)
    scored = score_exported_family_predictions(
        owner_key,
        records,
        input_condition=condition,
    )
    family_reports = list(scored["family_reports"].values())
    status_counts: Counter[str] = Counter()
    for record in records:
        status_counts[str(record["status"])] += 1
    variable_totals: dict[str, dict[str, int]] = {}
    for family in family_reports:
        sensitivity = family["variable_sensitivity"]
        for variable, metrics in sensitivity.items():
            total = variable_totals.setdefault(
                variable,
                {
                    "pivotal_contexts": 0,
                    "pivotal_both_correct": 0,
                    "answer_preserving_contexts": 0,
                    "answer_preserving_both_correct": 0,
                    "answer_preserving_raw_consistent": 0,
                },
            )
            for metric in total:
                total[metric] += int(metrics[metric])
    pivotal_contexts = sum(item["pivotal_contexts"] for item in variable_totals.values())
    pivotal_correct = sum(item["pivotal_both_correct"] for item in variable_totals.values())
    preserving_contexts = sum(
        item["answer_preserving_contexts"] for item in variable_totals.values()
    )
    preserving_correct = sum(
        item["answer_preserving_both_correct"] for item in variable_totals.values()
    )
    preserving_consistent = sum(
        item["answer_preserving_raw_consistent"] for item in variable_totals.values()
    )
    exact_patterns = sum(bool(item["dependency_pattern_exact"]) for item in family_reports)
    complete_families = sum(int(item["complete_family_correct"]) for item in family_reports)
    return {
        "condition": condition,
        "model": model_dir.parent.name,
        "normalization": normalization,
        "assigned_items": scored["assigned_items"],
        "correct_items": scored["correct_items"],
        "assigned_item_accuracy": scored["assigned_item_accuracy"],
        "prediction_record_count": scored["prediction_record_count"],
        "unanswered_records": scored["unanswered_records"],
        "response_status_counts": dict(sorted(status_counts.items())),
        "family_count": scored["family_count"],
        "complete_family_correct": complete_families,
        "complete_family_accuracy": complete_families / scored["family_count"]
        if scored["family_count"]
        else None,
        "exact_dependency_patterns": exact_patterns,
        "dependency_pattern_accuracy": exact_patterns / scored["family_count"]
        if scored["family_count"]
        else None,
        "pivotal_contexts": pivotal_contexts,
        "pivotal_both_correct": pivotal_correct,
        "pivotal_accuracy": pivotal_correct / pivotal_contexts if pivotal_contexts else None,
        "answer_preserving_contexts": preserving_contexts,
        "answer_preserving_both_correct": preserving_correct,
        "answer_preserving_accuracy": preserving_correct / preserving_contexts
        if preserving_contexts
        else None,
        "answer_preserving_raw_consistent": preserving_consistent,
        "answer_preserving_consistency": preserving_consistent / preserving_contexts
        if preserving_contexts
        else None,
        "variable_sensitivity": variable_totals,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument(
        "--run-root",
        type=Path,
        required=True,
        help="Directory containing model/label/condition.jsonl prediction records",
    )
    parser.add_argument("--label", required=True)
    parser.add_argument("--normalization", choices=("strict", "relaxed_v1"), default="strict")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    model_dirs = sorted(path for path in args.run_root.iterdir() if path.is_dir())
    results = [
        _summarize(
            args.owner_key,
            model_dir / args.label,
            condition,
            normalization=args.normalization,
        )
        for model_dir in model_dirs
        for condition in ("image_question", "question_only", "graph_question")
        if (model_dir / args.label / f"{condition}.jsonl").is_file()
    ]
    report = {
        "schema_version": 1,
        "scoring_contract": (
            "strict frozen JSON Boolean/ABSTAIN; missing and invalid remain assigned errors"
            if args.normalization == "strict"
            else "supplementary relaxed_v1 accepts exact YES/NO and exact unquoted answer objects only"
        ),
        "results": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(args.out), "scored_model_conditions": len(results)}))


if __name__ == "__main__":
    main()
