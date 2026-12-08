from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageDraw
from scripts.build_response_collapse_matched_v2 import _pixel_difference, _variant_pairs

from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
)


def test_matched_v2_pairs_change_one_pivotal_relationship_only() -> None:
    expression = AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C")))))
    family = make_dependency_intervention_family(expression, seed=515)

    pairs = _variant_pairs(family)

    assert pairs
    for left, right, changed_edge_id in pairs:
        assert left.question.prompt == right.question.prompt
        assert left.expected_answer is not right.expected_answer
        changed = [
            edge_id
            for edge_id in left.graph.connection_map()
            if left.graph.connection_map()[edge_id] != right.graph.connection_map()[edge_id]
        ]
        assert changed == [changed_edge_id]


def test_pixel_difference_reports_localized_answer_evidence() -> None:
    first = Image.new("RGB", (100, 100), "white")
    second = first.copy()
    ImageDraw.Draw(first).line((10, 50, 90, 50), fill="black", width=1)
    ImageDraw.Draw(second).line((10, 50, 90, 50), fill="black", width=1)
    ImageDraw.Draw(first).polygon([(47, 45), (55, 50), (47, 55)], fill="black")
    ImageDraw.Draw(second).polygon([(53, 45), (45, 50), (53, 55)], fill="black")
    buffers = []
    for image in (first, second):
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        buffers.append(buffer.getvalue())

    result = _pixel_difference(*buffers)

    assert result["changed_pixel_count"] > 0
    assert result["difference_bbox_area_fraction"] < 0.02
