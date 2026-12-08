"""Unit tests for answer normalization, prompt construction and scoring states."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from tests.conftest import RenderedCase

from pidfactory.domain.schema import PatternId
from pidfactory.errors import ProviderError
from pidfactory.evaluate import (
    LiveProviderAdapter,
    MockAdapter,
    ProviderResponse,
    ScoreState,
    build_prompt,
    evaluate_tasks,
    score_response,
)
from pidfactory.oracle import (
    AnswerType,
    QuestionFamily,
    QuestionSpec,
    answer_matches,
    normalize_answer,
    question_spec_from_task,
)
from pidfactory.task_schema import build_task


def _task(case: RenderedCase) -> object:
    return build_task(
        graph=case.graph,
        spec=case.spec,
        geometry=case.artifacts.geometry,
        image_ref=f"diagrams/{case.graph.id}.png",
        svg_hash=case.artifacts.svg_hash,
        png_hash=case.artifacts.png_hash,
        seed=42,
        png_width=1600,
        png_height=1000,
    )


def test_answer_normalization_is_typed() -> None:
    assert normalize_answer(" YES ", AnswerType.BOOLEAN) is True
    assert normalize_answer("false", AnswerType.BOOLEAN) is False
    assert normalize_answer("007", AnswerType.INTEGER) == 7
    assert normalize_answer(True, AnswerType.INTEGER) is None
    assert normalize_answer("pt_101", AnswerType.TAG) == "PT-101"


def test_answer_matches_uses_all_declared_equivalents() -> None:
    spec = QuestionSpec(
        family=QuestionFamily.TAG,
        prompt="q",
        answer="PT-101",
        answer_type=AnswerType.TAG,
        accepted_answers=("PT-101", "PT_101"),
        solution="s",
        program="tag_of_process_predecessor",
    )
    assert answer_matches(spec, normalize_answer("pt_101", AnswerType.TAG))
    assert not answer_matches(spec, normalize_answer("PT-102", AnswerType.TAG))
    assert not answer_matches(spec, None)


def test_task_round_trips_executable_oracle(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    task = _task(case)
    restored = question_spec_from_task(task)
    assert restored.program == case.spec.program
    assert restored.answer == case.spec.answer
    assert restored.arguments == case.spec.arguments
    assert restored.component_ids == case.spec.component_ids


def test_prompt_never_carries_hidden_provenance(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.BYPASS, 42, 0)
    task = _task(case)
    prompt = build_prompt(task)
    assert task.task_id not in prompt
    assert "solution" not in prompt.lower()
    assert "oracle" not in prompt.lower()
    assert "reference answer" not in prompt.lower()


def test_scoring_separates_all_response_states(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    task = _task(case)
    correct = ProviderResponse("{}", task.answer, "ok", "mock")
    wrong = ProviderResponse("{}", "WRONG-ANSWER", "ok", "mock")
    abstain = ProviderResponse('{"answer": "ABSTAIN"}', None, "ok", "mock")
    invalid = ProviderResponse("not json", None, "ok", "mock")
    error = ProviderResponse('{"error": "timeout"}', None, "error", "mock")
    assert score_response(task, correct) is ScoreState.CORRECT
    assert score_response(task, wrong) is ScoreState.INCORRECT
    assert score_response(task, abstain) is ScoreState.ABSTAIN
    assert score_response(task, invalid) is ScoreState.INVALID_RESPONSE
    assert score_response(task, error) is ScoreState.REQUEST_ERROR


def test_mock_evaluation_writes_labeled_metrics_and_all_states(
    make_rendered_case: Callable[[PatternId, int, int], RenderedCase],
    tmp_path: Path,
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    task = _task(case)
    repeated_tasks = [
        task.model_copy(update={"task_id": f"{task.task_id}-{index}"}) for index in range(5)
    ]
    result = evaluate_tasks(
        repeated_tasks,
        out_dir=tmp_path / "eval",
        adapter=MockAdapter(),
        run_dir=tmp_path,
    )
    states = [record["state"] for record in result.records]
    assert states == [
        ScoreState.CORRECT.value,
        ScoreState.INCORRECT.value,
        ScoreState.ABSTAIN.value,
        ScoreState.INVALID_RESPONSE.value,
        ScoreState.REQUEST_ERROR.value,
    ]
    assert result.metrics["label"] == "MOCK"
    assert result.metrics["denominators"]["scored"] == 2
    assert result.metrics["denominators"]["excluded"] == 3
    assert result.metrics["real_models_evaluated"] == 0
    assert (tmp_path / "eval" / "metrics.csv").is_file()
    assert (tmp_path / "eval" / "failures.jsonl").is_file()


def test_live_provider_requires_all_permissions_and_positive_cap() -> None:
    with pytest.raises(ProviderError) as refused:
        LiveProviderAdapter(
            provider="demo", model="demo-1", allow_network=False, allow_spend=False, max_usd=0
        )
    assert refused.value.code == "live_provider_not_permitted"

    adapter = LiveProviderAdapter(
        provider="demo", model="demo-1", allow_network=True, allow_spend=True, max_usd=1.0
    )
    with pytest.raises(ProviderError) as unavailable:
        adapter.answer(object(), index=0)  # type: ignore[arg-type]
    assert unavailable.value.code == "live_provider_adapter_unavailable"
