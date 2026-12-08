#!/usr/bin/env python3
"""Rebuild the six-model comparison from frozen raw predictions and a local owner key."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pidfactory.fingerprint_eval import score_exported_family_predictions

ROOT = Path(__file__).resolve().parents[1]
CONDITIONS = ("image_question", "question_only", "graph_question")
FAMILY_PACKAGE = ROOT / "docs/evidence/diagnostic_v3_2026-12-01/family_inference_inputs_v1"
MODEL_RUNS: dict[str, dict[str, Any]] = {
    "Qwen3-VL-2B": {
        "run_dir": ROOT
        / "docs/evidence/diagnostic_v3_2026-12-01/qwen3vl_t4_development_v2/predictions/2b",
        "metadata": ROOT
        / "docs/evidence/diagnostic_v3_2026-12-01/qwen3vl_t4_development_v2/predictions/2b/image_question.metadata.json",
        "run_summary": None,
        "semantic_rule": "exact parsed JSON Boolean string recovery",
    },
    "Qwen3-VL-4B": {
        "run_dir": ROOT
        / "docs/evidence/diagnostic_v3_2026-12-01/qwen3vl_t4_development_v2/predictions/4b",
        "metadata": ROOT
        / "docs/evidence/diagnostic_v3_2026-12-01/qwen3vl_t4_development_v2/predictions/4b/image_question.metadata.json",
        "run_summary": None,
        "semantic_rule": "strict parsed Boolean; no semantic recovery needed",
    },
    "Qwen3-VL-8B": {
        "run_dir": ROOT / "docs/evidence/multimodel_smoke_attempt_6/8b/qwen8_full_v6",
        "metadata": ROOT
        / "docs/evidence/multimodel_smoke_attempt_6/8b/qwen8_full_v6/image_question.metadata.json",
        "run_summary": ROOT
        / "docs/evidence/multimodel_smoke_attempt_6/8b/qwen8_full_v6/run_summary.json",
        "semantic_rule": "strict parsed Boolean; no semantic recovery needed",
    },
    "SmolVLM2-2.2B": {
        "run_dir": ROOT / "docs/evidence/multimodel_smoke_attempt_3/smol2/smoke_v3_smol_full",
        "metadata": ROOT
        / "docs/evidence/multimodel_smoke_attempt_3/smol2/smoke_v3_smol_full/image_question.metadata.json",
        "run_summary": ROOT
        / "docs/evidence/multimodel_smoke_attempt_3/smol2/smoke_v3_smol_full/run_summary.json",
        "semantic_rule": "exact YES/NO, Boolean JSON string, or frozen unquoted Boolean object normalization",
    },
    "Phi-3.5-Vision": {
        "run_dir": ROOT / "docs/evidence/multimodel_smoke_attempt_5/phi35/smoke_v5_qwen8_phi_full",
        "metadata": ROOT
        / "docs/evidence/multimodel_smoke_attempt_5/phi35/smoke_v5_qwen8_phi_full/image_question.metadata.json",
        "run_summary": ROOT
        / "docs/evidence/multimodel_smoke_attempt_5/phi35/smoke_v5_qwen8_phi_full/run_summary.json",
        "semantic_rule": "strict parsed Boolean; no semantic recovery needed",
    },
    "InternVL3.5-8B": {
        "run_dir": ROOT / "docs/evidence/internvl35_colab_fallback_v1/kaggle_full",
        "metadata": ROOT
        / "docs/evidence/internvl35_colab_fallback_v1/kaggle_full/image_question.metadata.json",
        "run_summary": ROOT
        / "docs/evidence/internvl35_colab_fallback_v1/kaggle_full/run_summary.json",
        "semantic_rule": "strict parsed Boolean; no semantic recovery needed",
    },
}

_UNQUOTED_BOOL = re.compile(
    r"\{\s*answer:\s*(true|false)\s*(?:,\s*confidence:\s*(?:\d+(?:\.\d+)?|null)\s*)?\}",
    flags=re.IGNORECASE,
)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _semantic_records(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Recover only explicit, unambiguous Boolean strings from invalid outputs."""
    normalized: list[dict[str, Any]] = []
    recovered = 0
    for original in rows:
        row = dict(original)
        if row.get("status") == "invalid_response":
            parsed = row.get("parsed_json")
            value = parsed.get("answer") if isinstance(parsed, dict) else None
            if isinstance(value, bool):
                row.update(status="ok", answer=value)
                recovered += 1
            elif isinstance(value, str) and value.strip().casefold() in {"true", "false"}:
                row.update(status="ok", answer=value.strip().casefold() == "true")
                recovered += 1
            else:
                raw = str(row.get("raw_response", "")).strip()
                if raw.casefold() in {"yes", "no"}:
                    row.update(status="ok", answer=raw.casefold() == "yes")
                    recovered += 1
                else:
                    match = _UNQUOTED_BOOL.fullmatch(raw)
                    if match:
                        row.update(status="ok", answer=match.group(1).casefold() == "true")
                        recovered += 1
        normalized.append(row)
    return normalized, recovered


