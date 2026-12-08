"""Balanced positive/negative witnesses for response-collapse diagnostics."""

from __future__ import annotations

import random

from pidfactory.domain.composition import (
    WitnessFirstSpec,
    synthesize_witness_first_process_network,
)
from pidfactory.domain.patterns import build_serial_chain
from pidfactory.domain.schema import EdgeKind
from pidfactory.oracle_registry import evaluate_oracle


def test_positive_witness_keeps_both_exclusions_and_required_component() -> None:
    graph = synthesize_witness_first_process_network(
        9203,
        WitnessFirstSpec(
            route_count=3,
            min_equipment_count=6,
            max_equipment_count=12,
            min_parallel_depth=2,
            max_parallel_depth=4,
            seed=203,
            target_answer=True,
        ),
    )
    contract = graph.metadata["witness_first_contract"]
    roles = contract["role_ids"]
    source = next(item.id for item in graph.components if item.tag.startswith("IN-"))
    target = next(item.id for item in graph.components if item.tag.startswith("OUT-"))
    result = evaluate_oracle(
        graph,
        "multi_constraint_route_exists",
        {
            "source_id": source,
            "target_id": target,
            "required_ids": [roles["witness_required"]],
            "excluded_ids": [roles["witness_exclusion_x"], roles["witness_exclusion_y"]],
        },
    )
    assert contract["target_answer"] is True
    assert contract["achieved_route_count"] == 3
    assert contract["achieved_parallel_depth"] >= 2
    assert result.answer is True


def test_arrow_direction_oracle_distinguishes_order_on_same_pipe() -> None:
    graph = build_serial_chain(4721, random.Random(71), route_length_edges=2)
    edge = next(item for item in graph.connections if item.kind is EdgeKind.PROCESS_PIPE)
    source = graph.endpoint_owner_id(edge.source)
    target = graph.endpoint_owner_id(edge.target)
    forward = evaluate_oracle(
        graph, "process_arrow_points_from_to", {"source_id": source, "target_id": target}
    )
    reverse = evaluate_oracle(
        graph, "process_arrow_points_from_to", {"source_id": target, "target_id": source}
    )
    assert forward.answer is True
    assert reverse.answer is False
    assert forward.edge_ids == reverse.edge_ids == (edge.id,)
