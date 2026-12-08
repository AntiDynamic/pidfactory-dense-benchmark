"""Family-level behavioral metrics for bounded intervention experiments."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Literal, Protocol, cast

PredictionStatus = Literal["ok", "abstain", "invalid_response", "request_error", "not_run"]


class _ScorableVariant(Protocol):
    @property
    def state(self) -> tuple[bool, ...]: ...

    @property
    def expected_answer(self) -> bool: ...


class _ScorableFamily(Protocol):
    @property
    def variable_edge_ids(self) -> tuple[str, ...]: ...

    @property
    def variable_names(self) -> tuple[str, ...]: ...

    @property
    def variants(self) -> Sequence[_ScorableVariant]: ...


@dataclass(frozen=True)
class _ExpectedVariant:
    state: tuple[bool, ...]
    expected_answer: bool


@dataclass(frozen=True)
class _ExpectedFamily:
    variable_edge_ids: tuple[str, ...]
    variable_names: tuple[str, ...]
    variants: tuple[_ExpectedVariant, ...]


@dataclass(frozen=True)
class FamilyPrediction:
    """One model result with its response state preserved for scoring."""

    answer: bool | None
    status: PredictionStatus = "ok"

    def __post_init__(self) -> None:
        if self.status == "ok" and not isinstance(self.answer, bool):
            raise ValueError("an ok prediction must contain a Boolean answer")
        if self.status != "ok" and self.answer is not None:
            raise ValueError("non-ok predictions must not contain a normalized answer")


def _expected_by_state(family: _ScorableFamily) -> dict[tuple[bool, ...], bool]:
    expected = {variant.state: variant.expected_answer for variant in family.variants}
    variable_count = len(family.variable_edge_ids)
    complete_states = set(product((False, True), repeat=variable_count))
    if len(expected) != len(family.variants) or set(expected) != complete_states:
        raise ValueError(
            "behavioral scoring requires one oracle answer for every feasible binary state"
        )
    return expected


def heuristic_baselines(family: _ScorableFamily) -> dict[str, dict[str, object]]:
    """Score simple state-only strategies against the family oracle mapping."""
    expected = _expected_by_state(family)
    states = tuple(expected)
    variable_count = len(family.variable_edge_ids)
    positive_count = sum(expected.values())
    majority_answer = positive_count > len(states) - positive_count
    strategies: dict[str, dict[tuple[bool, ...], bool]] = {
        "always_false": {state: False for state in states},
        "always_true": {state: True for state in states},
        "majority_answer": {state: majority_answer for state in states},
    }
    for variable_index in range(variable_count):
        name = (
            family.variable_names[variable_index]
            if family.variable_names
            else chr(65 + variable_index)
        )
        strategies[f"inspect_{name}_only"] = {state: state[variable_index] for state in states}
    for threshold in range(1, variable_count + 1):
        strategies[f"forward_count_at_least_{threshold}"] = {
            state: sum(state) >= threshold for state in states
        }
    scores: dict[str, dict[str, object]] = {}
    for name, predictions in strategies.items():
        correct = sum(predictions[state] is expected[state] for state in states)
        scores[name] = {
            "correct": correct,
            "total": len(states),
            "accuracy": correct / len(states),
        }
    return scores


def score_intervention_family(
    family: _ScorableFamily,
    predictions: Mapping[tuple[bool, ...], FamilyPrediction],
) -> dict[str, object]:
    """Score item results and matched intervention behavior for one family.

    Missing states are retained as ``not_run`` and count as unsuccessful for
    assigned-item and complete-family metrics. Pair members are not treated as
    independent samples; this function reports descriptive counts only.
    """
    expected = _expected_by_state(family)
    states = tuple(expected)
    variable_count = len(family.variable_edge_ids)
    normalized: dict[tuple[bool, ...], FamilyPrediction] = {}
    for state in states:
        normalized[state] = predictions.get(state, FamilyPrediction(None, "not_run"))
    extra_states = set(predictions) - set(expected)
    if extra_states:
        raise ValueError(
            f"predictions include undeclared intervention states: {sorted(extra_states)}"
        )

    is_correct = {
        state: normalized[state].status == "ok" and normalized[state].answer is expected[state]
        for state in states
    }
    answered = [item for item in normalized.values() if item.status == "ok"]
    correct_count = sum(is_correct.values())
    all_answers_correct = len(answered) == len(states) and correct_count == len(states)
    status_counts = {
        status: sum(item.status == status for item in normalized.values())
        for status in ("ok", "abstain", "invalid_response", "request_error", "not_run")
    }

    comparisons: list[dict[str, object]] = []
    variable_metrics: dict[str, dict[str, int | float | None]] = {}
    for variable_index in range(variable_count):
        variable_name = (
            family.variable_names[variable_index]
            if family.variable_names
            else chr(65 + variable_index)
        )
        pivotal_total = pivotal_success = 0
        invariant_total = invariant_both_correct = invariant_consistent = 0
        for low_state in states:
            if low_state[variable_index]:
                continue
            high = list(low_state)
            high[variable_index] = True
            high_state = tuple(high)
            answer_changed = expected[low_state] != expected[high_state]
            low_prediction = normalized[low_state]
            high_prediction = normalized[high_state]
            both_correct = is_correct[low_state] and is_correct[high_state]
            raw_consistent = (
                low_prediction.status == "ok"
                and high_prediction.status == "ok"
                and low_prediction.answer == high_prediction.answer
            )
            comparisons.append(
                {
                    "variable": variable_name,
                    "context": {
                        (family.variable_names[i] if family.variable_names else chr(65 + i)): value
                        for i, value in enumerate(low_state)
                        if i != variable_index
                    },
                    "expected_relation": "change" if answer_changed else "preserve",
                    "expected_answers": [expected[low_state], expected[high_state]],
                    "predicted_answers": [low_prediction.answer, high_prediction.answer],
                    "prediction_statuses": [low_prediction.status, high_prediction.status],
                    "both_correct": both_correct,
                    "raw_consistent": raw_consistent,
                }
            )
            if answer_changed:
                pivotal_total += 1
                pivotal_success += int(both_correct)
            else:
                invariant_total += 1
                invariant_both_correct += int(both_correct)
                invariant_consistent += int(raw_consistent)
        variable_metrics[variable_name] = {
            "pivotal_contexts": pivotal_total,
            "pivotal_both_correct": pivotal_success,
            "pivotal_accuracy": pivotal_success / pivotal_total if pivotal_total else None,
            "answer_preserving_contexts": invariant_total,
            "answer_preserving_both_correct": invariant_both_correct,
            "answer_preserving_strict_accuracy": (
                invariant_both_correct / invariant_total if invariant_total else None
            ),
            "answer_preserving_raw_consistent": invariant_consistent,
            "answer_preserving_consistency": (
                invariant_consistent / invariant_total if invariant_total else None
            ),
        }

    predicted_vector = [normalized[state].answer for state in states]
    predicted_pattern_complete = all(normalized[state].status == "ok" for state in states)
    pattern_hamming_distance = (
        sum(normalized[state].answer is not expected[state] for state in states)
        if predicted_pattern_complete
        else None
    )
    baselines = heuristic_baselines(family)
    if predicted_pattern_complete:
        closest_baselines = sorted(
            (
                {
                    "strategy": name,
                    "hamming_distance": sum(
                        normalized[state].answer is not answer
                        for state, answer in zip(
                            states, _baseline_vector(name, family), strict=True
                        )
                    ),
                }
                for name in baselines
            ),
            key=lambda item: (item["hamming_distance"], item["strategy"]),
        )
    else:
        closest_baselines = []

    return {
        "assigned_items": len(states),
        "correct_items": correct_count,
        "assigned_item_accuracy": correct_count / len(states),
        "answered_items": len(answered),
        "answered_accuracy": correct_count / len(answered) if answered else None,
        "complete_family_correct": all_answers_correct,
        "complete_family_accuracy": float(all_answers_correct),
        "status_counts": status_counts,
        "oracle_answer_vector": [expected[state] for state in states],
        "predicted_answer_vector": predicted_vector,
        "prediction_pattern_complete": predicted_pattern_complete,
        "dependency_pattern_exact": predicted_pattern_complete and pattern_hamming_distance == 0,
        "dependency_pattern_hamming_distance": pattern_hamming_distance,
        "variable_sensitivity": variable_metrics,
        "matched_comparisons": comparisons,
        "heuristic_baselines": baselines,
        "closest_heuristics": closest_baselines,
    }


def _baseline_vector(name: str, family: _ScorableFamily) -> tuple[bool, ...]:
    """Return a baseline's predictions in the family's declared state order."""
    variable_count = len(family.variable_edge_ids)
    expected = _expected_by_state(family)
    states = tuple(expected)
    if name in {"always_false", "majority_answer"}:
        if name == "majority_answer":
            positive_count = sum(expected.values())
            majority_answer = positive_count > len(states) - positive_count
            return tuple(majority_answer for _ in states)
        return tuple(False for _ in states)
    if name == "always_true":
        return tuple(True for _ in states)
    if name.startswith("inspect_") and name.endswith("_only"):
        variable_name = name.removeprefix("inspect_").removesuffix("_only")
        index = (
            family.variable_names.index(variable_name)
            if family.variable_names
            else ord(variable_name) - 65
        )
        return tuple(state[index] for state in states)
    if name.startswith("forward_count_at_least_"):
        threshold = int(name.rsplit("_", maxsplit=1)[1])
        if not 1 <= threshold <= variable_count:
            raise ValueError(f"invalid direction-count heuristic {name}")
        return tuple(sum(state) >= threshold for state in states)
    raise ValueError(f"unknown heuristic baseline {name}")


def score_exported_family_predictions(
    owner_key_path: Path,
    prediction_records: Iterable[Mapping[str, object]],
    *,
    input_condition: str,
) -> dict[str, object]:
    """Score normalized responses from a frozen package using its separate owner key.

    Prediction records have ``request_id``, ``status`` and, only for status ``ok``,
    ``answer``. Missing IDs remain ``not_run``. The owner key must never be exported to a
    model-facing runtime.
    """
    owner_key = json.loads(owner_key_path.read_text(encoding="utf-8"))
    keyed = [
        record for record in owner_key["packages"] if record["input_condition"] == input_condition
    ]
    if not keyed:
        raise ValueError(f"owner key has no records for condition {input_condition!r}")
    id_to_key = {str(record["request_id"]): record for record in keyed}
    if len(id_to_key) != len(keyed):
        raise ValueError("owner key contains duplicate request IDs for the selected condition")

    parsed: dict[str, FamilyPrediction] = {}
    valid_statuses = {"ok", "abstain", "invalid_response", "request_error"}
    for record in prediction_records:
        request_id = record.get("request_id")
        if not isinstance(request_id, str) or request_id not in id_to_key:
            raise ValueError(f"prediction has unknown request ID: {request_id!r}")
        if request_id in parsed:
            raise ValueError(f"duplicate prediction for request ID {request_id!r}")
        status = record.get("status")
        if not isinstance(status, str) or status not in valid_statuses:
            raise ValueError(f"unsupported prediction status for {request_id}: {status!r}")
        answer = record.get("answer") if status == "ok" else None
        if status == "ok" and not isinstance(answer, bool):
            raise ValueError(f"ok prediction for {request_id} must contain a Boolean answer")
        parsed[request_id] = FamilyPrediction(answer, status)  # type: ignore[arg-type]

    grouped: dict[str, list[Mapping[str, object]]] = {}
    for key_record in keyed:
        grouped.setdefault(str(key_record["family_id"]), []).append(key_record)
    family_reports: dict[str, dict[str, object]] = {}
    total_items = total_correct = 0
    for family_id, family_rows in sorted(grouped.items()):
        first_state = family_rows[0]["state"]
        if not isinstance(first_state, Mapping):
            raise ValueError(f"missing state mapping in family {family_id}")
        variable_names = tuple(str(name) for name in first_state)
        states: dict[tuple[bool, ...], bool] = {}
        family_predictions: dict[tuple[bool, ...], FamilyPrediction] = {}
        for key_record in family_rows:
            raw_state = key_record["state"]
            if not isinstance(raw_state, dict) or tuple(raw_state) != variable_names:
                raise ValueError(f"inconsistent state schema in family {family_id}")
            state = tuple(raw_state[name] for name in variable_names)
            if any(not isinstance(value, bool) for value in state):
                raise ValueError(f"non-Boolean intervention state in family {family_id}")
            state = tuple(bool(value) for value in state)
            if state in states:
                raise ValueError(f"duplicate state {state} in family {family_id}")
            answer = key_record["answer"]
            if not isinstance(answer, bool):
                raise ValueError(f"non-Boolean reference answer in family {family_id}")
            states[state] = answer
            family_predictions[state] = parsed.get(
                str(key_record["request_id"]), FamilyPrediction(None, "not_run")
            )
        expected_family = _ExpectedFamily(
            variable_edge_ids=tuple(f"variable_{name}" for name in variable_names),
            variable_names=variable_names,
            variants=tuple(
                _ExpectedVariant(state=state, expected_answer=answer)
                for state, answer in states.items()
            ),
        )
        family_report = score_intervention_family(expected_family, family_predictions)
        family_reports[family_id] = family_report
        total_items += cast(int, family_report["assigned_items"])
        total_correct += cast(int, family_report["correct_items"])
    return {
        "input_condition": input_condition,
        "family_count": len(family_reports),
        "assigned_items": total_items,
        "correct_items": total_correct,
        "assigned_item_accuracy": total_correct / total_items if total_items else None,
        "family_reports": family_reports,
        "prediction_record_count": len(parsed),
        "unanswered_records": total_items - len(parsed),
    }
