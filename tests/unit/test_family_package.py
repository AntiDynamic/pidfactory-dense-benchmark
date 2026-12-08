"""Answer-key isolation and frozen input integrity for family packages."""

from __future__ import annotations

import hashlib
import json

import pytest
from PIL import Image
from scripts.run_qwen3vl_family_eval import (
    RESOLUTION_SWEEP_PIXELS,
    normalize_response,
    validate_pixel_budget,
    verify_package,
)
from scripts.run_qwen3vl_resolution_sweep import _pixel_label

from pidfactory.errors import ValidationError
from pidfactory.family_package import (
    export_intervention_family_packages,
    verify_intervention_family_package,
)
from pidfactory.fingerprint_eval import score_exported_family_predictions


def _source_tree(root) -> None:
    for directory in (root / "diagrams", root / "graphs", root / "questions"):
        directory.mkdir(parents=True)
    variants = []
    for index, answer in enumerate((False, True)):
        stem = f"family-state-{index}"
        image_path = root / "diagrams" / f"{stem}.png"
        Image.new("RGB", (8, 8), (index * 255, 0, 0)).save(image_path)
        (root / "graphs" / f"{stem}.json").write_text("{}\n", encoding="utf-8")
        (root / "questions" / f"{stem}.json").write_text(
            json.dumps(
                {
                    "prompt": "Is outlet O reachable from inlet I?",
                    "answer_type": "boolean",
                    "answer": answer,
                }
            ),
            encoding="utf-8",
        )
        variants.append(
            {
                "stem": stem,
                "state": {"A": bool(index)},
                "answer": answer,
                "png_sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        "variant_count": 2,
        "families": [{"family_id": "private-family-name", "variants": variants}],
    }
    (root / "family_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_exports_three_conditions_without_answer_or_family_metadata(tmp_path) -> None:
    source = tmp_path / "source"
    _source_tree(source)
    package_root = tmp_path / "model-input"
    key_path = tmp_path / "private" / "owner-key.json"
    packages = export_intervention_family_packages(
        source,
        package_root,
        key_path,
        id_salt=b"test-only-id-salt",
        shuffle_seed=15,
    )

    assert {item.package_dir.name for item in packages} == {
        "image_question",
        "question_only",
        "graph_question",
    }
    assert all(verify_intervention_family_package(item.package_dir)["ok"] for item in packages)
    owner_key = json.loads(key_path.read_text(encoding="utf-8"))
    assert {record["answer"] for record in owner_key["packages"]} == {False, True}
    for item in packages:
        manifest_text = (item.package_dir / "package_manifest.json").read_text(encoding="utf-8")
        request_text = (item.package_dir / "requests.jsonl").read_text(encoding="utf-8")
        assert "private-family-name" not in manifest_text + request_text
        assert "family-state-" not in manifest_text + request_text
        request_rows = [json.loads(line) for line in request_text.splitlines()]
        assert all(
            not {"answer", "state", "family_id", "oracle"} & row.keys() for row in request_rows
        )
        assert all(row["request_id"].startswith("item-") for row in request_rows)
        if item.package_dir.name == "question_only":
            assert all(
                "image_file" not in row and "graph_evidence" not in row for row in request_rows
            )
        elif item.package_dir.name == "graph_question":
            assert all("image_file" not in row and row["graph_evidence"] for row in request_rows)
        else:
            assert all("image_file" in row and "graph_evidence" not in row for row in request_rows)


def test_package_verifier_rejects_image_and_request_tampering(tmp_path) -> None:
    source = tmp_path / "source"
    _source_tree(source)
    packages = export_intervention_family_packages(
        source,
        tmp_path / "package",
        tmp_path / "owner-key.json",
        id_salt=b"test-only-id-salt",
        shuffle_seed=3,
    )
    image_package = next(
        item.package_dir for item in packages if item.package_dir.name == "image_question"
    )
    image = next(image_package.glob("*.png"))
    image.write_bytes(image.read_bytes() + b"tampered")
    with pytest.raises(ValidationError, match="image changed"):
        verify_intervention_family_package(image_package)

    question_package = next(
        item.package_dir for item in packages if item.package_dir.name == "question_only"
    )
    request_file = question_package / "requests.jsonl"
    request_file.write_bytes(request_file.read_bytes().replace(b"reachable", b"unreachable", 1))
    with pytest.raises(ValidationError, match="hash differs"):
        verify_intervention_family_package(question_package)


def test_owner_key_must_be_outside_model_package_and_never_overwritten(tmp_path) -> None:
    source = tmp_path / "source"
    _source_tree(source)
    with pytest.raises(ValidationError, match="outside"):
        export_intervention_family_packages(
            source,
            tmp_path / "package",
            tmp_path / "package" / "owner-key.json",
        )
    existing_key = tmp_path / "owner.json"
    existing_key.write_text("{}", encoding="utf-8")
    with pytest.raises(ValidationError, match="Refusing to overwrite"):
        export_intervention_family_packages(source, tmp_path / "package", existing_key)


def test_serialized_prediction_scoring_uses_owner_key_and_preserves_missing_states(
    tmp_path,
) -> None:
    source = tmp_path / "source"
    _source_tree(source)
    key_path = tmp_path / "owner-key.json"
    export_intervention_family_packages(
        source,
        tmp_path / "package",
        key_path,
        id_salt=b"test-only-id-salt",
        shuffle_seed=4,
    )
    owner_key = json.loads(key_path.read_text(encoding="utf-8"))
    keyed_rows = [
        item for item in owner_key["packages"] if item["input_condition"] == "question_only"
    ]
    predictions = [
        {"request_id": item["request_id"], "status": "ok", "answer": item["answer"]}
        for item in keyed_rows
    ]
    exact = score_exported_family_predictions(
        key_path, predictions, input_condition="question_only"
    )
    assert exact["assigned_item_accuracy"] == 1.0
    assert exact["family_reports"]["private-family-name"]["complete_family_correct"] is True

    incomplete = score_exported_family_predictions(
        key_path, predictions[:1], input_condition="question_only"
    )
    family = incomplete["family_reports"]["private-family-name"]
    assert family["status_counts"]["not_run"] == 1
    assert family["complete_family_correct"] is False
    assert incomplete["assigned_item_accuracy"] == 0.5

    with pytest.raises(ValueError, match="duplicate prediction"):
        score_exported_family_predictions(
            key_path, predictions + predictions[:1], input_condition="question_only"
        )


@pytest.mark.parametrize(
    ("raw", "status", "answer"),
    [
        ('{"answer": true, "confidence": 0.8}', "ok", True),
        ('```json\n{"answer": false}\n```', "ok", False),
        ('{"answer": "ABSTAIN", "confidence": null}', "abstain", None),
        ("not json", "invalid_response", None),
        ('{"answer": 1}', "invalid_response", None),
    ],
)
def test_qwen_cloud_response_normalization_is_strict(raw, status, answer) -> None:
    actual_status, actual_answer, _ = normalize_response(raw)
    assert (actual_status, actual_answer) == (status, answer)


@pytest.mark.parametrize("pixel_budget", RESOLUTION_SWEEP_PIXELS)
def test_qwen_resolution_pixel_budgets_are_explicit(pixel_budget: int) -> None:
    assert validate_pixel_budget(pixel_budget) == pixel_budget


@pytest.mark.parametrize("pixel_budget", [0, 50_175, 600_000, 8_388_608])
def test_qwen_resolution_rejects_unregistered_or_too_small_budgets(pixel_budget: int) -> None:
    with pytest.raises(ValueError, match="max_pixels"):
        validate_pixel_budget(pixel_budget)


@pytest.mark.parametrize(
    ("pixel_budget", "label"),
    [
        (524_288, "resolution_0p5mp"),
        (1_048_576, "resolution_1mp"),
        (2_097_152, "resolution_2mp"),
        (4_194_304, "resolution_4mp"),
    ],
)
def test_resolution_sweep_labels_are_stable(pixel_budget: int, label: str) -> None:
    assert _pixel_label(pixel_budget) == label


def test_cloud_runner_verifies_all_frozen_evidence_packages(tmp_path) -> None:
    source = tmp_path / "source"
    _source_tree(source)
    packages = export_intervention_family_packages(
        source,
        tmp_path / "package",
        tmp_path / "owner-key.json",
        id_salt=b"test-only-id-salt",
        shuffle_seed=4,
    )
    for package in packages:
        manifest, rows = verify_package(package.package_dir)
        assert manifest["request_count"] == 2
        assert len(rows) == 2
