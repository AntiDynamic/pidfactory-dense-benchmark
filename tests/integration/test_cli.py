"""End-to-end CLI tests using only local, offline commands."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pidfactory.cli import app

pytestmark = pytest.mark.integration

runner = CliRunner()


def test_help_and_doctor_are_offline() -> None:
    help_result = runner.invoke(app, ["--help"])
    assert help_result.exit_code == 0
    for command in ("doctor", "generate", "validate", "evaluate", "report", "demo", "self-test"):
        assert command in help_result.stdout

    doctor = runner.invoke(app, ["doctor"])
    assert doctor.exit_code == 0
    assert "PASS" in doctor.stdout
    assert "network_access: not used" in doctor.stdout


def test_generate_validate_inspect_evaluate_report_pipeline(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    generated = runner.invoke(
        app,
        [
            "generate",
            "--seed",
            "42",
            "--count",
            "3",
            "--out",
            str(run_dir),
        ],
    )
    assert generated.exit_code == 0, generated.stdout

    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"]["accepted"] == 3
    assert (run_dir / "tasks.jsonl").is_file()
    assert (run_dir / "graphs").is_dir()
    assert len(list((run_dir / "diagrams").glob("*.png"))) >= 3

    validated = runner.invoke(app, ["validate", "--run", str(run_dir)])
    assert validated.exit_code == 0, validated.stdout
    assert json.loads((run_dir / "validation_report.json").read_text(encoding="utf-8"))["ok"]

    first_line = (run_dir / "tasks.jsonl").read_text(encoding="utf-8").splitlines()[0]
    task_id = json.loads(first_line)["task_id"]
    inspected = runner.invoke(app, ["inspect", "--run", str(run_dir), "--task", task_id])
    assert inspected.exit_code == 0
    assert task_id in inspected.stdout

    evaluated = runner.invoke(
        app,
        [
            "evaluate",
            "--run",
            str(run_dir),
            "--provider",
            "mock",
            "--out",
            str(run_dir / "evaluations" / "mock"),
        ],
    )
    assert evaluated.exit_code == 0, evaluated.stdout
    metrics = json.loads(
        (run_dir / "evaluations" / "mock" / "metrics.json").read_text(encoding="utf-8")
    )
    assert metrics["label"] == "MOCK"
    assert metrics["real_models_evaluated"] == 0

    reported = runner.invoke(app, ["report", "--run", str(run_dir)])
    assert reported.exit_code == 0, reported.stdout
    html = (run_dir / "report" / "index.html").read_text(encoding="utf-8")
    assert "MOCK DATA" in html
    assert "No real multimodal models were evaluated" in html


def test_generate_config_values_are_not_overridden_by_cli_defaults(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("seed: 7\ncount: 2\nmax_attempts: 20\n", encoding="utf-8")
    run_dir = tmp_path / "configured-run"
    result = runner.invoke(app, ["generate", "--config", str(config), "--out", str(run_dir)])
    assert result.exit_code == 0, result.stdout
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["config"]["seed"] == 7
    assert manifest["counts"]["accepted"] == 2


def test_demo_is_offline_and_complete(tmp_path: Path) -> None:
    run_dir = tmp_path / "demo"
    result = runner.invoke(
        app, ["demo", "--offline", "--seed", "42", "--count", "2", "--out", str(run_dir)]
    )
    assert result.exit_code == 0, result.stdout
    for relative in (
        "manifest.json",
        "tasks.jsonl",
        "validation_report.json",
        "evaluations/mock/metrics.json",
        "report/index.html",
    ):
        assert (run_dir / relative).is_file(), relative


def test_live_provider_is_blocked_without_explicit_permissions(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    assert (
        runner.invoke(
            app, ["generate", "--seed", "42", "--count", "1", "--out", str(run_dir)]
        ).exit_code
        == 0
    )
    result = runner.invoke(
        app,
        [
            "evaluate",
            "--run",
            str(run_dir),
            "--provider",
            "openai",
            "--model",
            "fake-model",
        ],
    )
    assert result.exit_code == 4
    assert "live_provider_not_permitted" in result.stdout


def test_python_module_entry_point() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "pidfactory", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "doctor" in result.stdout
