"""Typer CLI for offline generation, validation, evaluation, and reporting."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

import typer
from rich.console import Console

from pidfactory.blind_review import export_blind_review
from pidfactory.cloud_vlm import GeminiGenerateContentAdapter, OpenAIResponsesAdapter
from pidfactory.config import GENERATOR_VERSION, load_config
from pidfactory.diversity import diversity_summary
from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.patterns import LEGACY_PATTERNS
from pidfactory.domain.schema import DiagramGraph
from pidfactory.errors import PidfactoryError, ProviderError
from pidfactory.evaluate import (
    EvaluationAdapter,
    EvaluationResult,
    MockAdapter,
    evaluate_tasks,
)
from pidfactory.local_vlm import LocalLlamaServerAdapter
from pidfactory.model_io import InputCondition
from pidfactory.oracle import question_spec_from_task
from pidfactory.report import build_report
from pidfactory.reviewpack import build_review_pack
from pidfactory.runverifier import RunVerification, verify_run
from pidfactory.shortcuts import screen_shortcuts
from pidfactory.tasks import generate_run, load_manifest, load_pair_tasks, load_tasks

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Deterministic, graph-grounded P&ID visual benchmark factory (offline by default).",
)
console = Console()


def _fail(exc: PidfactoryError) -> None:
    console.print_json(json.dumps(exc.to_dict(), ensure_ascii=False))
    raise typer.Exit(exc.exit_code)


def _load_project_env(path: Path = Path(".env")) -> None:
    """Load simple KEY=VALUE entries without overriding inherited environment values."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        value_line = line.strip()
        if not value_line or value_line.startswith("#"):
            continue
        if value_line.startswith("export "):
            value_line = value_line[7:].lstrip()
        key, separator, value = value_line.partition("=")
        key = key.strip()
        if not separator or not key.replace("_", "").isalnum() or key[0].isdigit():
            continue
        if key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ[key] = value


@app.command()
def doctor() -> None:
    """Inspect the local environment without contacting any remote service."""
    try:
        import cairosvg
        import networkx
        import PIL
        import pydantic
        import svgwrite
        import yaml

        versions = {
            "python": sys.version.split()[0],
            "pidfactory": GENERATOR_VERSION,
            "cairosvg": getattr(cairosvg, "__version__", "unknown"),
            "networkx": networkx.__version__,
            "pillow": PIL.__version__,
            "pydantic": pydantic.__version__,
            "svgwrite": svgwrite.__version__,
            "pyyaml": yaml.__version__,
        }
        tiny_svg = (
            "<svg xmlns='http://www.w3.org/2000/svg' width='40' height='40'>"
            "<rect width='40' height='40' fill='white'/>"
            "<circle cx='20' cy='20' r='8' fill='black'/></svg>"
        )
        png = cairosvg.svg2png(bytestring=tiny_svg.encode(), output_width=40, output_height=40)
        cairo_ok = png[:8] == b"\x89PNG\r\n\x1a\n"
        console.print("[bold]PIDFactory doctor[/bold]")
        for name, value in versions.items():
            console.print(f"  {name}: {value}")
        console.print(f"  cairo_png_smoke: {'ok' if cairo_ok else 'FAILED'}")
        console.print(f"  font_files: {_font_hint()}")
        console.print("  network_access: not used")
        console.print(
            "[green]Offline suitability: PASS[/green]"
            if cairo_ok
            else "[red]Offline suitability: FAIL[/red]"
        )
        if not cairo_ok:
            raise typer.Exit(1)
    except PidfactoryError as exc:
        _fail(exc)


def _font_hint() -> str:
    candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    found = [str(path) for path in candidates if path.is_file()]
    return ", ".join(found[:2]) if found else "system default (verify visually)"


