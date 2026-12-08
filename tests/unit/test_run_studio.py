from __future__ import annotations

import json

from scripts import run_studio


def test_judge_profiles_are_curated_and_have_explicit_limits() -> None:
    assert next(iter(run_studio.JUDGE_CONFIGS)) == "industrial_dense_v3"
    assert "Recommended" in run_studio.JUDGE_CONFIGS["industrial_dense_v3"]["label"]
    assert set(run_studio.JUDGE_CONFIGS) == {
        "capability_image_showcase",
        "nested_composition",
        "industrial_dense_v3",
    }
    for profile in run_studio.JUDGE_CONFIGS.values():
        assert 1 <= profile["default_count"] <= profile["max_count"] == 20
        assert profile["label"]
        assert profile["description"]
        assert profile["base_max_attempts"] >= profile["max_count"]


def test_batch_retry_budget_scales_for_twenty_task_runs() -> None:
    dense = run_studio.JUDGE_CONFIGS["industrial_dense_v3"]

    assert run_studio._generation_attempt_budget(dense, 1) == 24
    assert run_studio._generation_attempt_budget(dense, 20) == 80


def test_public_runs_are_hidden_until_all_artifacts_are_ready(tmp_path) -> None:
    assert run_studio._run_ready(tmp_path) is False
    for relative in (
        "manifest.json",
        "tasks.jsonl",
        "validation_report.json",
        "report/index.html",
    ):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    assert run_studio._run_ready(tmp_path) is True


def test_live_evaluations_have_an_estimated_cost_ceiling() -> None:
    assert run_studio.MAX_LIVE_EVALUATION_USD == 0.25


def test_provider_status_uses_an_allowlisted_openai_model(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.5")

    status = run_studio._provider_status()

    assert status["openai_model"] == "gpt-5.4"
    assert status["models"][-1]["id"] == "gpt-5.4"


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
