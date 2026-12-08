"""Negative fixtures for typed rewrite invariants."""

from __future__ import annotations

import random

import pytest

from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.patterns import BUILDERS
from pidfactory.domain.rewrites import OPERATORS
from pidfactory.domain.schema import ComponentType, PatternId
from pidfactory.validate import validate_graph


def test_tampered_port_occupancy_is_rejected() -> None:
    graph = BUILDERS[PatternId.TRANSFER](101, random.Random(0))
    assert validate_graph(graph).ok
    component = next(item for item in graph.components if item.type is ComponentType.VALVE)
    ports = tuple(
        port.model_copy(update={"occupancy": port.occupancy + 1})
        if port.id.endswith(".in")
        else port
        for port in component.ports
    )
    tampered = graph.model_copy(
        update={
            "components": tuple(
                item.model_copy(update={"ports": ports}) if item.id == component.id else item
                for item in graph.components
            )
        }
    )
    report = validate_graph(tampered)
    assert not report.ok
    assert "invalid_port_occupancy" in report.failed_codes()


def test_rewrite_rejects_when_preconditions_cannot_hold() -> None:
    graph = BUILDERS[PatternId.BYPASS](101, random.Random(0))
    for name in ("insert_valve_bypass", "insert_inline_isolation_valve"):
        outcome = OPERATORS[name](
            graph, rng=random.Random(1), seed=42, attempt_index=0, rewrite_index=0
        )
        assert outcome.graph is None
        assert outcome.record.status == "rejected"
        assert outcome.record.rejection_reason


def test_zero_rewrite_steps_keeps_seed_graph_exactly() -> None:
    composed = compose_graph_detailed(PatternId.TRANSFER, seed=42, attempt_index=0, rewrite_steps=0)
    assert composed.graph.id.startswith("transfer-")
    assert composed.rewrite_history == ()
    assert composed.graph.metadata.get("rewrite_history") == []


def test_config_rejects_unknown_operator() -> None:
    from pidfactory.config import load_config

    with pytest.raises(ValueError, match="unknown rewrite operators"):
        load_config(None, rewrite_operators=("insert_warp_drive",))


def test_config_rejects_invalid_step_bounds() -> None:
    from pidfactory.config import load_config

    with pytest.raises(ValueError, match="rewrite_steps_max"):
        load_config(None, rewrite_steps_min=3, rewrite_steps_max=1)