@app.command()
def generate(
    config: Path | None = typer.Option(None, "--config", help="YAML/JSON/TOML config file."),
    seed: int | None = typer.Option(None, "--seed", min=0),
    count: int | None = typer.Option(None, "--count", min=1),
    out: Path = typer.Option(Path("runs/sample"), "--out"),
    max_attempts: int | None = typer.Option(None, "--max-attempts", min=1),
    image_profile: str = typer.Option(
        None,
        "--image-profile",
        help="benchmark_clean, audit_preview, or industrial_cad",
    ),
    debug_overlays: bool | None = typer.Option(None, "--debug-overlays/--no-debug-overlays"),
    rewrite_steps_min: int | None = typer.Option(None, "--rewrite-steps-min", min=0),
    rewrite_steps_max: int | None = typer.Option(None, "--rewrite-steps-max", min=0),
    max_components: int | None = typer.Option(None, "--max-components", min=4),
    rewrite_operators: str | None = typer.Option(
        None, "--rewrite-operators", help="Comma-separated subset of typed rewrite operators."
    ),
    fixed_motifs: bool = typer.Option(
        False, "--fixed-motifs", help="Disable rewrites and reproduce the original six motifs."
    ),
    balance_families: bool | None = typer.Option(
        None,
        "--balance-families/--no-balance-families",
        help="Schedule an equal per-question-family quota (recommended for benchmark runs).",
    ),
) -> None:
    """Generate diagrams, tasks, oracle answers, and validation reports."""
    try:
        operator_tuple = (
            tuple(item.strip() for item in rewrite_operators.split(",") if item.strip())
            if rewrite_operators
            else None
        )
        cfg = load_config(
            config,
            seed=seed,
            count=count,
            max_attempts=max_attempts,
            output_dir=str(out),
            image_profile=image_profile,
            debug_overlays=debug_overlays,
            rewrite_steps_min=0 if fixed_motifs else rewrite_steps_min,
            rewrite_steps_max=0 if fixed_motifs else rewrite_steps_max,
            max_components=max_components,
            rewrite_operators=operator_tuple,
            balance_families=balance_families,
        )
        result = generate_run(cfg, out)
        console.print(
            f"Generated {result.manifest['counts']['accepted']} accepted tasks "
            f"in {result.manifest['counts']['attempts']} attempts -> {out}"
        )
    except PidfactoryError as exc:
        _fail(exc)
    except (OSError, ValueError) as exc:
        _fail(PidfactoryError("config_or_io_failed", str(exc), {"detail": type(exc).__name__}))


@app.command()
def validate(run: Path = typer.Option(Path("runs/sample"), "--run")) -> None:
    """Independently verify the *saved bytes* of a run, including pairs.

    This never regenerates a substitute for submitted evidence. Regeneration is
    only a secondary cross-check after the saved SVG/PNG/graphs have passed all
    structural, hash, geometry and oracle checks on their own.
    """
    try:
        verification = verify_run(run)
        report = _verification_report(run, verification)
        _write_validation_report(run, report)
        if not verification.ok:
            console.print_json(data=report)
            raise typer.Exit(3)
        console.print(
            f"[green]VALIDATION PASS[/green] — {verification.tasks_checked} tasks, "
            f"{verification.pairs_checked} pair variants checked -> {run}"
        )
    except PidfactoryError as exc:
        _fail(exc)


def _verification_report(run: Path, verification: RunVerification) -> dict[str, Any]:
    """Adapt a RunVerification into the existing CLI report shape."""
    result = verification.to_dict()
    result["run_dir_name"] = run.name
    result["tasks_checked"] = verification.tasks_checked
    return result


def _write_validation_report(run: Path, report: dict[str, Any]) -> None:
    """Persist the validation report without touching submitted evidence files."""
    (run / "validation_report.json").write_text(
        json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )


@app.command()
def inspect(
    run: Path = typer.Option(Path("runs/sample"), "--run"),
    task: str = typer.Option(..., "--task", help="Task ID to inspect."),
) -> None:
    """Print provenance and validation status for one task."""
    try:
        tasks = load_tasks(run)
        match = next((item for item in tasks if item.task_id == task), None)
        if match is None:
            raise PidfactoryError("task_not_found", f"No task with ID {task!r} in {run}.")
        manifest = load_manifest(run)
        spec = question_spec_from_task(match)
        console.print_json(
            data={
                "task": match.to_dict(),
                "oracle_program": spec.program,
                "oracle_arguments": spec.arguments,
                "pair_summary": [
                    pair
                    for pair in manifest.get("pairs", [])
                    if task in (pair.get("base_task_id"), pair.get("variant_task_id"))
                ],
            }
        )
    except PidfactoryError as exc:
        _fail(exc)


