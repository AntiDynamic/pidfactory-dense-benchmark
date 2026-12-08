"""Owner-side SVG font-size analysis for image resolution experiments."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image
from scripts.analyze_qwen3vl_resolution_sweep import analyze_resolution_sweep
from scripts.run_qwen3vl_family_eval import RESOLUTION_SWEEP_PIXELS
from scripts.run_qwen3vl_resolution_sweep import _pixel_label


def test_resolution_analysis_projects_relevant_label_size_without_exporting_private_values(
    tmp_path: Path,
) -> None:
    package_root = tmp_path / "package"
    image_package = package_root / "image_question"
    image_package.mkdir(parents=True)
    image_path = image_package / "item-a.png"
    Image.new("RGB", (100, 50), "white").save(image_path)
    image_hash = hashlib.sha256(image_path.read_bytes()).hexdigest()
    request = {
        "request_id": "item-a",
        "image_file": image_path.name,
        "question": "Is there a route from IN-101 to OUT-102?",
    }
    second_request = {
        "request_id": "item-b",
        "image_file": image_path.name,
        "question": "Is there a route from IN-101 to OUT-102?",
    }
    (image_package / "requests.jsonl").write_text(
        json.dumps(request) + "\n" + json.dumps(second_request) + "\n"
    )
    owner_key = tmp_path / "owner-key.json"
    owner_key.write_text(
        json.dumps(
            {
                "packages": [
                    {
                        "request_id": "item-a",
                        "input_condition": "image_question",
                        "source_stem": "source-a",
                        "image_sha256": image_hash,
                        "answer": True,
                        "state": {"secret": True},
                    },
                    {
                        "request_id": "item-b",
                        "input_condition": "image_question",
                        "source_stem": "source-a",
                        "image_sha256": image_hash,
                        "answer": False,
                        "state": {"secret": False},
                    },
                ]
            }
        )
    )
    source_diagrams = tmp_path / "source-diagrams"
    source_diagrams.mkdir()
    (source_diagrams / "source-a.svg").write_text(
        '<svg viewBox="0 0 200 100"><text font-size="10">IN-101</text>'
        '<text font-size="12">OUT-102</text></svg>'
    )
    output_root = tmp_path / "outputs"
    for budget in RESOLUTION_SWEEP_PIXELS:
        output_dir = output_root / "2b" / _pixel_label(budget)
        output_dir.mkdir(parents=True)
        (output_dir / "image_question.jsonl").write_text(
            json.dumps(
                {
                    "request_id": "item-a",
                    "status": "ok",
                    "answer": False,
                    "native_image_size": [100, 50],
                    "processor_image_size_pixels": [90, 45],
                    "processor_image_area_ratio": 0.81,
                }
            )
            + "\n"
        )

    report_path = tmp_path / "resolution-report.json"
    report = analyze_resolution_sweep(
        package_root=package_root,
        output_root=output_root,
        owner_key_path=owner_key,
        source_diagrams=source_diagrams,
        model_key="2b",
        out_path=report_path,
    )
    assert report["selected_count"] == 1
    assert report["package_request_count"] == 2
    assert report["partial_package_subset"] is True
    assert report["conditions"][0]["median_processed_referenced_label_em_height_px"] == 4.95
    report_text = report_path.read_text()
    assert "IN-101" not in report_text and "OUT-102" not in report_text
    assert '"answer"' not in report_text and '"state"' not in report_text
