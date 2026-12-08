"""Report polish: honest quota, pair and untested-claim disclosure."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pidfactory.config import load_config
from pidfactory.errors import ValidationError
from pidfactory.evaluate import MockAdapter, evaluate_tasks
from pidfactory.report import build_report
from pidfactory.tasks import load_tasks

pytestmark = pytest.mark.integration


def test_report_discloses_quota_pair_contract_and_limits(
    tmp_path: Path, cached_generate_run
) -> None:
    run = tmp_path / "run"
    config = load_config(
        seed=42,
        count=8,
        max_attempts=120,
        balance_families=True,
        output_dir=str(run),
    )
    cached_generate_run(config, run)
    eval_dir = run / "evaluations" / "mock"
    evaluate_tasks(load_tasks(run), out_dir=eval_dir, adapter=MockAdapter(), run_dir=run)
    index = build_report(run, eval_dirs=[eval_dir])
    text = index.read_text(encoding="utf-8")
    for marker in (
        "MOCK DATA",
        "Question family quota",
        "Paired scoring contract",
        "Model answers for every main question",
        "Matched diagram comparisons",
        "A — Original",
        "B — Related variant",
        "Untested / unimplemented claims",
        "typed-topology-distinct",
        "No live provider model was called",
    ):
        assert marker in text
    summary = json.loads((run / "report" / "summary.json").read_text(encoding="utf-8"))
    assert summary["label"] == "MOCK"
    assert summary["family_quota"]["families_met"] == 9
    assert summary["pair_metrics"]["pairs_total"] == len(
        json.loads((run / "manifest.json").read_text(encoding="utf-8"))["pairs"]
    )
    assert len(summary["untested_or_unimplemented_claims"]) >= 4
    assert summary["real_models_evaluated"] == 0
    assert summary["difficulty_proxy"]["not_calibrated_human_or_model_difficulty"] is True
    assert "layout_complexity" not in summary["difficulty_proxy"]["factors"]
    assert summary["shortcut_screen"]["ok"] is True


def test_report_rejects_empty_run(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "manifest.json").write_text('{"schema_version": "1.0"}', encoding="utf-8")
    (empty / "tasks.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValidationError) as exc:
        build_report(empty, eval_dirs=[])
    assert exc.value.code == "empty_report"