def _family_metrics(report: dict[str, Any]) -> dict[str, Any]:
    families = report["family_reports"]
    complete = sum(int(family["complete_family_correct"]) for family in families.values())
    variable_totals: dict[str, dict[str, int]] = {}
    for family in families.values():
        for variable, metrics in family["variable_sensitivity"].items():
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
            for name in total:
                total[name] += int(metrics[name])
    pivotal_n = sum(values["pivotal_contexts"] for values in variable_totals.values())
    pivotal_correct = sum(values["pivotal_both_correct"] for values in variable_totals.values())
    invariant_n = sum(values["answer_preserving_contexts"] for values in variable_totals.values())
    invariant_correct = sum(
        values["answer_preserving_both_correct"] for values in variable_totals.values()
    )
    invariant_consistent = sum(
        values["answer_preserving_raw_consistent"] for values in variable_totals.values()
    )
    exact_dependencies = sum(
        bool(family["dependency_pattern_exact"]) for family in families.values()
    )
    return {
        "complete_families_correct": complete,
        "family_count": report["family_count"],
        "pivotal_correct": pivotal_correct,
        "pivotal_contexts": pivotal_n,
        "pivotal_accuracy": pivotal_correct / pivotal_n if pivotal_n else None,
        "answer_preserving_both_correct": invariant_correct,
        "answer_preserving_contexts": invariant_n,
        "answer_preserving_accuracy": invariant_correct / invariant_n if invariant_n else None,
        "answer_preserving_raw_consistent": invariant_consistent,
        "raw_consistency_rate": invariant_consistent / invariant_n if invariant_n else None,
        "exact_dependency_families": exact_dependencies,
        "variable_sensitivity": variable_totals,
    }


def _owner_maps(owner_key_path: Path) -> tuple[dict[str, dict[str, dict[str, Any]]], set[str]]:
    owner = json.loads(owner_key_path.read_text(encoding="utf-8"))
    by_condition: dict[str, dict[str, dict[str, Any]]] = {}
    for condition in CONDITIONS:
        rows = [row for row in owner["packages"] if row["input_condition"] == condition]
        by_condition[condition] = {str(row["request_id"]): row for row in rows}
    question_rows = _jsonl(FAMILY_PACKAGE / "question_only" / "requests.jsonl")
    answers_by_question: dict[str, set[bool]] = {}
    for row in question_rows:
        key = by_condition["question_only"][str(row["request_id"])]
        answers_by_question.setdefault(str(row["question"]), set()).add(bool(key["answer"]))
    ambiguous = {
        str(row["request_id"])
        for row in question_rows
        if len(answers_by_question[str(row["question"])]) > 1
    }
    return by_condition, ambiguous


