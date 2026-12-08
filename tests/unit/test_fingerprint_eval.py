"""Family-level intervention scoring and shortcut baseline contracts."""

from __future__ import annotations

import pytest

from pidfactory.domain.interventions import make_reachability_intervention_family
from pidfactory.fingerprint_eval import (
    FamilyPrediction,
    heuristic_baselines,
    score_intervention_family,
)


def _oracle_predictions(family) -> dict[tuple[bool, ...], FamilyPrediction]:
    return {variant.state: FamilyPrediction(variant.expected_answer) for variant in family.variants}


def test_exact_graph_predictions_get_full_family_and_intervention_credit() -> None:
    family = make_reachability_intervention_family(23)
    report = score_intervention_family(family, _oracle_predictions(family))

    assert report["assigned_item_accuracy"] == 1.0
    assert report["answered_accuracy"] == 1.0
    assert report["complete_family_correct"] is True
    assert report["dependency_pattern_exact"] is True
    for metrics in report["variable_sensitivity"].values():
        assert metrics["pivotal_accuracy"] == 1.0
        assert metrics["answer_preserving_strict_accuracy"] == 1.0
        assert metrics["answer_preserving_consistency"] == 1.0


def test_single_variable_shortcut_gets_high_item_accuracy_but_fails_family() -> None:
    family = make_reachability_intervention_family(23)
    predictions = {variant.state: FamilyPrediction(variant.state[0]) for variant in family.variants}
    report = score_intervention_family(family, predictions)
    baselines = heuristic_baselines(family)

    assert report["assigned_item_accuracy"] == 0.875
    assert report["complete_family_correct"] is False
    assert report["dependency_pattern_exact"] is False
    assert baselines["always_false"]["accuracy"] == 0.625
    assert baselines["majority_answer"]["accuracy"] == 0.625
    assert baselines["inspect_A_only"]["accuracy"] == 0.875
    assert baselines["forward_count_at_least_2"]["accuracy"] == 0.875
    assert report["closest_heuristics"][0]["strategy"] == "inspect_A_only"


def test_same_accuracy_can_have_different_answer_preserving_behavior() -> None:
    family = make_reachability_intervention_family(23)
    oracle = _oracle_predictions(family)
    a_only = {variant.state: FamilyPrediction(variant.state[0]) for variant in family.variants}
    one_item_error = dict(oracle)
    one_item_error[(True, True, True)] = FamilyPrediction(False)

    a_report = score_intervention_family(family, a_only)
    error_report = score_intervention_family(family, one_item_error)
    assert a_report["assigned_item_accuracy"] == error_report["assigned_item_accuracy"]
    assert a_report["assigned_item_accuracy"] == 0.875
    assert (
        a_report["variable_sensitivity"]["C"]["answer_preserving_consistency"]
        > error_report["variable_sensitivity"]["C"]["answer_preserving_consistency"]
    )


def test_missing_invalid_and_abstained_states_remain_distinct() -> None:
    family = make_reachability_intervention_family(23)
    predictions = _oracle_predictions(family)
    predictions[(False, False, False)] = FamilyPrediction(None, "abstain")
    predictions[(False, False, True)] = FamilyPrediction(None, "invalid_response")
    predictions.pop((False, True, False))
    report = score_intervention_family(family, predictions)

    assert report["status_counts"] == {
        "ok": 5,
        "abstain": 1,
        "invalid_response": 1,
        "request_error": 0,
        "not_run": 1,
    }
    assert report["assigned_item_accuracy"] == 5 / 8
    assert report["answered_accuracy"] == 1.0
    assert report["complete_family_correct"] is False


def test_family_scorer_rejects_predictions_for_undeclared_states() -> None:
    family = make_reachability_intervention_family(23)
    predictions = _oracle_predictions(family)
    predictions[(False,)] = FamilyPrediction(False)
    with pytest.raises(ValueError, match="undeclared intervention states"):
        score_intervention_family(family, predictions)


def test_prediction_status_contract_rejects_inconsistent_values() -> None:
    with pytest.raises(ValueError, match="must not contain"):
        FamilyPrediction(True, "abstain")
    with pytest.raises(ValueError, match="must contain a Boolean"):
        FamilyPrediction(None, "ok")