@app.command(name="review-pack")
def review_pack(
    run: Path = typer.Option(Path("runs/sample"), "--run"),
    out: Path | None = typer.Option(
        None, "--out", help="Output directory (default: run/review_pack)."
    ),
) -> None:
    """Create an offline contact sheet and pixel evidence pack for manual review."""
    try:
        summary = build_review_pack(run, out)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        _fail(PidfactoryError("review_pack_failed", str(exc), {"detail": type(exc).__name__}))
        return
    console.print(
        f"Prepared {summary['aggregate']['images']} images for review "
        f"(HUMAN_SIGNOFF: PENDING) -> {out or run / 'review_pack'}"
    )


@app.command(name="blind-review-export")
def blind_review_export(
    run: Path = typer.Option(Path("runs/sample"), "--run"),
    out: Path = typer.Option(..., "--out", help="Neutral review package directory."),
    mapping: Path = typer.Option(..., "--mapping", help="Private owner mapping outside --out."),
    seed: int = typer.Option(0, "--seed", help="Seed for reproducible presentation order."),
) -> None:
    """Export questions and images without answers, graphs, or pattern labels."""
    try:
        summary = export_blind_review(run, out, mapping, seed=seed)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        _fail(
            PidfactoryError("blind_review_export_failed", str(exc), {"detail": type(exc).__name__})
        )
        return
    console.print(
        f"Exported {summary['questions']} blinded questions -> {out} "
        f"(owner mapping: {mapping}; keep private)"
    )