def _score_model(
    name: str,
    spec: dict[str, Any],
    owner_key_path: Path,
    owner_by_condition: dict[str, dict[str, dict[str, Any]]],
    ambiguous_question_ids: set[str],
    expected_fingerprint: dict[str, dict[str, str]],
) -> dict[str, Any]:
    run_dir: Path = spec["run_dir"]
    model_results: dict[str, Any] = {}
    metadata_path: Path = spec["metadata"]
    image_metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    runtime = image_metadata.get("runtime", {})
    run_summary = (
        json.loads(Path(spec["run_summary"]).read_text(encoding="utf-8"))
        if spec["run_summary"]
        else {}
    )
    model_id = image_metadata.get("model_id") or run_summary.get("model_id")
    revision = image_metadata.get("model_revision") or run_summary.get("model_revision")
    for condition in CONDITIONS:
        raw_path = run_dir / f"{condition}.jsonl"
        rows = _jsonl(raw_path)
        if len(rows) != 24:
            raise ValueError(f"{name}/{condition}: expected 24 raw outputs, got {len(rows)}")
        current_fingerprint = {str(row["request_id"]): str(row["request_sha256"]) for row in rows}
        if current_fingerprint != expected_fingerprint[condition]:
            raise ValueError(f"{name}/{condition}: frozen request fingerprints do not match")
        strict = score_exported_family_predictions(owner_key_path, rows, input_condition=condition)
        semantic_rows, recovered = _semantic_records(rows)
        semantic = score_exported_family_predictions(
            owner_key_path, semantic_rows, input_condition=condition
        )
        statuses = Counter(str(row.get("status")) for row in rows)
        strict_answers = Counter(
            str(row["answer"]).casefold()
            for row in rows
            if row.get("status") == "ok" and isinstance(row.get("answer"), bool)
        )
        semantic_answers = Counter(
            str(row["answer"]).casefold()
            for row in semantic_rows
            if row.get("status") == "ok" and isinstance(row.get("answer"), bool)
        )
        expected_answers = Counter(
            str(owner_by_condition[condition][str(row["request_id"])]["answer"]).casefold()
            for row in rows
        )
        appropriate_abstentions = sum(
            row.get("status") == "abstain"
            and condition == "question_only"
            and str(row["request_id"]) in ambiguous_question_ids
            for row in rows
        )
        latencies = [float(row["latency_ms"]) for row in rows if row.get("latency_ms") is not None]
        image_sizes = sorted(
            {
                tuple(row["native_image_size"])
                for row in rows
                if isinstance(row.get("native_image_size"), list)
            }
        )
        processor_sizes = sorted(
            {
                tuple(row["processor_image_size_pixels"])
                for row in rows
                if isinstance(row.get("processor_image_size_pixels"), list)
            }
        )
        tile_counts = Counter(
            str(row["processed_tile_count"])
            for row in rows
            if row.get("processed_tile_count") is not None
        )
        model_results[condition] = {
            "request_count": len(rows),
            "strict": {
                "correct": strict["correct_items"],
                "assigned": strict["assigned_items"],
                "accuracy": strict["assigned_item_accuracy"],
                "coverage": sum(
                    family["answered_items"] for family in strict["family_reports"].values()
                )
                / strict["assigned_items"],
                "response_status_counts": dict(sorted(statuses.items())),
                "response_distribution": dict(sorted(strict_answers.items())),
                **_family_metrics(strict),
            },
            "semantic": {
                "correct": semantic["correct_items"],
                "assigned": semantic["assigned_items"],
                "accuracy": semantic["assigned_item_accuracy"],
                "coverage": sum(
                    family["answered_items"] for family in semantic["family_reports"].values()
                )
                / semantic["assigned_items"],
                "response_distribution": dict(sorted(semantic_answers.items())),
                "responses_recovered_from_format": recovered,
                **_family_metrics(semantic),
            },
            "reference_answer_distribution": dict(sorted(expected_answers.items())),
            "appropriate_question_only_abstentions": appropriate_abstentions,
            "question_only_ambiguous_items": len(ambiguous_question_ids)
            if condition == "question_only"
            else None,
            "runtime": {
                "mean_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
                "median_latency_ms": median(latencies) if latencies else None,
                "native_image_sizes": [list(item) for item in image_sizes],
                "processor_image_sizes": [list(item) for item in processor_sizes],
                "tile_count_distribution": dict(sorted(tile_counts.items())),
            },
            "raw_file_sha256": _sha256(raw_path),
        }
    return {
        "model_id": model_id,
        "revision": revision,
        "model_architecture": runtime.get("model_architecture")
        or run_summary.get("runtime", {}).get("model_architecture"),
        "runtime_contract": {
            "precision": image_metadata.get("precision")
            or run_summary.get("runtime", {}).get("model_settings", {}).get("precision"),
            "quantization": image_metadata.get("quantization")
            if "quantization" in image_metadata
            else run_summary.get("runtime", {}).get("model_settings", {}).get("quantization"),
            "transformers": runtime.get("transformers_version")
            or run_summary.get("runtime", {}).get("transformers_version"),
            "torch": runtime.get("torch_version")
            or run_summary.get("runtime", {}).get("torch_version"),
            "cuda": runtime.get("cuda_version")
            or run_summary.get("runtime", {}).get("cuda_version"),
            "gpu_devices": runtime.get("gpu_devices")
            or (
                [{"name": runtime["gpu"]}]
                if runtime.get("gpu")
                else run_summary.get("runtime", {}).get("gpu_devices")
            ),
            "device_map": runtime.get("device_map")
            or run_summary.get("runtime", {}).get("device_map"),
            "model_settings": runtime.get("model_settings")
            or run_summary.get("runtime", {}).get("model_settings"),
            "processor": image_metadata.get("image_processor")
            or runtime.get("image_processor")
            or run_summary.get("runtime", {}).get("model_settings", {}).get("image_processor"),
            "processor_limits": {
                key: image_metadata[key]
                for key in (
                    "min_pixels",
                    "max_pixels",
                    "image_processor_size",
                    "image_processor_max_image_size",
                    "image_processor_splitting",
                    "image_processor_max_grid_tiles",
                    "image_processor_thumbnail",
                )
                if key in image_metadata
            },
        },
        "semantic_normalization": spec["semantic_rule"],
        "conditions": model_results,
        "source_files": {
            condition: _sha256(run_dir / f"{condition}.jsonl") for condition in CONDITIONS
        },
    }


