from __future__ import annotations

import json

from scripts import run_studio


def test_judge_profiles_are_curated_and_have_explicit_limits() -> None:
    assert set(run_studio.JUDGE_CONFIGS) == {
        "capability_image_showcase",
        "nested_composition",
        "industrial_dense_v3",
    }
    for profile in run_studio.JUDGE_CONFIGS.values():
        assert 1 <= profile["default_count"] <= profile["max_count"] <= 10
        assert profile["label"]
        assert profile["description"]


def test_run_summary_uses_validation_result_instead_of_report_presence(tmp_path) -> None:
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {"config": {"seed": 620, "grammar_profile": "diagnostic_v3"}, "counts": {"accepted": 1}}
        ),
        encoding="utf-8",
    )
    validation = tmp_path / "validation_report.json"
    validation.write_text(
        json.dumps({"ok": False, "failures": [{"code": "oracle_mismatch"}]}), encoding="utf-8"
    )

    summary = run_studio._run_summary(tmp_path)

    assert summary["has_validation"] is False
    assert summary["validation_status"] == "failed"

    validation.write_text(json.dumps({"ok": True, "failures": []}), encoding="utf-8")
    summary = run_studio._run_summary(tmp_path)
    assert summary["has_validation"] is True
    assert summary["validation_status"] == "passed"