@app.command()
def evaluate(
    run: Path = typer.Option(Path("runs/sample"), "--run"),
    provider: str = typer.Option("mock", "--provider"),
    model: str = typer.Option("", "--model"),
    model_revision: str | None = typer.Option(None, "--model-revision"),
    model_license: str | None = typer.Option(None, "--model-license"),
    weight_quantization: str | None = typer.Option(None, "--weight-quantization"),
    projector_quantization: str | None = typer.Option(None, "--projector-quantization"),
    model_file: Path | None = typer.Option(None, "--model-file"),
    mmproj: Path | None = typer.Option(None, "--mmproj"),
    input_condition: InputCondition = typer.Option(
        InputCondition.IMAGE_QUESTION, "--input-condition"
    ),
    prompt_version: str = typer.Option("m19_local_v1", "--prompt-version"),
    llama_server: Path | None = typer.Option(None, "--llama-server"),
    gpu_device: str = typer.Option("Vulkan0", "--gpu-device"),
    gpu_layers: int = typer.Option(99, "--gpu-layers", min=0),
    context_size: int = typer.Option(2048, "--context-size", min=512),
    batch_size: int = typer.Option(2048, "--batch-size", min=1),
    ubatch_size: int = typer.Option(512, "--ubatch-size", min=1),
    flash_attention: str = typer.Option("auto", "--flash-attn"),
    image_min_tokens: int = typer.Option(1024, "--image-min-tokens", min=1),
    mtmd_batch_max_tokens: int = typer.Option(1024, "--mtmd-batch-max-tokens", min=1),
    max_requests_per_server: int = typer.Option(3, "--max-requests-per-server", min=1),
    disable_obs_vulkan_capture: bool = typer.Option(False, "--disable-obs-vulkan-capture"),
    disable_vulkan_implicit_layers: bool = typer.Option(False, "--disable-vulkan-implicit-layers"),
    vulkan_loader_debug: str | None = typer.Option(None, "--vulkan-loader-debug"),
    temperature: float = typer.Option(0.0, "--temperature", min=0.0),
    reasoning_effort: str = typer.Option("low", "--reasoning-effort"),
    seed: int = typer.Option(42, "--sampling-seed"),
    max_tokens: int | None = typer.Option(None, "--max-tokens", min=1),
    request_timeout: float = typer.Option(300.0, "--request-timeout", min=1.0),
    task_id: list[str] = typer.Option([], "--task-id"),
    pair_id: list[str] = typer.Option([], "--pair-id"),
    include_pairs: bool = typer.Option(True, "--pairs/--no-pairs"),
    resume: bool = typer.Option(False, "--resume"),
    retry_errors: bool = typer.Option(False, "--retry-errors"),
    total_timeout_seconds: float | None = typer.Option(None, "--total-timeout-seconds", min=1.0),
    out: Path | None = typer.Option(None, "--out"),
    allow_network: bool = typer.Option(False, "--allow-network"),
    allow_spend: bool = typer.Option(False, "--allow-spend"),
    max_usd: float | None = typer.Option(None, "--max-usd", min=0.0),
    show_answers: bool = typer.Option(False, "--show-answers"),
) -> None:
    """Score tasks; mock is default, while local runs use offline loopback inference."""
    try:
        tasks = load_tasks(run)
        if task_id:
            by_id = {task.task_id: task for task in tasks}
            missing = sorted(set(task_id) - set(by_id))
            if missing:
                raise PidfactoryError(
                    "evaluation_task_missing",
                    "Requested task ID is not in this run.",
                    {"task_ids": missing},
                )
            if len(task_id) != len(set(task_id)):
                raise PidfactoryError("duplicate_task_id", "Specify each --task-id only once.")
            tasks = [by_id[value] for value in task_id]
        eval_dir = out or (run / "evaluations" / provider)
        if provider == "mock":
            adapter: EvaluationAdapter = MockAdapter()
        elif provider == "local":
            if (
                model_file is None
                or mmproj is None
                or not model.strip()
                or not model_revision
                or not model_license
                or not weight_quantization
                or not projector_quantization
            ):
                raise PidfactoryError(
                    "local_model_provenance_required",
                    "Local inference requires model/projector paths, model ID, revision, license, and both quantization labels.",
                )
            adapter = LocalLlamaServerAdapter(
                executable=llama_server or "llama-server",
                model_path=model_file,
                mmproj_path=mmproj,
                log_path=eval_dir / "llama-server.log",
                device=gpu_device,
                gpu_layers=gpu_layers,
                context_size=context_size,
                batch_size=batch_size,
                ubatch_size=ubatch_size,
                flash_attention=flash_attention,
                image_min_tokens=image_min_tokens,
                mtmd_batch_max_tokens=mtmd_batch_max_tokens,
                max_requests_per_server=max_requests_per_server,
                disable_obs_vulkan_capture=disable_obs_vulkan_capture,
                disable_vulkan_implicit_layers=disable_vulkan_implicit_layers,
                vulkan_loader_debug=vulkan_loader_debug,
                request_timeout=request_timeout,
                model_name=model,
                model_revision=model_revision,
                model_license=model_license,
                weight_quantization=weight_quantization,
                projector_quantization=projector_quantization,
                input_condition=input_condition,
                prompt_version=prompt_version,
                temperature=temperature,
                seed=seed,
                max_tokens=max_tokens if max_tokens is not None else 96,
            )
        elif provider in {"openai", "gemini"}:
            if temperature != 0.0:
                raise ProviderError(
                    "provider_settings_invalid",
                    "Cloud smoke adapters do not accept --temperature; use documented model defaults.",
                )
            if provider == "openai" and (not allow_network or not allow_spend):
                raise ProviderError(
                    "live_provider_not_permitted",
                    "OpenAI calls require --allow-network and --allow-spend; --max-usd is optional.",
                )
            if provider == "gemini" and (not allow_network or allow_spend or max_usd is not None):
                raise ProviderError(
                    "free_tier_settings_invalid",
                    "Gemini 3 smoke mode is Free-Tier-only: use --allow-network without --allow-spend or --max-usd.",
                )
            if provider == "gemini" and reasoning_effort != "low":
                raise ProviderError(
                    "provider_settings_invalid",
                    "--reasoning-effort applies only to OpenAI; Gemini uses its documented provider default.",
                )
            _load_project_env()
            if provider == "openai":
                api_key = os.environ.get("OPENAI_API_KEY", "")
                if not api_key.strip():
                    raise PidfactoryError(
                        "provider_credentials_missing",
                        "Set OPENAI_API_KEY in .env or the process environment.",
                    )
                adapter = OpenAIResponsesAdapter(
                    model=model,
                    api_key=api_key,
                    allow_network=allow_network,
                    allow_spend=allow_spend,
                    max_usd=max_usd,
                    request_timeout=request_timeout,
                    reasoning_effort=reasoning_effort,
                    max_tokens=max_tokens,
                )
            else:
                api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")
                if not api_key.strip():
                    raise PidfactoryError(
                        "provider_credentials_missing",
                        "Set GEMINI_API_KEY (or GOOGLE_API_KEY) in .env or the process environment.",
                    )
                adapter = GeminiGenerateContentAdapter(
                    model=model,
                    api_key=api_key,
                    allow_network=allow_network,
                    allow_spend=allow_spend,
                    max_usd=max_usd,
                    request_timeout=request_timeout,
                    max_tokens=max_tokens,
                )
        else:
            raise PidfactoryError(
                "provider_unsupported",
                "Supported providers are mock, local, openai, and gemini.",
                {"provider": provider},
            )
        try:
            result: EvaluationResult = evaluate_tasks(
                tasks,
                out_dir=eval_dir,
                adapter=adapter,
                run_dir=run,
                max_usd=max_usd,
                include_pairs=include_pairs,
                pair_ids=pair_id if pair_id else None,
                resume=resume,
                retry_errors=retry_errors,
                total_timeout_seconds=total_timeout_seconds,
            )
        finally:
            if isinstance(adapter, LocalLlamaServerAdapter):
                adapter.close()
        pair_metrics = result.metrics["pairs"]
        report_root = run / "evaluations"
        report_dirs = (
            sorted(path for path in report_root.iterdir() if path.is_dir())
            if report_root.is_dir()
            else []
        )
        if eval_dir not in report_dirs:
            report_dirs.append(eval_dir)
        report_index = build_report(run, eval_dirs=report_dirs)
        console.print(
            f"Evaluation label={result.metrics['label']} model={result.metrics['model']} "
            f"scored={result.metrics['denominators']['scored']} "
            f"accuracy={result.metrics['accuracy_scored']} -> {eval_dir}"
        )
        console.print(
            f"Paired scoring: pairs={pair_metrics['pairs_total']} "
            f"scorable={pair_metrics['pairs_scorable']} "
            f"relation_accuracy={pair_metrics['relation_accuracy']} "
            f"strict_pair_accuracy={pair_metrics['strict_pair_accuracy']}"
        )
        console.print(f"Results report -> {report_index}")
        if show_answers:
            console.print_json(data={"records": result.records})
    except PidfactoryError as exc:
        _fail(exc)


