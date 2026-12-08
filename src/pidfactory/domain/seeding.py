"""Deterministic per-stage random streams.

A single master seed is never shared directly between graph, layout, and question
sampling. Stage streams are derived from a stable digest so replay is independent
of Python's hash seed and of call order.
"""

from __future__ import annotations

import random

from pidfactory.canonical import canonical_json_bytes, sha256_hex


def stage_seed(master_seed: int, sample_index: int, stage: str) -> int:
    """Derive a 63-bit seed for one generation stage."""
    payload = canonical_json_bytes([master_seed, sample_index, stage])
    return int(sha256_hex(payload), 16) & ((1 << 63) - 1)


def stage_rng(master_seed: int, sample_index: int, stage: str) -> random.Random:
    """Return an isolated deterministic RNG for one generation stage."""
    return random.Random(stage_seed(master_seed, sample_index, stage))
