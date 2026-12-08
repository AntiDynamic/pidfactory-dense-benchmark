"""Calculate exact state-only heuristic scores for development intervention families."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    DependencyExpression,
    VariableGate,
    dependency_expression_text,
    make_dependency_intervention_family,
)
from pidfactory.fingerprint_eval import (
    FamilyPrediction,
    heuristic_baselines,
    score_intervention_family,
)


def _families() -> tuple[tuple[str, DependencyExpression], ...]:
    a, b, c = (VariableGate(name) for name in "ABC")
    return (
        ("series_two", AllOf((a, b))),
        ("parallel_two", AnyOf((a, b))),
        ("shared_and_alternatives", AllOf((a, AnyOf((b, c))))),
        ("alternative_with_combined_dependencies", AnyOf((a, AllOf((b, c))))),
    )


def build_report(*, seed: int) -> dict[str, object]:
    families: list[dict[str, object]] = []
    for index, (family_id, expression) in enumerate(_families()):
        family = make_dependency_intervention_family(expression, seed=seed + index * 101)
        families.append(
            {
                "family_id": family_id,
                "dependency_specification": dependency_expression_text(expression),
                "state_count": len(family.variants),
                "answer_vector": list(family.answer_vector()),
                "baselines": heuristic_baselines(family),
            }
        )
    current = next(item for item in families if item["family_id"] == "shared_and_alternatives")
    current_family = make_dependency_intervention_family(_families()[2][1], seed=seed + 202)
    a_only_predictions = {
        variant.state: FamilyPrediction(variant.state[0]) for variant in current_family.variants
    }
    one_error_predictions = {
        variant.state: FamilyPrediction(
            not variant.expected_answer
            if variant.state == tuple(True for _ in variant.state)
            else variant.expected_answer
        )
        for variant in current_family.variants
    }
    a_only_metrics = score_intervention_family(current_family, a_only_predictions)
    one_error_metrics = score_intervention_family(current_family, one_error_predictions)
    return {
        "seed": seed,
        "report_type": "exact synthetic heuristic calculation; no model predictions",
        "real_model_predictions_available": False,
        "families": families,
        "synthetic_prediction_fixtures": [
            {
                "fixture": "inspect_A_only",
                "predictions_are_synthetic": True,
                "item_accuracy": a_only_metrics["assigned_item_accuracy"],
                "complete_family_correct": a_only_metrics["complete_family_correct"],
                "variable_sensitivity": a_only_metrics["variable_sensitivity"],
                "closest_heuristics": a_only_metrics["closest_heuristics"],
            },
            {
                "fixture": "oracle_vector_with_one_error_at_all_enabled",
                "predictions_are_synthetic": True,
                "item_accuracy": one_error_metrics["assigned_item_accuracy"],
                "complete_family_correct": one_error_metrics["complete_family_correct"],
                "variable_sensitivity": one_error_metrics["variable_sensitivity"],
                "closest_heuristics": one_error_metrics["closest_heuristics"],
            },
        ],
        "current_prototype_observation": {
            "family_id": current["family_id"],
            "state_count": current["state_count"],
            "single_variable_A_baseline": current["baselines"]["inspect_A_only"],
            "count_at_least_two_baseline": current["baselines"]["forward_count_at_least_2"],
            "interpretation": (
                "An individual accuracy of 87.5% is achievable by simple state-only rules; "
                "complete-family and context-specific metrics are needed to distinguish them."
            ),
        },
        "limitations": [
            "These are deterministic baselines over intervention states, not observed model behavior.",
            "The state bits represent declared edge-direction settings; they are not shown to a model.",
            "No independent training or test split is involved in these exact strategy calculations.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = build_report(seed=args.seed)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote exact heuristic baselines for {len(report['families'])} families to {args.out}")


if __name__ == "__main__":
    main()