@app.command(name="analyze-diversity")
def analyze_diversity(run: Path = typer.Option(Path("runs/sample"), "--run")) -> None:
    """Distinguish tag-renamed graphs from genuinely distinct topologies."""
    try:
        tasks = load_tasks(run)
        graphs: list[DiagramGraph] = []
        graph_hashes: list[str] = []
        representative_ids: list[str] = []
        for task in tasks:
            graph_path = run / "graphs" / f"{task.diagram_id}.json"
            if not graph_path.is_file():
                raise PidfactoryError(
                    "graph_missing",
                    f"Missing saved graph for {task.task_id}.",
                    {"path": str(graph_path)},
                )
            graphs.append(
                DiagramGraph.model_validate(json.loads(graph_path.read_text(encoding="utf-8")))
            )
            graph_hashes.append(str(task.provenance.get("graph_hash", "")))
            representative_ids.append(task.task_id)
        summary = diversity_summary(
            graphs, graph_hashes=graph_hashes, representative_ids=representative_ids
        )
        output = {
            "run_dir_name": run.name,
            "tasks_analyzed": len(tasks),
            **summary,
        }
        (run / "diversity.json").write_text(
            json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
        )
        console.print_json(data=output)
    except PidfactoryError as exc:
        _fail(exc)


@app.command(name="screen-shortcuts")
def screen_shortcuts_command(run: Path = typer.Option(Path("runs/sample"), "--run")) -> None:
    """Screen all scored tasks (main and pair variants) for answer leakage."""
    try:
        summary = screen_shortcuts([*load_tasks(run), *load_pair_tasks(run)])
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        _fail(PidfactoryError("shortcut_screen_failed", str(exc), {"detail": type(exc).__name__}))
        return
    (run / "shortcuts.json").write_text(
        json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )
    console.print_json(data=summary)


