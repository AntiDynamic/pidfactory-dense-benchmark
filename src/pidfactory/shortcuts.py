"""Deterministic no-image shortcut screening for saved benchmark tasks.

This is a *screening* layer: it finds obvious ways to answer without the image.
Passing it is necessary but not sufficient for a benchmark to require visual
reasoning. It never reads model outputs, images, or hidden oracle reasoning.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pidfactory.task_schema import BenchmarkTask

_IDENTIFIER_CODES = ("task_id", "diagram_id", "graph_hash", "image_ref")


@dataclass(frozen=True)
class ShortcutFinding:
    """One reproducible, task-level shortcut finding."""

    code: str
    task_id: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "task_id": self.task_id, "detail": self.detail}


def _answer_tokens(answer: bool | int | str) -> list[str]:
    if isinstance(answer, bool):
        return []
    text = str(answer).strip()
    if len(text) < 3 or text.upper() in {"NONE", "TRUE", "FALSE", "YES", "NO"}:
        return []
    return list(re.findall(r"[A-Za-z][A-Za-z0-9-]+|\d+", text))


def _answer_key(answer: bool | int | str) -> str:
    """Keep Boolean and integer answers distinct in shortcut reports."""
    return f"{type(answer).__name__}:{answer!r}"


def _normalized_question(question: str) -> str:
    return " ".join(question.casefold().split())


def screen_shortcuts(tasks: Sequence[BenchmarkTask]) -> dict[str, Any]:
    """Screen saved tasks for lexical leakage and trivial answer baselines."""
    findings: list[ShortcutFinding] = []
    grouped: dict[str, list[BenchmarkTask]] = defaultdict(list)
    question_groups: dict[str, list[BenchmarkTask]] = defaultdict(list)
    pair_groups: dict[tuple[str, str], list[BenchmarkTask]] = defaultdict(list)
    for task in tasks:
        grouped[task.question_family].append(task)
        question_groups[_normalized_question(task.question)].append(task)
        if task.pair_id is not None:
            pair_groups[(task.pair_id, task.pair_type or "unspecified")].append(task)
        question = task.question
        if re.search(
            r"\b(?:filled[ -]dot|explicit[ -]dot)\s+(?:junction|node)\b",
            question,
            flags=re.IGNORECASE,
        ) and re.search(r"\b(?:joined|connected|connect)\b", question, flags=re.IGNORECASE):
            findings.append(
                ShortcutFinding(
                    "question_states_marker_semantics",
                    task.task_id,
                    "question names a connected marker style while asking whether connection exists",
                )
            )
        for token in _answer_tokens(task.answer):
            if re.search(rf"(?<!\w){re.escape(token)}(?!\w)", question, flags=re.IGNORECASE):
                findings.append(
                    ShortcutFinding(
                        "answer_in_question_text",
                        task.task_id,
                        f"answer token '{token}' appears in the question text",
                    )
                )
                break
        for key in _IDENTIFIER_CODES:
            value = task.provenance.get(key) if key == "graph_hash" else getattr(task, key, None)
            if isinstance(value, str) and len(value) >= 8 and value in question:
                findings.append(
                    ShortcutFinding(
                        "identifier_in_question_text",
                        task.task_id,
                        f"{key} appears in the question text",
                    )
                )
                break
        if not task.visual_evidence.get("image_regions") and not task.visual_evidence.get(
            "required_regions"
        ):
            findings.append(
                ShortcutFinding(
                    "missing_visual_evidence_declaration",
                    task.task_id,
                    "task declares no image regions needed to answer",
                )
            )

    baseline: dict[str, dict[str, Any]] = {}
    for family, family_tasks in sorted(grouped.items()):
        counts = Counter(_answer_key(task.answer) for task in family_tasks)
        majority, hits = counts.most_common(1)[0] if counts else ("", 0)
        fraction = hits / len(family_tasks) if family_tasks else 0.0
        baseline[family] = {
            "tasks": len(family_tasks),
            "majority_answer": majority,
            "majority_hits": hits,
            "majority_fraction": round(fraction, 6),
            "trivial_baseline": len(family_tasks) >= 5 and fraction >= 0.9,
        }
        if baseline[family]["trivial_baseline"]:
            findings.append(
                ShortcutFinding(
                    "trivial_majority_answer",
                    family,
                    f"majority answer '{majority}' covers {fraction:.1%} of {family} tasks",
                )
            )

    repeated_question_hits = 0
    repeated_question_tasks = 0
    repeated_question_groups = 0
    conflicting_question_groups = 0
    for question_tasks in question_groups.values():
        if len(question_tasks) < 2:
            continue
        answers = Counter(_answer_key(task.answer) for task in question_tasks)
        _, hits = answers.most_common(1)[0]
        repeated_question_hits += hits
        repeated_question_tasks += len(question_tasks)
        repeated_question_groups += 1
        if len(answers) > 1:
            conflicting_question_groups += 1

    matched_families: list[dict[str, Any]] = []
    for (pair_id, pair_type), members in sorted(pair_groups.items()):
        if pair_type not in {"layout_invariant", "topology_counterfactual"}:
            continue
        same_question = len({_normalized_question(task.question) for task in members}) == 1
        answer_classes = {_answer_key(task.answer) for task in members}
        matched_families.append(
            {
                "pair_id": pair_id,
                "pair_type": pair_type,
                "variants": len(members),
                "identical_question": same_question,
                "answer_classes": sorted(answer_classes),
            }
        )
        if not same_question:
            findings.append(
                ShortcutFinding(
                    "matched_question_not_preserved",
                    pair_id,
                    f"{pair_type} family has {len({_normalized_question(task.question) for task in members})} distinct question strings",
                )
            )
        if pair_type == "layout_invariant" and len(answer_classes) > 1:
            findings.append(
                ShortcutFinding(
                    "layout_pair_answer_changed",
                    pair_id,
                    "layout-invariant variants have different reference answers",
                )
            )

    flags = Counter(item.code for item in findings)
    return {
        "schema_version": "2.0",
        "claim": "image-independent shortcut screen; passing does not prove visual necessity",
        "tasks_screened": len(tasks),
        "findings": [item.to_dict() for item in findings],
        "flags_by_code": dict(sorted(flags.items())),
        "majority_baseline": baseline,
        "exact_question_only_baseline": {
            "accuracy_on_repeated_question_groups": round(
                repeated_question_hits / repeated_question_tasks, 6
            )
            if repeated_question_tasks
            else None,
            "repeated_question_groups": repeated_question_groups,
            "tasks_in_repeated_question_groups": repeated_question_tasks,
            "coverage": round(repeated_question_tasks / len(tasks), 6) if tasks else 0.0,
            "unique_questions": len(question_groups),
            "answer_conflict_groups": conflicting_question_groups,
            "interpretation": (
                "Accuracy is only a resubstitution lookup score over repeated exact "
                "question strings; singleton strings are unscored. Distinct-answer "
                "groups are the direct test of deterministic question-only ambiguity. "
                "This is not a held-out classifier or a model result."
            ),
        },
        "matched_family_contracts": matched_families,
        "ok": not flags,
    }


__all__ = ["ShortcutFinding", "screen_shortcuts"]
