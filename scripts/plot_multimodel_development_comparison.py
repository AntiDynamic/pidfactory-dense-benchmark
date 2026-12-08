#!/usr/bin/env python3
"""Plot preserved Qwen and SmolVLM2 development scores by evidence condition."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
QWEN_RESULTS = ROOT / "docs/evidence/qwen3vl_development_v2/results.json"
SMOL_STRICT = ROOT / "docs/evidence/multimodel_smoke_attempt_3/score_summary.json"
SMOL_SEMANTIC = ROOT / "docs/evidence/multimodel_smoke_attempt_3/semantic_score_summary.json"
PHI_STRICT = ROOT / "docs/evidence/multimodel_smoke_attempt_5/strict_scores.json"
PHI_RUN = (
    ROOT / "docs/evidence/multimodel_smoke_attempt_5/phi35/smoke_v5_qwen8_phi_full/run_summary.json"
)
QWEN8_STRICT = ROOT / "docs/evidence/multimodel_smoke_attempt_6/strict_scores.json"
QWEN8_SEMANTIC = ROOT / "docs/evidence/multimodel_smoke_attempt_6/semantic_scores.json"
QWEN8_RUN = ROOT / "docs/evidence/multimodel_smoke_attempt_6/8b/qwen8_full_v6/run_summary.json"
OUTPUT = ROOT / "docs/evidence/model_comparison_dev_v3"
CONDITIONS = ("image_question", "question_only", "graph_question")


def _load_scores() -> dict[str, Any]:
    qwen = json.loads(QWEN_RESULTS.read_text(encoding="utf-8"))
    strict_smol = json.loads(SMOL_STRICT.read_text(encoding="utf-8"))
    semantic_smol = json.loads(SMOL_SEMANTIC.read_text(encoding="utf-8"))
    phi = json.loads(PHI_STRICT.read_text(encoding="utf-8"))
    qwen8_strict = json.loads(QWEN8_STRICT.read_text(encoding="utf-8"))
    qwen8_semantic = json.loads(QWEN8_SEMANTIC.read_text(encoding="utf-8"))
    scores: dict[str, dict[str, dict[str, float | int | None]]] = {}
    model_metadata: dict[str, dict[str, str]] = {}
    for key, model in qwen["models"].items():
        name = f"Qwen3-VL-{key}"
        scores[name] = {}
        model_metadata[name] = {
            "model_id": model["model_id"],
            "revision": model["model_revision"],
        }
        for condition, result in model["conditions"].items():
            scores[f"Qwen3-VL-{key}"][condition] = {
                "strict": result["strict_owner_key_score"]["assigned_item_accuracy"],
                "semantic": result["semantic_normalized"]["assigned_item_accuracy"],
                "requests": result["raw"]["request_count"],
                "graph_families": result["strict_owner_key_score"]["family_count"],
            }
    strict_by_condition = {
        result["condition"]: result
        for result in strict_smol["results"]
        if result["model"] == "smol2"
    }
    semantic_by_condition = {
        result["condition"]: result
        for result in semantic_smol["results"]
        if result["model"] == "smol2"
    }
    scores["SmolVLM2-2.2B"] = {
        condition: {
            "strict": strict_by_condition[condition]["assigned_item_accuracy"],
            "semantic": semantic_by_condition[condition]["assigned_item_accuracy"],
            "requests": strict_by_condition[condition]["assigned_items"],
            "graph_families": strict_by_condition[condition]["family_count"],
        }
        for condition in CONDITIONS
    }
    smol_runtime = json.loads(
        (
            ROOT
            / "docs/evidence/multimodel_smoke_attempt_3/smol2/smoke_v3_smol_full/run_summary.json"
        ).read_text(encoding="utf-8")
    )
    model_metadata["SmolVLM2-2.2B"] = {
        "model_id": smol_runtime["model_id"],
        "revision": smol_runtime["model_revision"],
    }
    phi_runtime = json.loads(PHI_RUN.read_text(encoding="utf-8"))
    phi_name = "Phi-3.5-Vision"
    phi_results = {
        result["condition"]: result for result in phi["results"] if result["model"] == "phi35"
    }
    scores[phi_name] = {
        condition: {
            "strict": phi_results[condition]["assigned_item_accuracy"],
            "semantic": phi_results[condition]["assigned_item_accuracy"],
            "requests": phi_results[condition]["assigned_items"],
            "graph_families": phi_results[condition]["family_count"],
        }
        for condition in CONDITIONS
    }
    model_metadata[phi_name] = {
        "model_id": phi_runtime["model_id"],
        "revision": phi_runtime["model_revision"],
    }
    qwen8_runtime = json.loads(QWEN8_RUN.read_text(encoding="utf-8"))
    qwen8_name = "Qwen3-VL-8B"
    qwen8_strict_results = {
        result["condition"]: result for result in qwen8_strict["results"] if result["model"] == "8b"
    }
    qwen8_semantic_results = {
        result["condition"]: result
        for result in qwen8_semantic["results"]
        if result["model"] == "8b"
    }
    scores[qwen8_name] = {
        condition: {
            "strict": qwen8_strict_results[condition]["assigned_item_accuracy"],
            "semantic": qwen8_semantic_results[condition]["assigned_item_accuracy"],
            "requests": qwen8_strict_results[condition]["assigned_items"],
            "graph_families": qwen8_strict_results[condition]["family_count"],
        }
        for condition in CONDITIONS
    }
    model_metadata[qwen8_name] = {
        "model_id": qwen8_runtime["model_id"],
        "revision": qwen8_runtime["model_revision"],
    }
    return {"scores": scores, "metadata": model_metadata}


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    loaded = _load_scores()
    scores = loaded["scores"]
    data: dict[str, Any] = {
        "schema_version": 1,
        "status": "exploratory; independent human review pending",
        "source_contracts": {
            "qwen": "preserved Qwen development v2 report; original scoring retained",
            "smol_strict": "frozen strict Boolean JSON schema",
            "smol_semantic": "supplementary relaxed_v1 exact YES/NO or unquoted answer object",
            "phi": "full 72-request Kaggle run; strict contract valid for all responses",
        },
        "models": scores,
        "model_metadata": loaded["metadata"],
        "limitations": [
            "All results use the same 24 assigned items and four intervention graph families.",
            "The strict and semantic scores differ when a model violates the response schema.",
            "This small development set is unreviewed by independent human annotators.",
            "The models are not independent graph-family samples; all share the same four families.",
        ],
    }
    (OUTPUT / "chart_data.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")

    model_names = list(scores)
    colors = {"strict": "#17324d", "semantic": "#4f8f8b"}
    fig, axes = plt.subplots(1, 3, figsize=(14, 5.2), sharey=True, constrained_layout=True)
    positions = np.arange(len(model_names))
    width = 0.34
    for axis, condition in zip(axes, CONDITIONS, strict=False):
        for offset, metric in ((-width / 2, "strict"), (width / 2, "semantic")):
            values = [float(scores[name][condition][metric] or 0) for name in model_names]
            bars = axis.bar(
                positions + offset, values, width, color=colors[metric], label=metric.title()
            )
            for bar, value in zip(bars, values, strict=True):
                axis.text(
                    bar.get_x() + bar.get_width() / 2,
                    min(0.98, value + 0.035),
                    f"{value:.0%}",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    rotation=90,
                )
        axis.set_title(condition.replace("_", " ").title())
        axis.set_xticks(positions, model_names, rotation=35, ha="right")
        axis.set_ylim(0, 1.1)
        axis.grid(axis="y", color="#d9e0e7", linewidth=0.8)
        axis.set_axisbelow(True)
    axes[0].set_ylabel("Assigned-item accuracy (24 tasks)")
    axes[0].legend(frameon=False, loc="upper left")
    fig.suptitle("Development evaluation by evidence condition", fontsize=15, fontweight="bold")
    fig.text(
        0.5,
        -0.02,
        "Four graph families per model. Strict: frozen JSON contract. Semantic: normalized response; exploratory, human review pending.",
        ha="center",
        fontsize=9,
        color="#475569",
    )
    for suffix in ("png", "svg"):
        fig.savefig(OUTPUT / f"accuracy_by_condition.{suffix}", dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(json.dumps({"output": str(OUTPUT), "models": model_names, "conditions": CONDITIONS}))


if __name__ == "__main__":
    main()
