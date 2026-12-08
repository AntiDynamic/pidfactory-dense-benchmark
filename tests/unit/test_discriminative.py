"""Executable alternative-strategy and discriminative selection tests."""

from __future__ import annotations

import random

from pidfactory.discriminative import (
    HYPOTHESIS_REGISTRY,
    DiagnosticTask,
    Hypothesis,
    predict,
    select_discriminative_suite,
)
from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
)
from pidfactory.domain.patterns import build_crossing, build_measurement_control


def _direction_tasks() -> list[DiagnosticTask]:
    family = make_dependency_intervention_family(
        AllOf(
            (
                VariableGate("A"),
                AnyOf((VariableGate("B"), VariableGate("C"))),
            )
        ),
        seed=918,
    )
    return [
        DiagnosticTask(
            task_id=f"candidate-{index:02d}",
            graph=variant.graph,
            program=variant.question.program,
            arguments=variant.question.arguments,
        )
        for index, variant in enumerate(family.variants)
    ]


def test_competing_route_solvers_make_distinct_graph_derived_predictions() -> None:
    tasks = _direction_tasks()
    false_case = next(task for task in tasks if task.correct_answer is False)
    true_case = next(task for task in tasks if task.correct_answer is True)

    correct = predict(false_case, Hypothesis.CORRECT)
    direction_blind = predict(false_case, Hypothesis.DIRECTION_BLIND)
    reverse = predict(true_case, Hypothesis.REVERSE_DIRECTION)

    assert correct.applicable and correct.answer is False
    assert direction_blind.applicable and direction_blind.answer is True
    assert reverse.applicable and reverse.answer is False


def test_non_route_operations_are_explicitly_not_applicable() -> None:
    task = next(task for task in _direction_tasks())
    count_task = DiagnosticTask(
        task_id="count",
        graph=task.graph,
        program="count_components",
        arguments={"component_type": "pump"},
    )
    prediction = predict(count_task, Hypothesis.DIRECTION_BLIND)
    assert not prediction.applicable
    assert prediction.answer is None
    assert set(HYPOTHESIS_REGISTRY) == set(Hypothesis)


def test_crossing_confusion_solver_adds_only_a_declared_crossing_shortcut() -> None:
    graph = build_crossing(812, random.Random(0))
    source = next(item.id for item in graph.components if item.tag == "IN-812")
    target = next(item.id for item in graph.components if item.tag == "OUT-824")
    task = DiagnosticTask(
        "unconnected-crossing",
        graph,
        "reachable_process",
        {"source_id": source, "target_id": target},
    )

    correct = predict(task, Hypothesis.CORRECT)
    crossing_confusion = predict(task, Hypothesis.CROSSING_AS_JUNCTION)

    assert correct.applicable and correct.answer is False
    assert crossing_confusion.applicable and crossing_confusion.answer is True


def test_edge_type_blind_solver_follows_signal_then_process_connections() -> None:
    graph = build_measurement_control(900, random.Random(0))
    source = next(item.id for item in graph.components if item.tag == "PIC-905")
    target = next(item.id for item in graph.components if item.tag == "OUT-903")
    task = DiagnosticTask(
        "signal-as-process",
        graph,
        "count_constrained_process_routes",
        {
            "source_id": source,
            "target_id": target,
            "required_ids": [],
            "excluded_ids": [],
        },
    )

    correct = predict(task, Hypothesis.CORRECT)
    edge_type_blind = predict(task, Hypothesis.EDGE_TYPE_BLIND)

    assert correct.applicable and correct.answer == 0
    assert edge_type_blind.applicable and edge_type_blind.answer == 1


def test_boolean_prior_is_not_compared_to_an_integer_answer() -> None:
    task = _direction_tasks()[0]
    count_task = DiagnosticTask(
        task_id="route-count",
        graph=task.graph,
        program="count_constrained_process_routes",
        arguments={
            "source_id": task.arguments["source_id"],
            "target_id": task.arguments["target_id"],
            "required_ids": [],
            "excluded_ids": [],
        },
    )
    prediction = predict(count_task, Hypothesis.ALWAYS_FALSE)
    assert not prediction.applicable
    assert prediction.answer is None


def test_greedy_suite_selection_is_reproducible_and_covers_declared_pairs() -> None:
    tasks = _direction_tasks()
    hypotheses = (
        Hypothesis.CORRECT,
        Hypothesis.DIRECTION_BLIND,
        Hypothesis.REVERSE_DIRECTION,
        Hypothesis.FIRST_ENUMERATED_ROUTE,
        Hypothesis.ALWAYS_TRUE,
        Hypothesis.ALWAYS_FALSE,
    )
    first = select_discriminative_suite(tasks, hypotheses=hypotheses, budget=4)
    second = select_discriminative_suite(tasks, hypotheses=hypotheses, budget=4)

    assert first.selected_task_ids == second.selected_task_ids
    assert first.covered_pairs == second.covered_pairs
    assert first.covered_pairs
    assert first.pair_coverage > 0
    assert len(first.selected_task_ids) <= 4


def test_selection_can_cap_contributions_from_one_graph_family() -> None:
    tasks = _direction_tasks()
    suite = select_discriminative_suite(
        tasks,
        hypotheses=(
            Hypothesis.CORRECT,
            Hypothesis.DIRECTION_BLIND,
            Hypothesis.ALWAYS_TRUE,
            Hypothesis.ALWAYS_FALSE,
        ),
        budget=4,
        max_per_graph_family=1,
    )
    assert len(suite.selected_task_ids) == 1


def test_selector_requires_reference_solver_and_unique_candidate_ids() -> None:
    task = _direction_tasks()[0]
    try:
        select_discriminative_suite([task], hypotheses=(Hypothesis.DIRECTION_BLIND,), budget=1)
    except ValueError as error:
        assert "correct semantic solver" in str(error)
    else:  # pragma: no cover - ensures fail-closed argument validation
        raise AssertionError("selector accepted a suite with no reference solver")

    try:
        select_discriminative_suite([task, task], hypotheses=(Hypothesis.CORRECT,), budget=1)
    except ValueError as error:
        assert "unique" in str(error)
    else:  # pragma: no cover - ensures fail-closed argument validation
        raise AssertionError("selector accepted duplicate task identifiers")
