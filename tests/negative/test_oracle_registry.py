"""Fail-closed oracle registry tests: every family recomputes; tampering fails."""

from __future__ import annotations

import pytest

from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.schema import PatternId, QuestionFamily
from pidfactory.domain.seeding import stage_rng
from pidfactory.oracle import (
    AnswerType,
    QuestionSpec,
    make_branch,
    make_control,
    make_crossing,
    make_instrument,
    make_tag,
)
from pidfactory.oracle_registry import ORACLE_PROGRAMS, UnknownOracleProgram, evaluate_oracle
from pidfactory.validate import validate_oracle


def _rng(graph_id: str) -> object:
    return stage_rng(42, 0, f"test:{graph_id}")


def test_registry_covers_all_nine_families() -> None:
    assert {impl.family for impl in ORACLE_PROGRAMS.values()} == set(QuestionFamily)
    assert len(ORACLE_PROGRAMS) >= len(QuestionFamily)


def test_unknown_program_fails_closed() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    spec = QuestionSpec(
        family="count",
        prompt="q",
        answer=1,
        answer_type=AnswerType.INTEGER,
        accepted_answers=(1,),
        solution="s",
        program="totally_unknown_program",
    )
    report = validate_oracle(graph, spec)
    assert "unknown_oracle_program" in report.failed_codes()
    with pytest.raises(UnknownOracleProgram):
        evaluate_oracle(graph, "totally_unknown_program", {})


def test_wrong_tag_answer_is_rejected() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    spec = make_tag(graph, _rng("tag"))  # type: ignore[arg-type]
    assert spec is not None
    recomputed = evaluate_oracle(graph, spec.program, spec.arguments)
    wrong = "TAG-DOES-NOT-EXIST"
    tampered = spec.model_copy(update={"answer": wrong, "accepted_answers": (wrong,)})
    assert recomputed.answer != wrong
    assert "oracle_mismatch" in validate_oracle(graph, tampered).failed_codes()


def test_wrong_branch_count_is_rejected() -> None:
    graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    spec = make_branch(graph, _rng("branch"))  # type: ignore[arg-type]
    assert spec is not None
    wrong = int(spec.answer) + 1
    tampered = spec.model_copy(update={"answer": wrong, "accepted_answers": (wrong,)})
    assert "oracle_mismatch" in validate_oracle(graph, tampered).failed_codes()


def test_wrong_instrument_identity_is_rejected() -> None:
    graph = compose_graph(PatternId.MEASUREMENT_CONTROL, seed=42, attempt_index=0)
    spec = make_instrument(graph, _rng("instrument"))  # type: ignore[arg-type]
    assert spec is not None
    wrong = "PT-999"
    tampered = spec.model_copy(update={"answer": wrong, "accepted_answers": (wrong,)})
    assert "oracle_mismatch" in validate_oracle(graph, tampered).failed_codes()


def test_wrong_controller_target_is_rejected() -> None:
    graph = compose_graph(PatternId.MEASUREMENT_CONTROL, seed=42, attempt_index=0)
    spec = make_control(graph, _rng("control"))  # type: ignore[arg-type]
    assert spec is not None
    wrong = "PIC-999"
    tampered = spec.model_copy(update={"answer": wrong, "accepted_answers": (wrong,)})
    assert "oracle_mismatch" in validate_oracle(graph, tampered).failed_codes()


def test_swapped_crossing_and_junction_reference_is_rejected() -> None:
    crossing_graph = compose_graph(PatternId.CROSSING, seed=42, attempt_index=0)
    crossing_spec = make_crossing(crossing_graph, _rng("crossing"))  # type: ignore[arg-type]
    assert crossing_spec is not None and crossing_spec.answer is False
    crossing_marker = str(crossing_spec.arguments["marker_id"])
    assert crossing_marker not in crossing_graph.junction_map()

    # Claiming a non-connected crossing is connected must fail the recomputation.
    false_to_true = crossing_spec.model_copy(update={"answer": True, "accepted_answers": (True,)})
    assert "oracle_mismatch" in validate_oracle(crossing_graph, false_to_true).failed_codes()

    bypass_graph = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    junction_spec = make_crossing(bypass_graph, _rng("junction"))  # type: ignore[arg-type]
    assert junction_spec is not None and junction_spec.answer is True
    true_to_false = junction_spec.model_copy(update={"answer": False, "accepted_answers": (False,)})
    assert "oracle_mismatch" in validate_oracle(bypass_graph, true_to_false).failed_codes()

    # A marker that exists only on the other graph is an invalid/foreign reference.
    swapped = junction_spec.model_copy(update={"arguments": {"marker_id": crossing_marker}})
    codes = set(validate_oracle(bypass_graph, swapped).failed_codes())
    assert codes & {"oracle_argument_invalid", "oracle_mismatch", "unknown_reference"}


def test_incorrect_accepted_answers_are_rejected() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    spec = make_tag(graph, _rng("accepted"))  # type: ignore[arg-type]
    assert spec is not None
    tampered = spec.model_copy(update={"accepted_answers": (spec.answer, "PT-WRONG")})
    assert "oracle_mismatch" in validate_oracle(graph, tampered).failed_codes()


def test_altered_oracle_argument_is_rejected() -> None:
    graph = compose_graph(PatternId.MEASUREMENT_CONTROL, seed=42, attempt_index=0)
    spec = make_instrument(graph, _rng("args"))  # type: ignore[arg-type]
    assert spec is not None
    other_vessels = [
        component.id
        for component in graph.components
        if component.type.value == "vessel" and component.id != spec.arguments["vessel_id"]
    ]
    if other_vessels:
        tampered = spec.model_copy(update={"arguments": {"vessel_id": other_vessels[0]}})
        assert "oracle_mismatch" in validate_oracle(graph, tampered).failed_codes()
    bad_type = spec.model_copy(update={"arguments": {"vessel_id": 7}})
    assert "oracle_argument_invalid" in validate_oracle(graph, bad_type).failed_codes()


def test_unknown_component_reference_is_rejected() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    spec = make_tag(graph, _rng("unknown-ref"))  # type: ignore[arg-type]
    assert spec is not None
    tampered = spec.model_copy(update={"component_ids": (*spec.component_ids, "NOPE")})
    assert "unknown_reference" in validate_oracle(graph, tampered).failed_codes()
