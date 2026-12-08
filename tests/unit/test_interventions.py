"""Graph-certified truth-table intervention-family tests."""

from __future__ import annotations

import pytest

from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
    make_reachability_intervention_family,
)
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.validate import validate_graph


def test_reachability_intervention_family_is_complete_and_graph_valid() -> None:
    family = make_reachability_intervention_family(23)

    assert family.expression == "A AND (B OR C)"
    assert family.variable_edge_ids == ("L002", "L004", "L008")
    assert family.answer_vector() == (False, False, False, False, False, True, True, True)
    dependency = family.dependency_certificate()
    assert dependency["pivotal_contexts"] == {
        "A": [{"B": False, "C": True}, {"B": True, "C": False}, {"B": True, "C": True}],
        "B": [{"A": True, "C": False}],
        "C": [{"A": True, "B": False}],
    }
    assert dependency["minimal_changes_from_all_false_to_true"] == [["A", "B"], ["A", "C"]]
    assert dependency["minimal_changes_from_all_true_to_false"] == [["A"], ["B", "C"]]
    assert len({variant.graph_hash for variant in family.variants}) == 8
    assert len({variant.question.prompt for variant in family.variants}) == 1

    baseline = family.variants[-1].graph
    for variant in family.variants:
        assert validate_graph(variant.graph).ok
        assert (
            evaluate_oracle(
                variant.graph, variant.question.program, variant.question.arguments
            ).answer
            is variant.expected_answer
        )
        assert tuple(component.id for component in variant.graph.components) == tuple(
            component.id for component in baseline.components
        )
        assert tuple(junction.id for junction in variant.graph.junctions) == tuple(
            junction.id for junction in baseline.junctions
        )
        assert tuple(edge.id for edge in variant.graph.connections) == tuple(
            edge.id for edge in baseline.connections
        )
        for enabled, edge_id in zip(variant.state, family.variable_edge_ids, strict=True):
            base_edge = baseline.connection_map()[edge_id]
            variant_edge = variant.graph.connection_map()[edge_id]
            expected_source = base_edge.source if enabled else base_edge.target
            expected_target = base_edge.target if enabled else base_edge.source
            assert variant_edge.source == expected_source
            assert variant_edge.target == expected_target


def test_reachability_intervention_family_replays_from_seed() -> None:
    first = make_reachability_intervention_family(81)
    replay = make_reachability_intervention_family(81)
    different = make_reachability_intervention_family(82)
    assert [item.graph_hash for item in first.variants] == [
        item.graph_hash for item in replay.variants
    ]
    assert first.answer_vector() == replay.answer_vector() == different.answer_vector()
    assert first.variants[0].graph_hash != different.variants[0].graph_hash


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        (AllOf((VariableGate("A"), VariableGate("B"))), (False, False, False, True)),
        (AnyOf((VariableGate("A"), VariableGate("B"))), (False, True, True, True)),
        (
            AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C"))))),
            (False, False, False, False, False, True, True, True),
        ),
        (
            AnyOf((VariableGate("A"), AllOf((VariableGate("B"), VariableGate("C"))))),
            (False, False, False, True, True, True, True, True),
        ),
        (
            AllOf(
                (
                    AnyOf((VariableGate("A"), VariableGate("B"))),
                    AnyOf((VariableGate("C"), VariableGate("D"))),
                )
            ),
            (False,) * 5 + (True,) * 3 + (False,) + (True,) * 3 + (False,) + (True,) * 3,
        ),
    ],
)
def test_compositional_dependency_families_match_graph_oracle(
    expression: AllOf | AnyOf, expected: tuple[bool, ...]
) -> None:
    family = make_dependency_intervention_family(expression, seed=17)

    assert family.answer_vector() == expected
    assert len(family.variants) == len(expected)
    assert len(family.variable_edge_ids) in {2, 3, 4}
    assert family.dependency_certificate()["pivotal_contexts"]
    for variant in family.variants:
        assert validate_graph(variant.graph).ok
        assert (
            evaluate_oracle(
                variant.graph, variant.question.program, variant.question.arguments
            ).answer
            is variant.expected_answer
        )


def test_dependency_family_seed_varies_equipment_composition_deterministically() -> None:
    expression = AllOf((VariableGate("A"), VariableGate("B"), VariableGate("C")))
    first = make_dependency_intervention_family(expression, seed=11)
    replay = make_dependency_intervention_family(expression, seed=11)
    other = make_dependency_intervention_family(expression, seed=12)

    assert [v.graph_hash for v in first.variants] == [v.graph_hash for v in replay.variants]
    assert first.answer_vector() == replay.answer_vector() == other.answer_vector()
    assert first.variants[0].graph_hash != other.variants[0].graph_hash
    assert len(first.variants) == 8
    assert len(first.variants[0].graph.components) != len(other.variants[0].graph.components)


def test_dependency_family_rejects_duplicate_and_oversized_variable_sets() -> None:
    duplicate = AllOf((VariableGate("A"), VariableGate("A")))
    with pytest.raises(ValueError, match="exactly once"):
        make_dependency_intervention_family(duplicate, seed=1)

    six_variables = AllOf(tuple(VariableGate(chr(65 + index)) for index in range(7)))
    with pytest.raises(ValueError, match="between two and six"):
        make_dependency_intervention_family(six_variables, seed=1)


def test_dependency_family_supports_six_variables_and_preserves_declared_names() -> None:
    six_gates = AllOf(tuple(VariableGate(chr(65 + index)) for index in range(6)))
    family = make_dependency_intervention_family(six_gates, seed=101)
    assert len(family.variants) == 64
    assert family.variable_names == tuple("ABCDEF")
    assert family.answer_vector().count(True) == 1

    named = make_dependency_intervention_family(
        AllOf((VariableGate("B"), VariableGate("D"))), seed=102
    )
    assert named.variable_names == ("B", "D")
    assert set(named.dependency_certificate()["pivotal_contexts"]) == {"B", "D"}
