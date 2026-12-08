"""Positive invariants for the bounded typed rewrite grammar."""

from __future__ import annotations

import random

from pidfactory.diversity import topology_classes
from pidfactory.domain.complexity import compute_complexity
from pidfactory.domain.grammar import choose_rewrite_steps, compose_graph_detailed
from pidfactory.domain.patterns import BUILDERS
from pidfactory.domain.rewrites import OPERATORS, apply_rewrites
from pidfactory.domain.schema import PatternId
from pidfactory.pairs import make_counterfactual_specs
from pidfactory.validate import validate_graph


def test_every_operator_has_a_legal_seed_host() -> None:
    """Each documented operator must be exercisable on at least one seed motif."""
    reached: set[str] = set()
    for builder in BUILDERS.values():
        graph = builder(101, random.Random(0))
        for name, operator in OPERATORS.items():
            outcome = operator(
                graph, rng=random.Random(1), seed=42, attempt_index=0, rewrite_index=0
            )
            if outcome.graph is not None:
                reached.add(name)
                report = validate_graph(outcome.graph)
                assert report.ok, report.failed_codes()
    # attach_control_loop is intentionally dependent: it completes a loop only
    # after a transmitter and a free control-valve input already exist.
    dependent = {"attach_control_loop"}
    assert reached == set(OPERATORS) - dependent, (
        f"unexercised seed operators: {sorted(set(OPERATORS) - dependent - reached)}"
    )
    composed = compose_graph_detailed(PatternId.TRANSFER, seed=42, attempt_index=0, rewrite_steps=3)
    assert "attach_control_loop" in composed.operator_counts()


def test_rewrite_history_records_hashes_and_checks() -> None:
    composed = compose_graph_detailed(PatternId.TRANSFER, seed=42, attempt_index=0, rewrite_steps=3)
    assert composed.rewrite_history
    for record in composed.rewrite_history:
        assert record.status == "accepted"
        assert len(record.source_graph_hash) == 64
        assert len(record.destination_graph_hash) == 64
        assert "port_occupancy_matches_connections" in record.postcondition_checks
        assert record.engineering_assumptions
        assert record.rule_profile == "educational_synthetic_v1"
    metadata_history = composed.graph.metadata["rewrite_history"]
    assert len(metadata_history) == len(composed.rewrite_history)


def test_rewrite_replay_is_deterministic() -> None:
    first = compose_graph_detailed(PatternId.TRANSFER, seed=7, attempt_index=3, rewrite_steps=3)
    second = compose_graph_detailed(PatternId.TRANSFER, seed=7, attempt_index=3, rewrite_steps=3)
    assert [record.model_dump() for record in first.rewrite_history] == [
        record.model_dump() for record in second.rewrite_history
    ]
    assert first.graph.canonical_dict() == second.graph.canonical_dict()


def test_rewrites_change_typed_topology() -> None:
    base = BUILDERS[PatternId.TRANSFER](101, random.Random(0))
    rewritten = apply_rewrites(
        base, seed=42, attempt_index=0, steps=3, operators=("insert_inline_isolation_valve",)
    ).graph
    assert topology_classes([base, rewritten]) == [[0], [1]]


def test_rewrite_depth_is_bounded_and_substream_isolated() -> None:
    assert choose_rewrite_steps(42, 0, 2, 2) == 2
    depths = {choose_rewrite_steps(42, index, 1, 3) for index in range(20)}
    assert depths <= {1, 2, 3}
    base = BUILDERS[PatternId.TRANSFER](101, random.Random(0))
    result = apply_rewrites(base, seed=42, attempt_index=0, steps=8, max_components=5)
    assert len(result.graph.components) <= 5


def test_unknown_operator_is_rejected() -> None:
    base = BUILDERS[PatternId.TRANSFER](101, random.Random(0))
    try:
        apply_rewrites(base, seed=42, attempt_index=0, steps=1, operators=("teleport_pump",))
    except ValueError as exc:
        assert "teleport_pump" in str(exc)
    else:  # pragma: no cover - failure path
        raise AssertionError("unknown rewrite operator was accepted")


def test_complexity_is_computed_from_final_graph() -> None:
    base = BUILDERS[PatternId.TRANSFER](101, random.Random(0))
    rewritten = apply_rewrites(
        base, seed=42, attempt_index=0, steps=3, operators=("insert_valve_bypass",)
    ).graph
    first = compute_complexity(base)
    second = compute_complexity(rewritten)
    assert second.junction_count > first.junction_count
    assert second.score > first.score
    assert second.band in {"easy", "moderate", "hard"}
    assert second.as_dict()["component_count"] == len(rewritten.components)


def test_operator_generated_bypass_can_produce_counterfactual() -> None:
    base = BUILDERS[PatternId.TRANSFER](101, random.Random(0))
    rewritten = apply_rewrites(
        base, seed=42, attempt_index=0, steps=1, operators=("insert_valve_bypass",)
    ).graph
    cf = make_counterfactual_specs(rewritten)
    assert cf is not None
    before_spec, after_spec, mutated, changed_edges = cf
    assert before_spec.answer is True
    assert after_spec.answer is False
    assert len(changed_edges) == 2
    assert len(mutated.components) < len(rewritten.components)
