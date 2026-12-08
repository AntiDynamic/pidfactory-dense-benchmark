"""M8/M9 offline guards: shortcut screening, structural difficulty and cost caps."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from tests.conftest import RenderedCase

from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.schema import PatternId
from pidfactory.errors import ProviderError
from pidfactory.evaluate import LiveProviderAdapter, MockAdapter, preflight_evaluation
from pidfactory.oracle import QuestionFamily, _difficulty, generate_question
from pidfactory.shortcuts import screen_shortcuts
from pidfactory.task_schema import BenchmarkTask, build_task


def _task(
    task_id: str,
    question: str,
    answer: bool | int | str,
    *,
    family: str = "count",
    visual: bool = True,
    graph_hash: str | None = None,
    pair_id: str | None = None,
    pair_type: str | None = None,
) -> BenchmarkTask:
    return BenchmarkTask(
        task_id=task_id,
        diagram_id="diagram-001",
        image_ref="diagrams/diagram-001.png",
        question=question,
        answer=answer,
        answer_type="integer" if isinstance(answer, int) else "string",
        accepted_answers=[answer],
        solution="",
        question_family=family,
        visual_evidence={"required_regions": [{"x": 0, "y": 0}]} if visual else {},
        provenance={"graph_hash": graph_hash or "abcdef1234567890"},
        pair_id=pair_id,
        pair_type=pair_type,
    )


def test_clean_tasks_pass_shortcut_screen() -> None:
    tasks = [
        _task("task-001", "How many pumps are shown?", 2),
        _task("task-002", "How many valves are shown?", 4),
    ]
    result = screen_shortcuts(tasks)
    assert result["ok"] is True
    assert result["tasks_screened"] == 2
    assert result["findings"] == []


def test_answer_token_in_question_is_flagged() -> None:
    tasks = [_task("task-001", "How many PUMP-7 units are shown?", "PUMP-7")]
    result = screen_shortcuts(tasks)
    assert result["ok"] is False
    assert "answer_in_question_text" in result["flags_by_code"]


def test_marker_wording_that_asserts_the_answer_is_flagged() -> None:
    task = _task(
        "task-marker",
        "Are the lines joined at the filled-dot junction J-7?",
        True,
        family="crossing",
    )
    result = screen_shortcuts([task])
    assert "question_states_marker_semantics" in result["flags_by_code"]


def test_identifier_leak_is_flagged() -> None:
    tasks = [
        _task(
            "task-001",
            "In task-001, how many valves are shown?",
            2,
            graph_hash="deadbeefcafebabe",
        )
    ]
    result = screen_shortcuts(tasks)
    assert "identifier_in_question_text" in result["flags_by_code"]


def test_missing_visual_evidence_declaration_is_flagged() -> None:
    tasks = [_task("task-001", "How many valves are shown?", 2, visual=False)]
    result = screen_shortcuts(tasks)
    assert "missing_visual_evidence_declaration" in result["flags_by_code"]


def test_marker_questions_declare_visual_regions(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.SPLIT_MERGE, seed=42, attempt=0)
    junction = case.graph.junctions[0]
    spec = case.spec.model_copy(
        update={
            "program": "marker_has_junction",
            "arguments": {"marker_id": junction.id},
            "prompt": "Do the process lines connect at marker J-1?",
        }
    )
    task = build_task(
        graph=case.graph,
        spec=spec,
        geometry=case.artifacts.geometry,
        image_ref="diagrams/marker.png",
        svg_hash=case.artifacts.svg_hash,
        png_hash=case.artifacts.png_hash,
        seed=42,
        png_width=1600,
        png_height=1000,
    )
    assert task.visual_evidence["image_regions"]
    assert task.visual_evidence["image_regions"][0]["owner_id"] == junction.id
    assert screen_shortcuts([task])["ok"] is True


def test_trivial_majority_baseline_is_flagged() -> None:
    tasks = [_task(f"task-{index:03d}", f"Question {index}?", 2) for index in range(5)]
    result = screen_shortcuts(tasks)
    assert result["majority_baseline"]["count"]["majority_fraction"] == 1.0
    assert "trivial_majority_answer" in result["flags_by_code"]


def test_identical_question_counterfactuals_bound_question_only_accuracy() -> None:
    tasks = [
        _task(
            "task-yes",
            "Can A reach C following the arrows?",
            True,
            family="reachability",
            pair_id="pair-1",
            pair_type="topology_counterfactual",
        ),
        _task(
            "task-no",
            "Can A reach C following the arrows?",
            False,
            family="reachability",
            pair_id="pair-1",
            pair_type="topology_counterfactual",
        ),
    ]
    result = screen_shortcuts(tasks)
    assert result["ok"] is True
    assert result["exact_question_only_baseline"]["accuracy_on_repeated_question_groups"] == 0.5
    assert result["exact_question_only_baseline"]["answer_conflict_groups"] == 1
    assert result["matched_family_contracts"][0]["identical_question"] is True


def test_counterfactual_question_change_is_flagged() -> None:
    tasks = [
        _task(
            "task-yes",
            "Can A reach C following the arrows?",
            True,
            family="reachability",
            pair_id="pair-1",
            pair_type="topology_counterfactual",
        ),
        _task(
            "task-no",
            "Can B reach C following the arrows?",
            False,
            family="reachability",
            pair_id="pair-1",
            pair_type="topology_counterfactual",
        ),
    ]
    result = screen_shortcuts(tasks)
    assert result["ok"] is False
    assert result["flags_by_code"]["matched_question_not_preserved"] == 1


def test_difficulty_uses_structure_not_layout() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    mirrored = graph.model_copy(update={"layout_key": "mirror"})
    base = _difficulty(graph)
    variant = _difficulty(mirrored)
    assert base == variant
    assert "structural_complexity" in base
    assert "layout_complexity" not in base
    spec = generate_question(graph, (QuestionFamily.DIRECT,), seed=42, sample_index=0)
    assert spec is not None
    assert "layout_complexity" not in spec.difficulty


def test_mock_preflight_is_free() -> None:
    tasks = [_task("task-001", "How many valves are shown?", 2)]
    result = preflight_evaluation(tasks, adapter=MockAdapter(), max_usd=0.0)
    assert result["ok"] is True
    assert result["label"] == "MOCK"
    assert result["worst_case_usd"] == 0.0


def test_live_preflight_refuses_before_any_request() -> None:
    tasks = [_task(f"task-{index:03d}", "How many valves are shown?", 2) for index in range(10)]
    adapter = LiveProviderAdapter(
        provider="example",
        model="example-model",
        allow_network=True,
        allow_spend=True,
        max_usd=0.01,
    )
    with pytest.raises(ProviderError) as excinfo:
        preflight_evaluation(tasks, adapter=adapter, max_usd=0.01)
    assert excinfo.value.code == "budget_preflight_failed"


def test_live_preflight_accepts_a_sufficient_cap() -> None:
    tasks = [_task("task-001", "How many valves are shown?", 2)]
    adapter = LiveProviderAdapter(
        provider="example",
        model="example-model",
        allow_network=True,
        allow_spend=True,
        max_usd=1.0,
    )
    result = preflight_evaluation(tasks, adapter=adapter, max_usd=1.0)
    assert result["ok"] is True
    assert result["label"] == "LIVE"
