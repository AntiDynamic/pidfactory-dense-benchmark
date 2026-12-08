"""Deterministic per-family quota scheduling for balanced benchmark runs.

The scheduler is deliberately a *preference*, never a hard constraint on the
oracle: a graph that cannot answer the currently under-filled family falls back
to the normal deterministic rotated family order. A bounded rejection streak
lets the generator keep trying other patterns so a deficit family gets another
chance without risking an unbounded attempt budget.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pidfactory.domain.schema import QuestionFamily

# Attempts themselves are bounded by ``max_attempts``; this inner streak only
# prevents a single unanswerable preferred family from consuming the whole
# budget. It must be large enough that a late deficit can still be filled.
MAX_QUOTA_MISS_STREAK = 40


def family_targets(count: int, families: tuple[QuestionFamily, ...]) -> dict[str, int]:
    """Return equal integer targets per family, keyed by ``family.value``.

    The targets always sum to ``count``; the first ``count % n`` families in
    canonical order receive the extra unit.
    """
    ordered = tuple(sorted(families, key=lambda item: item.value))
    if not ordered:
        return {}
    base, remainder = divmod(count, len(ordered))
    return {
        family.value: base + (1 if index < remainder else 0) for index, family in enumerate(ordered)
    }


def next_preferred_family(
    targets: Mapping[str, int],
    current: Mapping[str, int],
) -> str | None:
    """Pick the largest remaining deficit, or ``None`` when all quotas are met.

    Ties break on canonical family value so replay is stable across platforms.
    """
    deficits = {family: target - current.get(family, 0) for family, target in targets.items()}
    largest = max(deficits.values(), default=0)
    if largest <= 0:
        return None
    return min(family for family, deficit in deficits.items() if deficit == largest)


@dataclass
class FamilyQuotaState:
    """Mutable scheduling state held by one generation run."""

    targets: dict[str, int]
    miss_streak: int = 0

    def is_retryable_miss(
        self,
        produced: str,
        preferred: str | None,
        current: Mapping[str, int],
    ) -> bool:
        """Whether a produced off-quota family should be rejected and retried.

        A miss is retryable only while the preferred family still has a deficit
        *and* the produced family has already met its own target. This avoids
        throwing away useful coverage early in a run.
        """
        if not self.targets or preferred is None or self.miss_streak >= MAX_QUOTA_MISS_STREAK:
            return False
        preferred_deficit = self.targets.get(preferred, 0) - current.get(preferred, 0)
        produced_surplus = current.get(produced, 0) - self.targets.get(produced, 0)
        return preferred_deficit > 0 and produced != preferred and produced_surplus >= 0

    def record_miss(self) -> None:
        self.miss_streak += 1

    def record_acceptance(self) -> None:
        self.miss_streak = 0
