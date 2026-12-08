"""Score preserved model outputs for the frozen response-collapse package."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.run_response_collapse_colab import _semantic_answer, _strict_answer  # noqa: E402

INFRASTRUCTURE_STATUSES = {"request_error", "infrastructure_error", "runtime_error"}
ABSTENTION_RESPONSES = {
    "abstain",
    "cannot determine",
    "cannot be determined",
    "cannot answer",
    "unknown",
    "insufficient information",
    "i don't know",
}


def _response_classification(
    raw: dict[str, Any] | None,
    *,
    response_format: str,
    choice_map: dict[str, str] | None,
    strict_answer: bool | None,
    semantic_answer: bool | None,
    reference_answer: bool,
) -> str:
    if raw is None:
        return "missing_output"
    if raw.get("status") in INFRASTRUCTURE_STATUSES:
        return "infrastructure_failure"
    text = str(raw.get("raw_response", "")).strip()
    if strict_answer is not None:
        return (
            "strict_valid_correct"
            if strict_answer is reference_answer
            else "strict_valid_incorrect"
        )
    labels = {label.upper() for label in re.findall(r"\b(?:YES|NO|TRUE|FALSE)\b", text, re.I)}
    if {"YES", "NO"}.issubset(labels) or {"TRUE", "FALSE"}.issubset(labels):
        return "conflicting_response"
    if semantic_answer is not None:
        return (
            "semantically_recoverable_correct"
            if semantic_answer is reference_answer
            else "semantically_recoverable_incorrect"
        )
    if not text:
        return "missing_final_answer"
    if raw.get("generation_limit_reached") is True:
        return "missing_final_answer"
    if text.casefold() in ABSTENTION_RESPONSES:
        return "explicit_abstention"
    if response_format == "randomized_multiple_choice" and choice_map is not None:
        match = re.fullmatch(r"([AB])(?:[.):\s-]+(YES|NO))", text, flags=re.IGNORECASE)
        if match and choice_map.get(match.group(1).upper(), "").upper() != match.group(2).upper():
            return "conflicting_response"
    if raw.get("eos_observed") is True:
        return "missing_final_answer"
    return "unparseable_output"


def _termination_classification(raw: dict[str, Any] | None) -> str:
    if raw is None:
        return "not_run"
    if raw.get("status") in INFRASTRUCTURE_STATUSES:
        return "infrastructure_failure"
    if raw.get("generation_limit_reached") is True:
        return "confirmed_generation_budget_exhaustion"
    if raw.get("eos_observed") is True:
        return "eos_observed"
    return "termination_unconfirmed"


def score_run(
    requests_path: Path,
    raw_outputs_path: Path,
    owner_key_path: Path,
    metadata_path: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    requests = [json.loads(line) for line in requests_path.read_text().splitlines() if line.strip()]
    raw_outputs = [
        json.loads(line) for line in raw_outputs_path.read_text().splitlines() if line.strip()
    ]
    owner = json.loads(owner_key_path.read_text())
    expected = {row["request_id"]: row for row in requests}
    if len(expected) != len(requests):
        raise ValueError("duplicate request ID in frozen request subset")
    raw_by_id = {row["request_id"]: row for row in raw_outputs}
    if len(raw_by_id) != len(raw_outputs):
        raise ValueError("duplicate request ID in raw outputs")
    unexpected = set(raw_by_id) - set(expected)
    if unexpected:
        raise ValueError(f"raw outputs contain {len(unexpected)} unknown request IDs")
    for request_id, raw in raw_by_id.items():
        if raw.get("request_sha256") != expected[request_id].get("request_sha256"):
            raise ValueError(f"request fingerprint mismatch: {request_id}")
    answers = {row["request_id"]: row["answer"] for row in owner["request_answer_mappings"]}
    # Historical diagnostic owner keys use ``answers``; matched-v2 keys keep
    # answer-bearing task certificates under ``tasks``. Support both contracts
    # so the same scorer can audit an exact subset from either frozen version.
    task_answer_rows = owner.get("answers")
    if task_answer_rows is None:
        task_answer_rows = owner.get("tasks", [])
    task_answers = {row["task_id"]: row["answer"] for row in task_answer_rows}

    scored: list[dict[str, Any]] = []
    for request_id, request in expected.items():
        if request_id not in answers:
            raise ValueError(f"owner key missing request: {request_id}")
        raw = raw_by_id.get(request_id)
        row = dict(raw or {})
        row.update(
            {
                "request_id": request_id,
                "task_id": request["task_id"],
                "request_sha256": request["request_sha256"],
                "evidence_representation": request["evidence_representation"],
                "response_format": request["response_format"],
                "level": request["level"],
                "raw_response": str(raw.get("raw_response", "")) if raw else "",
                "runtime_status": raw.get("status", "missing") if raw else "missing",
                "status": "missing",
                "strict_answer": None,
                "semantic_answer": None,
                "reference_answer_local_score_only": answers[request_id],
            }
        )
        if raw is not None and raw.get("status") not in INFRASTRUCTURE_STATUSES:
            row["strict_answer"] = _strict_answer(
                row["raw_response"], request["response_format"], request.get("choice_map")
            )
            row["semantic_answer"] = _semantic_answer(
                row["raw_response"], request["response_format"], request.get("choice_map")
            )
            if row["runtime_status"] in {"request_error", "infrastructure_error"}:
                row["status"] = row["runtime_status"]
            elif row["strict_answer"] is not None:
                row["status"] = "ok"
            elif row["raw_response"]:
                row["status"] = "invalid_response"
            else:
                row["status"] = "abstention_or_empty"
        row["strict_correct_local_score_only"] = row["strict_answer"] is answers[request_id]
        row["semantic_correct_local_score_only"] = (
            row["semantic_answer"] is not None and row["semantic_answer"] is answers[request_id]
        )
        row["response_classification"] = _response_classification(
            raw,
            response_format=request["response_format"],
            choice_map=request.get("choice_map"),
            strict_answer=row["strict_answer"],
            semantic_answer=row["semantic_answer"],
            reference_answer=answers[request_id],
        )
        row["termination_classification"] = _termination_classification(raw)
        scored.append(row)

    representations = list(dict.fromkeys(row["evidence_representation"] for row in requests))
    levels = list(dict.fromkeys(row["level"] for row in requests))

    def metrics(group: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "semantic_correct": sum(row["semantic_correct_local_score_only"] for row in group),
            "semantic_answered": sum(row["semantic_answer"] is not None for row in group),
            "assigned": len(group),
            "semantic_accuracy": (
                sum(row["semantic_correct_local_score_only"] for row in group) / len(group)
                if group
                else None
            ),
            "strict_correct": sum(row["strict_correct_local_score_only"] for row in group),
            "strict_valid": sum(row["strict_answer"] is not None for row in group),
            "strict_accuracy": (
                sum(row["strict_correct_local_score_only"] for row in group) / len(group)
                if group
                else None
            ),
            "invalid_responses": sum(row["status"] == "invalid_response" for row in group),
            "runtime_errors": sum(
                row["response_classification"] == "infrastructure_failure" for row in group
            ),
            "adapter_parse_errors": sum(
                row["runtime_status"] == "response_parse_error" for row in group
            ),
            "semantic_response_distribution": dict(
                sorted(Counter(str(row["semantic_answer"]) for row in group).items())
            ),
            "response_classifications": dict(
                sorted(Counter(row["response_classification"] for row in group).items())
            ),
            "termination_classifications": dict(
                sorted(Counter(row["termination_classification"] for row in group).items())
            ),
        }

    response_formats = list(dict.fromkeys(row["response_format"] for row in requests))
    by_representation: dict[str, Any] = {}
    by_response_format: dict[str, Any] = {}
    by_representation_and_format: dict[str, Any] = {}
    by_level: dict[str, Any] = {}
    for representation in representations:
        group = [row for row in scored if row["evidence_representation"] == representation]
        by_representation[representation] = metrics(group)
        by_representation_and_format[representation] = {}
        for response_format in response_formats:
            matched = [row for row in group if row["response_format"] == response_format]
            by_representation_and_format[representation][response_format] = metrics(matched)
    for response_format in response_formats:
        by_response_format[response_format] = metrics(
            [row for row in scored if row["response_format"] == response_format]
        )
    for level in levels:
        by_level[level] = {}
        for representation in representations:
            group = [
                row
                for row in scored
                if row["level"] == level and row["evidence_representation"] == representation
            ]
            by_level[level][representation] = {
                "semantic_correct": sum(row["semantic_correct_local_score_only"] for row in group),
                "semantic_answered": sum(row["semantic_answer"] is not None for row in group),
                "assigned": len(group),
                "strict_correct": sum(row["strict_correct_local_score_only"] for row in group),
            }

    task_results = []
    for task_id in dict.fromkeys(row["task_id"] for row in requests):
        group = [row for row in scored if row["task_id"] == task_id]
        predictions = {
            f"{row['evidence_representation']}:{row['response_format']}": row["semantic_answer"]
            for row in group
        }
        expected_task_rows = [row for row in requests if row["task_id"] == task_id]
        question = expected_task_rows[0]["question"]
        image = next((row.get("image") for row in expected_task_rows if row.get("image")), None)
        task_results.append(
            {
                "task_id": task_id,
                "level": group[0]["level"],
                "question": question,
                "image": image,
                "reference_answer": task_answers[task_id],
                "semantic_predictions": predictions,
                "all_conditions_agree": (
                    len(predictions) == len(representations) * len(response_formats)
                    and all(value is not None for value in predictions.values())
                    and len(set(predictions.values())) == 1
                ),
                "all_representations_agree": (
                    all(
                        len([row for row in group if row["response_format"] == response_format])
                        == len(representations)
                        and len(
                            {
                                row["semantic_answer"]
                                for row in group
                                if row["response_format"] == response_format
                            }
                        )
                        and all(
                            row["semantic_answer"] is not None
                            for row in group
                            if row["response_format"] == response_format
                        )
                        and len(
                            {
                                row["semantic_answer"]
                                for row in group
                                if row["response_format"] == response_format
                            }
                        )
                        == 1
                        for response_format in response_formats
                    )
                ),
                "all_representations_correct": (
                    len(group) == len(representations) * len(response_formats)
                    and all(
                        row["semantic_answer"] is not None
                        and row["semantic_correct_local_score_only"]
                        for row in group
                    )
                ),
            }
        )

    summary: dict[str, Any] = {
        "request_count": len(requests),
        "raw_output_count": len(raw_outputs),
        "missing_count": len(requests) - len(raw_outputs),
        "unique_task_count": len(task_results),
        "levels": levels,
        "evidence_representations": representations,
        "response_formats": response_formats,
        "overall": {
            "semantic_correct": sum(row["semantic_correct_local_score_only"] for row in scored),
            "semantic_answered": sum(row["semantic_answer"] is not None for row in scored),
            "strict_correct": sum(row["strict_correct_local_score_only"] for row in scored),
            "strict_valid": sum(row["strict_answer"] is not None for row in scored),
            "semantic_response_distribution": dict(
                sorted(Counter(str(row["semantic_answer"]) for row in scored).items())
            ),
        },
        "status_counts": dict(Counter(row["status"] for row in scored)),
        "response_classification_counts": dict(
            sorted(Counter(row["response_classification"] for row in scored).items())
        ),
        "termination_classification_counts": dict(
            sorted(Counter(row["termination_classification"] for row in scored).items())
        ),
        "by_representation": by_representation,
        "by_response_format": by_response_format,
        "by_representation_and_response_format": by_representation_and_format,
        "by_level": by_level,
        "tasks_all_representations_agree": sum(
            row["all_representations_agree"] for row in task_results
        ),
        "tasks_all_conditions_agree": sum(row["all_conditions_agree"] for row in task_results),
        "tasks_all_representations_correct": sum(
            row["all_representations_correct"] for row in task_results
        ),
        "task_results": task_results,
        "failure_cases": [
            {
                **task,
                "incorrect_representations": [
                    representation
                    for representation, prediction in task["semantic_predictions"].items()
                    if prediction is not task["reference_answer"]
                ],
            }
            for task in task_results
            if not task["all_representations_correct"]
        ],
        "scoring_contract": "strict response parser plus separately labeled explicit semantic normalization",
    }
    if metadata_path is not None:
        summary["inference_metadata"] = json.loads(metadata_path.read_text())
    return scored, summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=Path, required=True)
    parser.add_argument("--raw-outputs", type=Path, required=True)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scored, summary = score_run(args.requests, args.raw_outputs, args.owner_key, args.metadata)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "predictions.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in scored)
    )
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    import matplotlib.pyplot as plt

    conditions = [
        (representation, response_format)
        for representation in summary["evidence_representations"]
        for response_format in summary["response_formats"]
        if summary["by_representation_and_response_format"][representation][response_format][
            "assigned"
        ]
    ]
    labels = [
        f"{representation}\n{response_format}" for representation, response_format in conditions
    ]
    strict_values = [
        summary["by_representation_and_response_format"][representation][response_format][
            "strict_accuracy"
        ]
        for representation, response_format in conditions
    ]
    semantic_values = [
        summary["by_representation_and_response_format"][representation][response_format][
            "semantic_accuracy"
        ]
        for representation, response_format in conditions
    ]
    positions = list(range(len(conditions)))
    figure, axis = plt.subplots(figsize=(11, max(5.5, len(conditions) * 0.8)))
    axis.barh([p + 0.18 for p in positions], strict_values, height=0.34, label="Strict")
    axis.barh([p - 0.18 for p in positions], semantic_values, height=0.34, label="Semantic")
    axis.set_yticks(positions, labels=labels)
    axis.set_xlim(0, 1)
    axis.set_xlabel("Accuracy (assigned requests)")
    axis.set_title(f"Qwen3-VL-2B response-collapse probe (n={len(scored)})")
    axis.grid(axis="x", alpha=0.2)
    axis.legend(loc="lower right")
    figure.tight_layout()
    figure.savefig(args.out / "comparison.png", dpi=160)
    svg_path = args.out / "comparison.svg"
    figure.savefig(svg_path)
    plt.close(figure)
    svg_path.write_text(
        "\n".join(line.rstrip() for line in svg_path.read_text().splitlines()) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary["overall"], sort_keys=True))


if __name__ == "__main__":
    main()
