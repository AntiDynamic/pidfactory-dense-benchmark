"""Offline review-pack artifacts remain evidence, not human sign-off."""

from __future__ import annotations

import csv
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image
from tests.conftest import RenderedCase

from pidfactory.blind_review import export_blind_review
from pidfactory.canonical import sha256_hex
from pidfactory.config import GeneratorConfig
from pidfactory.domain.schema import PatternId
from pidfactory.layout.routing import build_geometry
from pidfactory.reviewpack import _label_boxes, build_review_pack


def test_review_pack_is_generated_with_pending_signoff(
    tmp_path: Path, make_rendered_case: Callable[..., RenderedCase]
) -> None:
    case = make_rendered_case(PatternId.TRANSFER)
    run = tmp_path / "run"
    (run / "diagrams").mkdir(parents=True)
    (run / "graphs").mkdir(parents=True)
    config = GeneratorConfig(seed=42, count=1, output_dir=str(run))

    (run / "manifest.json").write_text(
        json.dumps({"config": config.snapshot()}, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    (run / "tasks.jsonl").write_text(
        json.dumps(
            {
                "task_id": "task-001",
                "diagram_id": case.graph.id,
                "image_ref": f"diagrams/{case.graph.id}.png",
                "question": "Is there a depicted process route between the boundaries?",
                "answer": True,
                "accepted_answers": [True],
                "answer_type": "boolean",
                "question_family": "path",
                "oracle": {"program": "exists_path", "edge_ids": [], "arguments": {}},
                "visual_evidence": {
                    "component_ids": [],
                    "edge_ids": [],
                    "image_regions": [{"owner_id": case.graph.id, "box": [1, 2, 3, 4]}],
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (run / "graphs" / f"{case.graph.id}.json").write_text(
        json.dumps(case.graph.model_dump(mode="json"), ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    (run / "diagrams" / f"{case.graph.id}.png").write_bytes(case.artifacts.png_bytes)

    payload = build_review_pack(run)
    pack = run / "review_pack"
    assert payload["human_signoff"] == "PENDING"
    assert payload["aggregate"]["images"] == 1
    assert (pack / "contact_sheet.png").is_file()
    assert (pack / "pixel_analysis.json").is_file()
    assert (pack / "review_pack.json").is_file()
    gallery = (pack / "audit_questions.html").read_text(encoding="utf-8")
    assert "Is there a depicted process route between the boundaries?" in gallery
    assert "Reference answer" in gallery and "oracle program" in gallery.lower()
    assert (pack / "overlays" / "task-001.png").is_file()
    export = json.loads((pack / "audit_questions.json").read_text(encoding="utf-8"))
    assert len(export) == 1
    assert export[0]["reference_answer"] is True
    assert export[0]["accepted_answers"] == [True]
    assert export[0]["question"] == "Is there a depicted process route between the boundaries?"
    assert "audit_questions.csv" in (pack / "review_pack.json").read_text(encoding="utf-8")
    with (pack / "audit_questions.csv").open(encoding="utf-8", newline="") as handle:
        assert "reference_answer" in handle.readline()
    review_text = (pack / "REVIEW.md").read_text(encoding="utf-8")
    assert "HUMAN_SIGNOFF: PENDING" in review_text
    assert "human approval" in review_text
    with Image.open(pack / "contact_sheet.png") as sheet:
        assert sheet.width > 0 and sheet.height > 0

    blind = tmp_path / "blind"
    owner_map = tmp_path / "private" / "mapping.json"
    source_png = run / f"diagrams/{case.graph.id}.png"
    with Image.open(source_png) as original:
        rgba = original.convert("RGBA")
        rgba.putalpha(128)
        rgba.save(source_png)
    summary = export_blind_review(run, blind, owner_map, seed=7)
    assert summary["questions"] == 1
    csv_text = (blind / "questions.csv").read_text(encoding="utf-8")
    assert csv_text.startswith("review_id,image_file,image_sha256,question,answer_type\n")
    assert "task-001" not in csv_text and "transfer" not in csv_text
    assert "reference_answer" not in csv_text and "oracle" not in csv_text
    assert "Is there a depicted process route between the boundaries?" in csv_text
    private_records = json.loads(owner_map.read_text(encoding="utf-8"))
    assert private_records[0]["task_id"] == "task-001"
    distributed = "\n".join(
        path.read_text(encoding="utf-8")
        for path in blind.rglob("*")
        if path.is_file() and path.suffix.lower() in {".csv", ".md", ".json"}
    )
    assert "task-001" not in distributed
    assert '"answer"' not in distributed and "oracle" not in distributed
    image_file = blind / "images" / "image_001.png"
    with Image.open(source_png) as source_image, Image.open(image_file) as blind_image:
        assert blind_image.mode == "RGBA"
        assert source_image.convert("RGBA").tobytes() == blind_image.tobytes()
        assert not blind_image.info
    with (blind / "questions.csv").open(encoding="utf-8", newline="") as handle:
        reviewer_record = next(csv.DictReader(handle))
    assert reviewer_record["image_sha256"] == sha256_hex(image_file.read_bytes())
    assert private_records[0]["source_png_sha256"] == sha256_hex(source_png.read_bytes())
    assert private_records[0]["review_png_sha256"] == reviewer_record["image_sha256"]


def test_pair_label_boxes_use_saved_pair_view_box(
    tmp_path: Path, make_rendered_case: Callable[..., RenderedCase]
) -> None:
    case = make_rendered_case(PatternId.TRANSFER)
    run = tmp_path / "run"
    (run / "graphs").mkdir(parents=True)
    (run / "pairs").mkdir(parents=True)
    config = GeneratorConfig(seed=42, count=1, output_dir=str(run))
    diagram_id = f"{case.graph.id}-mirror"
    (run / "graphs" / f"{diagram_id}.json").write_text(
        json.dumps(case.graph.model_dump(mode="json"), ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    (run / "pairs" / f"{diagram_id}.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="50 40 900 560"></svg>',
        encoding="utf-8",
    )

    boxes = _label_boxes(run, config, diagram_id)
    assert boxes, "expected geometry-derived label boxes"
    geometry = build_geometry(
        case.graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        layout_key=case.graph.layout_key,
    )
    expected_x = (geometry.labels[0].rect.x - 50.0) * (config.image_width / 900.0)
    expected_y = (geometry.labels[0].rect.y - 40.0) * (config.image_height / 560.0)
    assert boxes[0][1] == pytest.approx(expected_x)
    assert boxes[0][2] == pytest.approx(expected_y)


def test_review_pack_rejects_unsafe_image_ref(
    tmp_path: Path, make_rendered_case: Callable[..., RenderedCase]
) -> None:
    case = make_rendered_case(PatternId.TRANSFER)
    run = tmp_path / "run"
    (run / "diagrams").mkdir(parents=True)
    (run / "graphs").mkdir(parents=True)
    config = GeneratorConfig(seed=42, count=1, output_dir=str(run))
    (run / "manifest.json").write_text(
        json.dumps({"config": config.snapshot()}, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    (run / "tasks.jsonl").write_text(
        json.dumps(
            {
                "task_id": "task-001",
                "diagram_id": case.graph.id,
                "image_ref": "../escape.png",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    try:
        build_review_pack(run)
    except ValueError as exc:
        assert "unsafe image_ref" in str(exc)
    else:
        raise AssertionError("unsafe image_ref must be rejected")