@app.command()
def report(
    run: Path = typer.Option(Path("runs/sample"), "--run"),
    out: Path | None = typer.Option(None, "--out"),
    evaluation_dir: list[Path] = typer.Option(
        [], "--evaluation-dir", help="Additional evaluation output directory; repeatable."
    ),
) -> None:
    """Create a local static HTML/JSON/CSV report."""
    try:
        eval_root = run / "evaluations"
        discovered = (
            sorted(path for path in eval_root.iterdir() if path.is_dir())
            if eval_root.is_dir()
            else []
        )
        eval_dirs = list(dict.fromkeys([*discovered, *evaluation_dir]))
        index = build_report(run, eval_dirs=eval_dirs, out_dir=out)
        console.print(f"Report written to {index}")
    except PidfactoryError as exc:
        _fail(exc)


@app.command()
def demo(
    offline: bool = typer.Option(True, "--offline/--no-offline"),
    seed: int = typer.Option(42, "--seed", min=0),
    out: Path = typer.Option(Path("runs/demo"), "--out"),
    count: int = typer.Option(12, "--count", min=1),
) -> None:
    """Run generation, validation, mock scoring, and reporting end to end."""
    if not offline:
        _fail(PidfactoryError("offline_only_demo", "The demo command is offline-only by design."))
    try:
        cfg = load_config(None, seed=seed, count=count, output_dir=str(out))
        result = generate_run(cfg, out)
        console.print(f"[cyan]Generation[/cyan] accepted={result.manifest['counts']['accepted']}")
        validate_impl(run=out)
        eval_dir = out / "evaluations" / "mock"
        evaluate_impl(run=out, out=eval_dir)
        build_report(out, eval_dirs=[eval_dir])
        console.print(f"[green]DEMO COMPLETE[/green] — offline, mock only -> {out}")
    except PidfactoryError as exc:
        _fail(exc)


@app.command(name="self-test")
def self_test() -> None:
    """Run targeted offline smoke, seed replay, and render checks."""
    try:
        from pidfactory.layout.routing import build_geometry
        from pidfactory.render import render_png, render_svg

        checked: list[str] = []
        for pattern in LEGACY_PATTERNS:
            graph = compose_graph(pattern, seed=42, attempt_index=0)
            geometry = build_geometry(graph, svg_width=1200, svg_height=750, font_size=14)
            svg1 = render_svg(graph, geometry, svg_width=1200, svg_height=750, font_size=14)
            graph2 = compose_graph(pattern, seed=42, attempt_index=0)
            geometry2 = build_geometry(graph2, svg_width=1200, svg_height=750, font_size=14)
            svg2 = render_svg(graph2, geometry2, svg_width=1200, svg_height=750, font_size=14)
            if svg1 != svg2:
                raise PidfactoryError("replay_failed", f"Seed replay mismatch for {pattern.value}.")
            png = render_png(svg1, width=1600, height=1000)
            if png[:8] != b"\x89PNG\r\n\x1a\n":
                raise PidfactoryError("render_failed", f"Invalid PNG for {pattern.value}.")
            checked.append(pattern.value)
        if importlib.util.find_spec("pytest") is None:
            console.print("[yellow]pytest not installed; smoke checks only[/yellow]")
        console.print(f"[green]SELF-TEST PASS[/green] — patterns: {', '.join(checked)}")
    except PidfactoryError as exc:
        _fail(exc)


def validate_impl(run: Path) -> dict[str, Any]:
    """Callable validation core reused by the CLI and demo."""
    verification = verify_run(run)
    report = _verification_report(run, verification)
    _write_validation_report(run, report)
    if not verification.ok:
        raise PidfactoryError(
            "validation_failed",
            "Saved-run verification found failures.",
            {"count": len(verification.failures)},
            exit_code=3,
        )
    return report


def evaluate_impl(run: Path, out: Path) -> EvaluationResult:
    """Callable mock evaluation core reused by the CLI and demo."""
    return evaluate_tasks(
        load_tasks(run),
        out_dir=out,
        adapter=MockAdapter(),
        run_dir=run,
    )


def main() -> None:
    """Console entry point."""
    app()


__all__ = ["app", "main"]
