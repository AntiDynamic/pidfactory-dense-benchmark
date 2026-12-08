"""Finite completion answerability proofs over intervention families."""

from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from pidfactory.answerability import (
    AnswerabilityStatus,
    assess_family_answerability,
    assess_response_table_answerability,
    edge_pixel_mask,
    mask_png_region,
    minimal_sufficient_evidence,
    visible_pixels_equal,
)
from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
)
from pidfactory.layout.framing import ViewBox
from pidfactory.layout.geometry import GeometryIR, Point, Rect


def _family():
    return make_dependency_intervention_family(
        AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C"))))),
        seed=23,
    )


def test_hidden_branch_is_underdetermined_only_in_the_relevant_context() -> None:
    family = _family()
    assessment = assess_family_answerability(
        family,
        observed={"A": True, "C": False},
        hidden_variables=("B",),
    )

    assert assessment.status is AnswerabilityStatus.UNDERDETERMINED
    assert assessment.answer is None
    assert assessment.witness_answers is not None
    assert {item.answer for item in assessment.witness_answers} == {False, True}
    assert len(assessment.completions) == 2


def test_hidden_variable_can_be_irrelevant_in_other_contexts() -> None:
    family = _family()
    disabled_shared = assess_family_answerability(
        family,
        observed={"A": False, "C": False},
        hidden_variables=("B",),
    )
    enabled_other_alternative = assess_family_answerability(
        family,
        observed={"A": True, "C": True},
        hidden_variables=("B",),
    )

    assert disabled_shared.status is AnswerabilityStatus.DETERMINATE
    assert disabled_shared.answer is False
    assert enabled_other_alternative.status is AnswerabilityStatus.DETERMINATE
    assert enabled_other_alternative.answer is True


def test_empty_allowed_completion_set_is_certified_infeasible() -> None:
    assessment = assess_family_answerability(
        _family(),
        observed={"A": True, "C": False},
        hidden_variables=("B",),
        allowed_states=(),
    )
    assert assessment.status is AnswerabilityStatus.INFEASIBLE
    assert assessment.answer is None
    assert assessment.completions == ()


def test_answerability_rejects_incomplete_or_overlapping_evidence_partition() -> None:
    family = _family()
    try:
        assess_family_answerability(family, observed={"A": True}, hidden_variables=("B",))
    except ValueError as exc:
        assert "partition" in str(exc)
    else:
        raise AssertionError("incomplete variable partition was accepted")

    try:
        assess_family_answerability(
            family,
            observed={"A": True, "B": False},
            hidden_variables=("B", "C"),
        )
    except ValueError as exc:
        assert "both observed and hidden" in str(exc)
    else:
        raise AssertionError("overlapping evidence partition was accepted")


def test_structured_response_table_supports_exact_answerability() -> None:
    responses = {
        (False, False): ["P-1", "V-2"],
        (False, True): ["P-1", "V-2"],
        (True, False): ["P-3"],
        (True, True): ["P-3"],
    }
    determinate = assess_response_table_answerability(
        responses,
        variable_names=("A", "B"),
        observed={"A": False},
        hidden_variables=("B",),
    )
    uncertain = assess_response_table_answerability(
        responses,
        variable_names=("A", "B"),
        observed={},
        hidden_variables=("A", "B"),
    )

    assert determinate.status is AnswerabilityStatus.DETERMINATE
    assert determinate.answer == ["P-1", "V-2"]
    assert uncertain.status is AnswerabilityStatus.UNDERDETERMINED
    assert uncertain.witness_answers is not None
    assert uncertain.witness_answers[0].answer != uncertain.witness_answers[1].answer


def test_structured_response_comparison_preserves_json_types() -> None:
    responses = {(False,): False, (True,): 1}
    assessment = assess_response_table_answerability(
        responses,
        variable_names=("A",),
        observed={},
        hidden_variables=("A",),
    )

    assert assessment.status is AnswerabilityStatus.UNDERDETERMINED
    assert assessment.witness_answers is not None
    assert type(assessment.witness_answers[0].answer) is bool
    assert type(assessment.witness_answers[1].answer) is int


def test_minimal_sufficient_evidence_is_context_specific() -> None:
    family = _family()
    answer_by_state = {variant.state: variant.expected_answer for variant in family.variants}
    names = family.variable_names

    cases = (
        ((False, False, False), ({"A": False}, {"B": False, "C": False})),
        ((True, False, True), ({"A": True, "C": True},)),
        ((True, False, False), ({"B": False, "C": False},)),
        ((True, True, False), ({"A": True, "B": True},)),
    )
    for state, expected in cases:
        certificate = minimal_sufficient_evidence(
            answer_by_state,
            variable_names=names,
            actual_state=state,
        )
        assert certificate.minimal_subsets == expected
        assert certificate.examined_subsets == 1 << len(names)


def test_answerability_rejects_incomplete_invalid_and_non_json_tables() -> None:
    valid = {(False,): "no", (True,): "yes"}
    with pytest.raises(ValueError, match="every binary state"):
        assess_response_table_answerability(
            {(False,): "no"},
            variable_names=("A",),
            observed={},
            hidden_variables=("A",),
        )
    with pytest.raises(ValueError, match="finite JSON"):
        assess_response_table_answerability(
            {(False,): object(), (True,): "yes"},
            variable_names=("A",),
            observed={},
            hidden_variables=("A",),
        )
    with pytest.raises(ValueError, match="unique"):
        assess_response_table_answerability(
            valid,
            variable_names=("A",),
            observed={},
            hidden_variables=("A",),
            allowed_states=((False,), (False,)),
        )
    with pytest.raises(ValueError, match="declared width"):
        assess_response_table_answerability(
            valid,
            variable_names=("A",),
            observed={},
            hidden_variables=("A",),
            allowed_states=((False, False),),
        )


def test_edge_mask_hides_route_pixels_and_checks_visible_equivalence() -> None:
    geometry = GeometryIR(
        canvas=Rect(0, 0, 100, 100),
        component_boxes={},
        junction_points={},
        port_points={},
        routes={"L001": (Point(20, 50), Point(80, 50))},
        segments=(),
        labels=(),
        crossings=(),
    )
    view_box = ViewBox(0, 0, 100, 100)
    mask = edge_pixel_mask(
        geometry, "L001", view_box, image_width=100, image_height=100, padding_px=2
    )
    assert mask.to_dict() == {"left": 18, "top": 48, "right": 83, "bottom": 53}

    images: list[bytes] = []
    for arrow_x in (40, 65):
        image = Image.new("RGB", (100, 100), "white")
        ImageDraw.Draw(image).rectangle((arrow_x, 48, arrow_x + 2, 52), fill="black")
        output = BytesIO()
        image.save(output, format="PNG")
        images.append(output.getvalue())
    masked = [mask_png_region(item, mask) for item in images]
    assert visible_pixels_equal(masked[0], masked[1], mask, mask)

    outside = Image.open(BytesIO(masked[1])).convert("RGB")
    ImageDraw.Draw(outside).point((5, 5), fill="black")
    output = BytesIO()
    outside.save(output, format="PNG")
    assert not visible_pixels_equal(masked[0], output.getvalue(), mask, mask)
