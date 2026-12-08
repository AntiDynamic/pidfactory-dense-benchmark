"""Curate raw predictions and owner-key-scored summaries without exporting the key."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

from pidfactory.fingerprint_eval import score_exported_family_predictions

CONDITIONS = ("image_question", "question_only", "graph_question")
MODELS = ("2b", "4b")


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object in {path}")
    return value


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"expected JSON object records in {path}")
    return rows


def _raw_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "request_count": len(rows),
        "status_counts": dict(sorted(Counter(str(row.get("status")) for row in rows).items())),
        "native_image_sizes": sorted(
            {tuple(row["native_image_size"]) for row in rows if row.get("native_image_size")}
        ),
        "processed_image_sizes": sorted(
            {
                tuple(row["processor_image_size_pixels"])
                for row in rows
                if row.get("processor_image_size_pixels")
            }
        ),
        "max_cuda_memory_allocated_bytes": max(
            (
                int(row["cuda_peak_memory_allocated_bytes"])
                for row in rows
                if row.get("cuda_peak_memory_allocated_bytes") is not None
            ),
            default=None,
        ),
        "mean_latency_ms": round(
            sum(float(row["latency_ms"]) for row in rows if row.get("latency_ms") is not None)
            / max(1, sum(row.get("latency_ms") is not None for row in rows)),
            2,
        ),
    }


def _strict_summary(score: dict[str, Any]) -> dict[str, Any]:
    family_reports = list(score["family_reports"].values())
    return {
        "assigned_items": score["assigned_items"],
        "correct_items": score["correct_items"],
        "assigned_item_accuracy": score["assigned_item_accuracy"],
        "complete_families_correct": sum(
            bool(item["complete_family_correct"]) for item in family_reports
        ),
        "family_count": score["family_count"],
        "dependency_pattern_exact_families": sum(
            bool(item["dependency_pattern_exact"]) for item in family_reports
        ),
        "prediction_record_count": score["prediction_record_count"],
        "unanswered_records": score["unanswered_records"],
    }


def curate_run(
    *, run_root: Path, owner_key: Path, output: Path, kaggle_smoke_root: Path | None = None
) -> dict[str, Any]:
    full_summary = _read_json(run_root / "full_summary.json")
    analysis_summary = _read_json(run_root / "analysis" / "summary.json")
    model_summaries: dict[str, Any] = {}
    output.mkdir(parents=True, exist_ok=True)
    for model in MODELS:
        run_dir = run_root / model / "development_v2"
        model_metadata = _read_json(run_dir / "run_summary.json")
        conditions: dict[str, Any] = {}
        for condition in CONDITIONS:
            source = run_dir / f"{condition}.jsonl"
            rows = _read_jsonl(source)
            score = score_exported_family_predictions(owner_key, rows, input_condition=condition)
            destination = output / "predictions" / model / f"{condition}.jsonl"
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            analysis_model = analysis_summary["results"][model]
            semantic = analysis_model[condition]["semantic"]
            conditions[condition] = {
                "raw": _raw_summary(rows),
                "strict_owner_key_score": _strict_summary(score),
                "semantic_normalized": {
                    "assigned_item_accuracy": semantic["assigned_item_accuracy"],
                    "answered_accuracy": semantic["answered_accuracy"],
                    "coverage": semantic["coverage"],
                    "complete_families_correct": semantic["complete_families_correct"],
                    "family_count": semantic["family_count"],
                    "dependency_pattern_exact_families": semantic[
                        "dependency_pattern_exact_families"
                    ],
                    "status_counts": semantic["status_counts"],
                },
                "raw_jsonl_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "curated_jsonl": str(destination.relative_to(output)),
            }
        model_summaries[model] = {
            "model_id": model_metadata["model_id"],
            "model_revision": model_metadata["model_revision"],
            "runtime": model_metadata["runtime"],
            "runtime_utc": model_metadata["runtime_utc"],
            "conditions": conditions,
        }

    report: dict[str, Any] = {
        "schema_version": "qwen3vl_development_results_v1",
        "label": "exploratory development; independent review pending",
        "source_run": str(run_root),
        "source_bundle_sha256": full_summary["bundle_sha256"],
        "package_order_hashes": {
            name: row["request_order_sha256"] for name, row in full_summary["packages"].items()
        },
        "models": model_summaries,
        "interpretation": [
            "Both models had zero fully correct intervention families in all three evidence conditions.",
            "Image and graph conditions each yielded 50% semantic-normalized item accuracy for both models; this does not isolate image extraction as the main limitation.",
            "The 2B image and question-only outputs failed the strict Boolean response contract for all requests, so their strict assigned-task scores remain lower than semantic-normalized scores.",
            "The 4B model abstained on every question-only request in this run; this is not counted as an answer-correctness success.",
            "Observed outputs describe behavior on this small development family set and do not establish internal reasoning causes or broad model rankings.",
        ],
        "independent_review": "pending",
        "owner_key_included": False,
    }

    if kaggle_smoke_root is not None:
        kaggle_summary = _read_json(kaggle_smoke_root / "smoke_summary.json")
        runtime = _read_json(kaggle_smoke_root / "kaggle_runtime.json")
        smoke_models: dict[str, Any] = {}
        for model in MODELS:
            smoke_conditions: dict[str, Any] = {}
            for condition in CONDITIONS:
                source = kaggle_smoke_root / model / "smoke" / f"{condition}.jsonl"
                rows = _read_jsonl(source)
                score = score_exported_family_predictions(
                    owner_key, rows, input_condition=condition
                )
                destination = output / "kaggle_smoke" / model / f"{condition}.jsonl"
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
                smoke_conditions[condition] = {
                    "raw": _raw_summary(rows),
                    "strict_owner_key_score": _strict_summary(score),
                    "raw_jsonl_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                    "curated_jsonl": str(destination.relative_to(output)),
                }
            smoke_models[model] = {
                "returncode": kaggle_summary["models"][model]["returncode"],
                "conditions": smoke_conditions,
            }
        report["kaggle_smoke"] = {
            "runtime": runtime,
            "models": smoke_models,
            "note": "six real requests (one per condition and model); smoke validation only, not the complete benchmark run",
        }

    (output / "results.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kaggle-smoke-root", type=Path)
    args = parser.parse_args()
    result = curate_run(
        run_root=args.run_root,
        owner_key=args.owner_key,
        output=args.out,
        kaggle_smoke_root=args.kaggle_smoke_root,
    )
    print(
        json.dumps(
            {
                "out": str(args.out),
                "models": sorted(result["models"]),
                "kaggle_smoke_included": "kaggle_smoke" in result,
            }
        )
    )


if __name__ == "__main__":
    main()
