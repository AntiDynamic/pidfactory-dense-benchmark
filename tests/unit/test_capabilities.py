"""Tests for capability labels and diagnostic answer-class scheduling."""

from __future__ import annotations

from collections import Counter

from pidfactory.capabilities import capability_ids_for_task
from pidfactory.domain.schema import QuestionFamily
from pidfactory.tasks import _boolean_class_quota_allows, _next_boolean_target


def test_path_task_labels_are_capability_specific() -> None:
    labels = capability_ids_for_task(QuestionFamily.PATH, "reachable_process")
    assert labels == ("directional_reasoning",)


def test_shortest_path_task_adds_multi_hop_capability() -> None:
    labels = capability_ids_for_task(QuestionFamily.PATH, "shortest_process_route_length")
    assert labels == ("directional_reasoning", "multi_hop_connectivity")


def test_branch_degree_does_not_claim_crossing_or_compositional_capability() -> None:
    labels = capability_ids_for_task(QuestionFamily.BRANCH, "outgoing_process_degree")
    assert labels == ("branch_reasoning",)


def test_branch_route_comparison_has_compositional_label() -> None:
    labels = capability_ids_for_task(QuestionFamily.BRANCH, "compare_branch_route_lengths")
    assert labels == ("branch_reasoning", "compositional_logic")


def test_boolean_answer_quota_alternates_classes_per_family() -> None:
    counts = {"path": Counter({"true": 2, "false": 1})}
    assert _boolean_class_quota_allows(counts, "path", True) is False
    assert _boolean_class_quota_allows(counts, "path", False) is True
    assert _boolean_class_quota_allows(counts, "bypass", True) is True


def test_next_boolean_target_prefers_the_underrepresented_answer() -> None:
    counts = {"crossing": Counter({"true": 2, "false": 1})}
    assert _next_boolean_target(counts, "crossing") is False
    assert _next_boolean_target(counts, "direct") is None
