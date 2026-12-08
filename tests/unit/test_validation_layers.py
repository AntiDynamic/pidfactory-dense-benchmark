"""Unit tests for raster and task-level validators."""

from __future__ import annotations

from io import BytesIO

from PIL import Image

from pidfactory.domain.schema import EdgeKind
from pidfactory.layout.geometry import GeometryIR, Rect
from pidfactory.oracle import AnswerType, QuestionFamily, QuestionSpec
from pidfactory.validate import validate_image, validate_task


def _question(answer: object, answer_type: AnswerType, prompt: str) -> QuestionSpec:
    return QuestionSpec(
        family=QuestionFamily.TAG,
        prompt=prompt,
        answer=answer,
        answer_type=answer_type,
        accepted_answers=(answer,),
        solution="Visible in the drawing.",
        program="tag_of_process_predecessor",
        arguments={},
    )


def _geometry() -> GeometryIR:
    return GeometryIR(
        canvas=Rect(0, 0, 1200, 750),
        component_boxes={},
        junction_points={},
        port_points={},
        routes={},
        segments=(),
        labels=(),
        crossings=(),
    )


def _png(width: int, height: int, color: str = "white") -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()


def test_image_validator_detects_corrupt_wrong_size_and_blank_png() -> None:
    corrupt = validate_image(b"not a png", width=1600, height=1000, geometry=_geometry())
    assert "png_decode_failed" in corrupt.failed_codes()

    wrong_size = validate_image(
        _png(800, 500, "navy"), width=1600, height=1000, geometry=_geometry()
    )
    assert "png_wrong_size" in wrong_size.failed_codes()

    blank = validate_image(_png(1600, 1000), width=1600, height=1000, geometry=_geometry())
    assert "png_blank" in blank.failed_codes()


def test_raster_line_style_check_only_requires_styles_used_by_graph() -> None:
    image = Image.new("RGB", (1600, 1000), "white")
    for x in range(100, 120):
        image.putpixel((x, 500), (17, 24, 39))
    buffer = BytesIO()
    image.save(buffer, format="PNG")

    report = validate_image(
        buffer.getvalue(),
        width=1600,
        height=1000,
        geometry=_geometry(),
        edge_kinds={EdgeKind.PROCESS_PIPE},
    )

    assert "raster_line_style_ambiguous" not in report.failed_codes()


def test_task_validator_rejects_answer_in_filename() -> None:
    spec = _question("PT-101", AnswerType.TAG, "Which tag feeds the pump?")
    report = validate_task(
        {"question": spec.prompt, "diagram_id": "pt101"},
        spec=spec,
        image_ref="diagrams/PT-101.png",
        seen_fingerprints=set(),
    )
    assert "answer_leakage" in report.failed_codes()


def test_task_validator_rejects_leading_boolean_question() -> None:
    spec = _question(
        True,
        AnswerType.BOOLEAN,
        "Answer yes or no: is the valve upstream of the pump?",
    )
    report = validate_task(
        {"question": spec.prompt},
        spec=spec,
        image_ref="diagrams/graph-1.png",
        seen_fingerprints=set(),
    )
    assert "ambiguous_question" in report.failed_codes()


def test_task_validator_rejects_duplicate_fingerprint() -> None:
    spec = _question(2, AnswerType.INTEGER, "How many pumps are drawn?")
    used = set()
    first = validate_task(
        {"question": spec.prompt, "diagram_id": "a"},
        spec=spec,
        image_ref="diagrams/a.png",
        seen_fingerprints=used,
    )
    second = validate_task(
        {"question": spec.prompt, "diagram_id": "a"},
        spec=spec,
        image_ref="diagrams/a.png",
        seen_fingerprints=used,
    )
    assert first.ok
    assert "near_duplicate" in second.failed_codes()