def _plot(summary: dict[str, Any], path: Path) -> None:
    names = list(summary["models"])
    colors = {"image_question": "#2868a7", "graph_question": "#e39a35", "question_only": "#688f66"}
    fig, axes = plt.subplots(1, 2, figsize=(14, 6), sharey=True, constrained_layout=True)
    x = list(range(len(names)))
    width = 0.23
    for axis, metric in zip(axes, ("strict", "semantic"), strict=True):
        for index, condition in enumerate(CONDITIONS):
            vals = [
                summary["models"][name]["conditions"][condition][metric]["accuracy"]
                for name in names
            ]
            bars = axis.bar(
                [item + (index - 1) * width for item in x],
                vals,
                width,
                color=colors[condition],
                label=condition.replace("_", " "),
            )
            for bar, value in zip(bars, vals, strict=True):
                axis.text(
                    bar.get_x() + bar.get_width() / 2,
                    value + 0.025,
                    f"{value:.0%}",
                    ha="center",
                    fontsize=8,
                    rotation=90,
                )
        axis.set_title(f"{metric.title()} accuracy")
        axis.set_xticks(x, names, rotation=35, ha="right")
        axis.set_ylim(0, 1.12)
        axis.grid(axis="y", color="#d9e0e7")
        axis.set_axisbelow(True)
        if metric == "strict":
            axis.set_ylabel("Assigned-item accuracy (n=24 per condition)")
        axis.legend(frameon=False, fontsize=8)
    fig.suptitle(
        "Six-model comparison: four intervention graph families", fontsize=15, fontweight="bold"
    )
    fig.text(
        0.5,
        -0.015,
        "Exploratory; all models share 24 tasks from four graphs. Semantic scores use the model-specific frozen normalization rule.",
        ha="center",
        fontsize=9,
    )
    fig.savefig(path.with_suffix(".png"), dpi=160, bbox_inches="tight")
    fig.savefig(path.with_suffix(".svg"), bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    owner_by_condition, ambiguous = _owner_maps(args.owner_key)
    expected_fingerprint: dict[str, dict[str, str]] = {}
    for condition in CONDITIONS:
        req = _jsonl(FAMILY_PACKAGE / condition / "requests.jsonl")
        expected_fingerprint[condition] = {
            str(row["request_id"]): str(row["request_sha256"])
            for row in json.loads(
                (FAMILY_PACKAGE / condition / "package_manifest.json").read_text()
            )["records"]
        }
        if {str(row["request_id"]) for row in req} != set(expected_fingerprint[condition]):
            raise ValueError(f"frozen package mismatch in {condition}")
    models = {
        name: _score_model(
            name, spec, args.owner_key, owner_by_condition, ambiguous, expected_fingerprint
        )
        for name, spec in MODEL_RUNS.items()
    }
    args.out.mkdir(parents=True, exist_ok=False)
    summary = {
        "schema_version": 1,
        "title": "Six-model response and intervention comparison",
        "status": "exploratory; four underlying graph families; independent review pending",
        "models_evaluated": len(models),
        "model_family_count": 4,
        "requests_per_model": {condition: 24 for condition in CONDITIONS},
        "request_count": 72 * len(models),
        "frozen_package": {
            condition: {
                "manifest_sha256": _sha256(FAMILY_PACKAGE / condition / "package_manifest.json"),
                "request_order_sha256": json.loads(
                    (FAMILY_PACKAGE / condition / "package_manifest.json").read_text()
                )["request_order_sha256"],
            }
            for condition in CONDITIONS
        },
        "limitations": [
            "All six models were evaluated on the same four underlying semantic graph families.",
            "Question variants within a graph family are correlated and are not independent samples.",
            "Question-only abstention appropriateness is based only on identical prompt strings with conflicting owner-key answers.",
            "Semantic normalization is deliberately narrow and does not replace strict scoring.",
            "Smoke runs are excluded; the three-request Colab smoke is not used in these metrics.",
        ],
        "models": models,
    }
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _plot(summary, args.out / "comparison")
    readme = """# Six-model exploratory comparison\n\n"""
    readme += (
        "This report is rebuilt from the preserved raw responses for six model configurations "
        "on the same frozen 24-request package in each of three evidence conditions. The 72 "
        "requests per model are 24 image+question, 24 question-only and 24 textual-graph+question. "
        "The six runs total 432 requests. Smoke runs are excluded.\n\n"
        "The benchmark contains only four underlying graph families; question variants and family "
        "states are correlated. These are exploratory development observations, not a broad "
        "estimate of model visual reasoning. Independent review is pending.\n\n"
        "## Scoring\n\n"
        "Strict accuracy uses the original response parser and frozen answer contract. Semantic "
        "accuracy additionally accepts only unambiguous, explicit Boolean equivalents from invalid "
        "responses (exact JSON Boolean strings, exact YES/NO, or the frozen unquoted Boolean object "
        "form). It does not reinterpret prose. Both denominators remain all 24 assigned requests. "
        "The strict status counts preserve invalid responses and abstentions.\n\n"
        "The raw-consistency and answer-preserving measures are distinct: consistency means the "
        "normalized response did not change across a certified answer-preserving pair; correctness "
        "requires both responses in that pair to match the reference. Pivotal accuracy requires "
        "both answers in a pivotal pair to be correct.\n\n"
        "## Scores by condition\n\n"
        "| Model | Condition | Strict | Semantic | Complete families | Pivotal pairs | Semantic response distribution |\n"
        "|---|---|---:|---:|---:|---:|---|\n"
    )
    for model_name, model_data in models.items():
        for condition in CONDITIONS:
            condition_data = model_data["conditions"][condition]
            strict = condition_data["strict"]
            semantic = condition_data["semantic"]
            response_distribution = (
                ", ".join(
                    f"{answer} {count}"
                    for answer, count in semantic["response_distribution"].items()
                )
                or "no normalized Boolean responses"
            )
            readme += (
                f"| {model_name} | {condition} | {strict['correct']}/24 | "
                f"{semantic['correct']}/24 | {strict['complete_families_correct']}/4 | "
                f"{strict['pivotal_correct']}/{strict['pivotal_contexts']} | "
                f"{response_distribution} |\n"
            )
    readme += (
        "\n"
        "## Correction to prior summary\n\n"
        "Scoring the raw Qwen3-VL-2B question-only records against the owner key confirms "
        "14/24 semantic accuracy (58.3%) and 0/24 strict accuracy due to response-format "
        "violations. Historical artifacts remain unchanged.\n\n"
        "## Files\n\n"
        "- `summary.json`: request-level aggregate metrics, run revisions, processor/runtime "
        "metadata and source raw-file hashes.\n"
        "- `comparison.png` and `comparison.svg`: strict and semantic accuracy by condition.\n\n"
        "Rebuild with `uv run python scripts/build_six_model_comparison.py --owner-key "
        "runs/family_inference_inputs_v1_owner_key.json --out "
        "docs/evidence/model_comparison_reproduction` (choose a new output directory).\n\n"
        "`summary.json` contains no owner key or expected answers. Reproduction requires the local "
        "private owner-key file and the preserved raw prediction files; do not upload that key.\n"
    )
    (args.out / "README.md").write_text(readme, encoding="utf-8")
    print(
        json.dumps(
            {
                name: {
                    condition: {
                        "strict": f"{model['conditions'][condition]['strict']['correct']}/24",
                        "semantic": f"{model['conditions'][condition]['semantic']['correct']}/24",
                        "statuses": model["conditions"][condition]["strict"][
                            "response_status_counts"
                        ],
                        "complete_families": f"{model['conditions'][condition]['strict']['complete_families_correct']}/4",
                        "pivotal": f"{model['conditions'][condition]['strict']['pivotal_correct']}/{model['conditions'][condition]['strict']['pivotal_contexts']}",
                    }
                    for condition in CONDITIONS
                }
                for name, model in models.items()
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
