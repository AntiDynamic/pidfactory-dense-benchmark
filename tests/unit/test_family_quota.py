"""Deterministic per-family quota scheduling tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pidfactory.config import load_config
from pidfactory.domain.family_quota import (
    MAX_QUOTA_MISS_STREAK,
    FamilyQuotaState,
    family_targets,
    next_preferred_family,
)
from pidfactory.domain.schema import QuestionFamily
from pidfactory.shortcuts import screen_shortcuts
from pidfactory.tasks import load_pair_tasks, load_tasks


def test_targets_are_equal_integer_shares_summing_to_count() -> None:
    families = tuple(QuestionFamily)
    targets = family_targets(30, families)
    assert sum(targets.values()) == 30
    assert set(targets.values()) == {3, 4}
    assert len(targets) == len(families)
    assert family_targets(9, families) == {family.value: 1 for family in families}
    small = family_targets(2, families)
    assert {key for key, value in small.items() if value == 1} == {
        QuestionFamily.BRANCH.value,
        QuestionFamily.BYPASS.value,
    }
    assert sum(small.values()) == 2


def test_preferred_family_tracks_largest_deficit_with_stable_ties() -> None:
    targets = family_targets(9, tuple(QuestionFamily))
    assert next_preferred_family(targets, {}) == QuestionFamily.BRANCH.value
    counts = {family.value: 1 for family in QuestionFamily}
    counts[QuestionFamily.COUNT.value] = 0
    assert next_preferred_family(targets, counts) == QuestionFamily.COUNT.value
    assert next_preferred_family(targets, counts | {QuestionFamily.COUNT.value: 1}) is None


def test_retryable_miss_is_bounded_and_only_rejects_surplus_families() -> None:
    state = FamilyQuotaState({"A": 2, "B": 2})
    assert state.is_retryable_miss("A", "B", {"A": 2, "B": 1})
    assert not state.is_retryable_miss("B", "B", {"A": 2, "B": 1})
    assert not state.is_retryable_miss("A", "B", {"A": 1, "B": 1})
    for _ in range(MAX_QUOTA_MISS_STREAK):
        state.record_miss()
    assert not state.is_retryable_miss("A", "B", {"A": 3, "B": 1})
    state.record_acceptance()
    assert state.is_retryable_miss("A", "B", {"A": 3, "B": 1})


@pytest.mark.integration
def test_balanced_generation_meets_every_family_target(tmp_path: Path, cached_generate_run) -> None:
    out = tmp_path / "balanced"
    config = load_config(
        seed=42,
        count=18,
        max_attempts=120,
        balance_families=True,
        output_dir=str(out),
    )
    result = cached_generate_run(config, out)
    quota = result.manifest["family_quota"]
    assert quota["enabled"] is True
    assert quota["families_met"] == len(QuestionFamily)
    assert quota["achieved"] == quota["targets"]
    assert sum(quota["achieved"].values()) == 18
    saved = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert saved["family_quota"] == quota
    screen = screen_shortcuts([*load_tasks(out), *load_pair_tasks(out)])
    assert screen["ok"], screen["findings"]


@pytest.mark.integration
def test_unbalanced_generation_keeps_empty_quota_state(tmp_path: Path, cached_generate_run) -> None:
    out = tmp_path / "unbalanced"
    config = load_config(seed=42, count=4, output_dir=str(out))
    result = cached_generate_run(config, out)
    assert result.manifest["family_quota"]["enabled"] is False
    assert result.manifest["family_quota"]["targets"] == {}
