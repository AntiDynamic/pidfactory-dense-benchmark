"""Local, static benchmark reports with explicit mock-data labeling."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any

from pidfactory.errors import ValidationError
from pidfactory.evaluate import REAL_MODEL_LABELS
from pidfactory.shortcuts import screen_shortcuts
from pidfactory.tasks import load_manifest, load_pair_tasks, load_tasks


def _load_metrics(eval_dirs: list[Path]) -> list[dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    for eval_dir in eval_dirs:
        path = eval_dir / "metrics.json"
        if not path.is_file():
            continue
        loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        metrics.append(loaded)
    return metrics


def _gallery_rows(run_dir: Path, tasks: list[Any], limit: int = 8) -> str:
    rows: list[str] = []
    for task in tasks[:limit]:
        image = task.image_ref.replace("\\", "/")
        relative = "../" + image if not image.startswith("..") else image
        rows.append(
            "<tr>"
            f"<td><a href='{html.escape(relative)}'><img src='{html.escape(relative)}' "
            "alt='generated schematic' width='280'></a></td>"
            f"<td>{html.escape(str(task.task_id))}</td>"
            f"<td>{html.escape(str(task.question_family))}</td>"
            f"<td>{html.escape(str(task.question))}</td>"
            f"<td>{html.escape(str(task.answer))}</td>"
            f"<td>{html.escape(str(task.provenance.get('graph_hash', ''))[:12])}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _metrics_rows(metrics: list[dict[str, Any]]) -> str:
    rows: list[str] = []
    for item in metrics:
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(item.get('label')))}</td>"
            f"<td>{html.escape(str(item.get('model')))}</td>"
            f"<td>{item.get('denominators', {}).get('scored', 0)}</td>"
            f"<td>{_fmt(item.get('accuracy_scored'))}</td>"
            f"<td>{_fmt(item.get('macro_family_accuracy'))}</td>"
            f"<td>{item.get('state_counts', {}).get('abstain', 0)}</td>"
            f"<td>{item.get('state_counts', {}).get('invalid_response', 0)}</td>"
            f"<td>{item.get('state_counts', {}).get('request_error', 0)}</td>"
            f"<td>{item.get('total_estimated_cost_usd', 0)}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _read_records(eval_dir: Path, name: str) -> list[dict[str, Any]]:
    path = eval_dir / name
    if not path.is_file():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _shown_answer(record: dict[str, Any] | None) -> str:
    if record is None:
        return "Not evaluated"
    state = str(record.get("state", "unknown"))
    if state == "request_error":
        details = record.get("performance", {})
        return f"Request error: {details.get('request_error_code', 'unknown')}"
    if state == "not_run":
        return "Not run"
    value = record.get("parsed_answer")
    if value is None and record.get("raw_response"):
        try:
            raw = json.loads(str(record["raw_response"]))
            value = raw.get("answer") if isinstance(raw, dict) else None
        except json.JSONDecodeError:
            value = None
    answer = (
        "ABSTAIN" if state == "abstain" else ("No valid answer" if value is None else str(value))
    )
    return f"{answer} · {state.replace('_', ' ')}"


def _task_result_rows(tasks: list[Any], eval_dirs: list[Path]) -> str:
    evaluations = []
    for path in eval_dirs:
        metrics = _load_metrics([path])
        if metrics:
            evaluations.append(
                (
                    str(metrics[0].get("model") or metrics[0].get("label") or path.name),
                    {
                        str(record.get("task_id")): record
                        for record in _read_records(path, "responses.jsonl")
                    },
                )
            )
    model_headers = "".join(f"<th>{html.escape(model)}</th>" for model, _ in evaluations)
    rows: list[str] = []
    for task in tasks:
        image = "../" + task.image_ref.replace("\\", "/")
        answers = "".join(
            f"<td>{html.escape(_shown_answer(records.get(task.task_id)))}</td>"
            for _, records in evaluations
        )
        rows.append(
            "<tr>"
            f"<td><a href='{html.escape(image)}'><img class='task-thumb' src='{html.escape(image)}' alt='P&ID for {html.escape(task.task_id)}'></a></td>"
            f"<td><code>{html.escape(task.task_id)}</code><br>{html.escape(str(task.question_family))}</td>"
            f"<td>{html.escape(str(task.question))}</td>"
            f"<td><strong>{html.escape(str(task.answer))}</strong></td>"
            f"{answers}</tr>"
        )
    return (
        f"<tr><th>Image</th><th>Task</th><th>Question</th><th>Reference</th>{model_headers}</tr>"
        + "\n".join(rows)
    )


def _pair_comparison_cards(run_dir: Path, tasks: list[Any], eval_dirs: list[Path]) -> str:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        return "<p>No pair manifest is available.</p>"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    declared = [item for item in manifest.get("pairs", []) if isinstance(item, dict)]
    bases = {task.task_id: task for task in tasks}
    variants = {task.task_id: task for task in load_pair_tasks(run_dir)}
    evaluations = []
    for path in eval_dirs:
        metrics = _load_metrics([path])
        if not metrics:
            continue
        base_records = {
            str(item.get("task_id")): item for item in _read_records(path, "responses.jsonl")
        }
        variant_records = {
            str(item.get("task_id")): item for item in _read_records(path, "pair_responses.jsonl")
        }
        evaluations.append(
            (
                str(metrics[0].get("model") or metrics[0].get("label") or path.name),
                base_records,
                variant_records,
            )
        )
    cards: list[str] = []
    for pair in declared:
        base = bases.get(str(pair.get("base_task_id", "")))
        variant = variants.get(str(pair.get("variant_task_id", "")))
        if base is None or variant is None:
            continue
        panels = []
        for title, task in (("A — Original", base), ("B — Related variant", variant)):
            image = "../" + task.image_ref.replace("\\", "/")
            panels.append(
                f"<article class='diagram-panel'><h3>{title}</h3>"
                f"<a href='{html.escape(image)}'><img src='{html.escape(image)}' alt='{title} P&ID image'></a>"
                f"<p class='reference'>Reference answer: <strong>{html.escape(str(task.answer))}</strong></p></article>"
            )
        model_rows = []
        for model, base_records, variant_records in evaluations:
            model_rows.append(
                "<tr>"
                f"<th>{html.escape(model)}</th>"
                f"<td>{html.escape(_shown_answer(base_records.get(base.task_id)))}</td>"
                f"<td>{html.escape(_shown_answer(variant_records.get(variant.task_id)))}</td>"
                "</tr>"
            )
        table = (
            "<table class='answer-table'><tr><th>Model</th><th>Original prediction</th>"
            "<th>Variant prediction</th></tr>" + "".join(model_rows) + "</table>"
            if model_rows
            else "<p class='muted'>No model has evaluated this pair yet.</p>"
        )
        cards.append(
            "<section class='pair-card'>"
            f"<div class='pair-heading'><span>{html.escape(str(pair.get('pair_type', 'matched pair')).replace('_', ' '))}</span>"
            f"<code>{html.escape(str(pair.get('pair_id', '')))}</code></div>"
            f"<p class='pair-question'>{html.escape(base.question)}</p>"
            f"<div class='diagram-grid'>{''.join(panels)}</div>{table}</section>"
        )
    return "".join(cards) if cards else "<p>No complete matched image pairs are available.</p>"


def _fmt(value: object) -> str:
    if value is None:
        return "n/a"
    return f"{float(str(value)):.3f}"


def _family_rows(quota: dict[str, Any]) -> str:
    targets = quota.get("targets", {}) if isinstance(quota, dict) else {}
    achieved = quota.get("achieved", {}) if isinstance(quota, dict) else {}
    if not isinstance(targets, dict) or not isinstance(achieved, dict) or not targets:
        return "<tr><td colspan='4'>No balanced quota was configured for this run.</td></tr>"
    rows: list[str] = []
    for family in sorted(set(targets) | set(achieved)):
        target = int(targets.get(family, 0))
        actual = int(achieved.get(family, 0))
        met = "yes" if actual >= target else "no"
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(family))}</td>"
            f"<td>{target}</td><td>{actual}</td><td>{met}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _pair_details(eval_dirs: list[Path]) -> tuple[str, dict[str, Any] | None]:
    """Read per-pair contract results from the first evaluation that saved them."""
    for eval_dir in eval_dirs:
        path = eval_dir / "pair_scores.jsonl"
        if not path.is_file():
            continue
        scores = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        rows = [
            "<tr>"
            f"<td>{html.escape(str(item.get('pair_id', '')))}</td>"
            f"<td>{html.escape(str(item.get('pair_type', '')))}</td>"
            f"<td>{html.escape(str(item.get('expected_relation', '')))}</td>"
            f"<td>{html.escape(str(item.get('predicted_relation', '')))}</td>"
            f"<td>{'yes' if item.get('both_correct') else 'no'}</td>"
            f"<td>{'yes' if item.get('pair_correct') else 'no'}</td>"
            "</tr>"
            for item in scores
        ]
        metrics_path = eval_dir / "pair_metrics.json"
        metrics = (
            json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.is_file() else None
        )
        if rows:
            return "\n".join(rows), metrics
    return "<tr><td colspan='6'>No pair scoring artifacts found.</td></tr>", None


_UNTESTED_CLAIMS = (
    "No human visual sign-off of rendered diagrams has been recorded.",
    "No live provider model was called.",
    "No independent machine-vision proof of rendered geometry exists; automated SVG/PNG checks are structural only.",
    "No ISO, ISA or DEXPI standard compliance, process-safety or industrial-deployment claim is made.",
    "Difficulty factors are a structural proxy derived from the synthetic graph, not calibrated human or model difficulty.",
)


def _difficulty_proxy(tasks: list[Any]) -> dict[str, Any]:
    """Describe the oracle factor distribution as a structural proxy only."""
    factors: dict[str, list[int]] = {}
    for task in tasks:
        for key, value in task.difficulty.items():
            if isinstance(value, int):
                factors.setdefault(key, []).append(value)
    summary = {
        key: {
            "min": min(values),
            "max": max(values),
            "mean": round(sum(values) / len(values), 3),
        }
        for key, values in sorted(factors.items())
        if values
    }
    return {
        "claim": "structural difficulty proxy from graph and question features",
        "not_calibrated_human_or_model_difficulty": True,
        "factors": summary,
    }


def build_report(run_dir: Path, *, eval_dirs: list[Path], out_dir: Path | None = None) -> Path:
    """Create report/index.html plus machine-readable summaries."""
    report_dir = out_dir or (run_dir / "report")
    report_dir.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(run_dir)
    tasks = load_tasks(run_dir)
    metrics_list = _load_metrics(eval_dirs)
    counts = manifest.get("counts", {})
    diversity = manifest.get("diversity", {})
    environment = manifest.get("environment", {})
    quota = manifest.get("family_quota", {})
    family_html = _family_rows(quota)
    pair_html, pair_metrics = _pair_details(eval_dirs)
    shortcut = screen_shortcuts([*tasks, *load_pair_tasks(run_dir)])
    difficulty_proxy = _difficulty_proxy(tasks)
    difficulty_rows = "\n".join(
        f"<tr><td>{html.escape(key)}</td><td>{item['min']}</td><td>{item['max']}</td>"
        f"<td>{item['mean']}</td></tr>"
        for key, item in difficulty_proxy["factors"].items()
    )
    shortcut_rows = (
        "\n".join(
            f"<tr><td>{html.escape(str(item['code']))}</td>"
            f"<td>{html.escape(str(item['task_id']))}</td>"
            f"<td>{html.escape(str(item['detail']))}</td></tr>"
            for item in shortcut["findings"]
        )
        or "<tr><td colspan='3'>No shortcut flags detected.</td></tr>"
    )
    validation_path = run_dir / "validation_report.json"
    validation_ok = None
    if validation_path.is_file():
        validation_ok = bool(json.loads(validation_path.read_text(encoding="utf-8")).get("ok"))
    validation_text = "not run" if validation_ok is None else ("pass" if validation_ok else "fail")

    metrics_html = _metrics_rows(metrics_list)
    if not metrics_html:
        metrics_html = "<tr><td colspan='9'>No evaluation artifacts found.</td></tr>"
    labels = sorted({str(item.get("label", "")) for item in metrics_list})
    is_mock_only = bool(labels) and labels == ["MOCK"]
    real_models = sorted(
        {
            str(item.get("model"))
            for item in metrics_list
            if item.get("label") in REAL_MODEL_LABELS and item.get("model")
        }
    )
    if is_mock_only:
        evaluation_banner = (
            "<strong>MOCK DATA / OFFLINE DEMO.</strong> No real multimodal models were "
            "evaluated in this run. Mock labels below are deterministic fake responses "
            "used only to exercise the scoring pipeline."
        )
    elif real_models:
        evaluation_banner = (
            "<strong>REAL MODEL INFERENCE.</strong> Evaluation rows are individually "
            "labeled by inference mode/provider; inspect model-specific evidence and sample sizes."
        )
    else:
        evaluation_banner = "<strong>NO MODEL EVALUATION ARTIFACTS.</strong>"
    untested_claims = list(_UNTESTED_CLAIMS)
    if not real_models:
        untested_claims.insert(1, "No real multimodal model was evaluated in this run.")
    else:
        untested_claims.insert(
            1,
            "No remote paid-provider evaluation was performed unless an OpenAI or Gemini provider row is present.",
        )
    if any(item.get("label") == "MOCK" for item in metrics_list):
        untested_claims.append("MOCK scores are deterministic pipeline checks, not model results.")

    body = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PIDFactory benchmark report</title>
<style>
body {{ font-family: Inter, ui-sans-serif, system-ui, sans-serif; margin: 2rem auto; max-width: 1500px; padding: 0 1rem; color: #e8edf4; background: #101316; }}
.banner {{ background: #332914; border: 1px solid #92702c; padding: 1rem; border-radius: 12px; }}
table {{ border-collapse: collapse; margin: 1rem 0; width: 100%; }}
th, td {{ border: 1px solid #303941; padding: 0.65rem; text-align: left; vertical-align: top; }}
th {{ background: #1c2228; }}
code {{ background: #20272d; padding: 0.1rem 0.3rem; border-radius: 4px; }}
.small, .muted {{ font-size: 0.88rem; color: #aab4be; }}
h1, h2 {{ letter-spacing: -.025em; }}
a {{ color: #52c7bd; }}
.task-thumb {{ width: 230px; max-height: 130px; object-fit: contain; background: #171b1f; border-radius: 8px; }}
.pair-card {{ border: 1px solid #323a40; border-radius: 16px; background: #171b1f; padding: 1.25rem; margin: 1.2rem 0; }}
.pair-heading {{ display: flex; justify-content: space-between; text-transform: uppercase; letter-spacing: .08em; color: #55c8bd; font-size: .8rem; }}
.pair-question {{ font-size: 1.15rem; font-weight: 650; margin: 1rem 0; }}
.diagram-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }}
.diagram-panel {{ min-width: 0; }}
.diagram-panel h3 {{ margin-bottom: .5rem; }}
.diagram-panel img {{ width: 100%; max-height: 520px; object-fit: contain; background: #0d1012; border-radius: 10px; }}
.reference {{ color: #aab4be; }}
.answer-table th:first-child {{ width: 20%; }}
@media (max-width: 760px) {{ .diagram-grid {{ grid-template-columns: 1fr; }} body {{ margin: 1rem auto; }} }}
</style>
</head>
<body>
<h1>PIDFactory visual benchmark report</h1>
<div class="banner">
{evaluation_banner}
</div>
<h2>Run summary</h2>
<ul>
<li>Generator version: <code>{html.escape(str(manifest.get("generator_version")))}</code></li>
<li>Attempts: {counts.get("attempts", 0)} / max {counts.get("max_attempts", 0)}</li>
<li>Accepted: {counts.get("accepted", 0)}; rejected: {counts.get("rejected", 0)}</li>
<li>Distinct graphs: {diversity.get("distinct_graphs", 0)}; families: {diversity.get("distinct_question_families", 0)}; patterns: {diversity.get("distinct_patterns", 0)}</li>
<li>Tag-distinct: {diversity.get("tag_distinct_graph_count", 0)}; typed-topology-distinct: {diversity.get("topology_distinct_graph_count", 0)}</li>
<li>Saved-run validation: <code>{validation_text}</code></li>
<li>Semantic hash: <code>{manifest.get("canonical", {}).get("semantic_hash", "")}</code></li>
<li>Python: {html.escape(str(environment.get("python", "")))}; platform: {html.escape(str(environment.get("platform", "")))}</li>
</ul>
<h2>Question family quota</h2>
<table><tr><th>Family</th><th>Target</th><th>Achieved</th><th>Met</th></tr>
{family_html}
</table>
<h2>Rejection reasons</h2>
<table><tr><th>Code</th><th>Count</th></tr>
{"".join(f"<tr><td><code>{html.escape(str(code))}</code></td><td>{number}</td></tr>" for code, number in sorted(counts.get("reject_reason_counts", {}).items()))}
</table>
<h2>Evaluation (each row is labeled by execution mode)</h2>
<table>
<tr><th>Label</th><th>Model</th><th>Scored</th><th>Accuracy</th><th>Macro family</th><th>Abstain</th><th>Invalid</th><th>Request error</th><th>Cost USD</th></tr>
{metrics_html}
</table>
<h2>Model answers for every main question</h2>
<p class="small">Predictions below come from saved provider responses. Request errors, abstentions and invalid outputs remain visible; they are not converted into answers.</p>
<div style="overflow-x:auto"><table class="answer-table">
{_task_result_rows(tasks, eval_dirs)}
</table></div>
<h2>Matched diagram comparisons</h2>
<p class="small">Each card uses the actual saved PNGs and shows each model's prediction on both members. Reference answers are included for review.</p>
{_pair_comparison_cards(run_dir, tasks, eval_dirs)}
<h2>Paired scoring contract</h2>
<p class="small">Layout pairs require an equal answer; topology counterfactuals require a different answer.</p>
<table>
<tr><th>Pair</th><th>Type</th><th>Expected</th><th>Predicted</th><th>Both correct</th><th>Strict pair correct</th></tr>
{pair_html}
</table>
<ul>
<li>Pairs scored: {pair_metrics.get("pairs_total", 0) if pair_metrics else 0}</li>
<li>Relation accuracy: {_fmt(pair_metrics.get("relation_accuracy")) if pair_metrics else "n/a"}</li>
<li>Strict pair accuracy: {_fmt(pair_metrics.get("strict_pair_accuracy")) if pair_metrics else "n/a"}</li>
</ul>
<h2>Difficulty proxy and shortcut screen</h2>
<p class="small">Difficulty values are a structural proxy computed from the synthetic
graph and question demands. They are not calibrated human or model difficulty.
The no-image screen covers main tasks and scored pair variants and is necessary but not
sufficient evidence that visual reasoning is required.</p>
<table>
<tr><th>Factor</th><th>Min</th><th>Max</th><th>Mean</th></tr>
{difficulty_rows}
</table>
<table>
<tr><th>Shortcut flag</th><th>Task</th><th>Detail</th></tr>
{shortcut_rows}
</table>
<h2>Example gallery</h2>
<table>
<tr><th>Image</th><th>Task</th><th>Family</th><th>Question</th><th>Reference</th><th>Graph hash</th></tr>
{_gallery_rows(run_dir, tasks)}
</table>
<h2>Scope and limitations</h2>
<p>
These drawings are original synthetic schematics for visual-reasoning benchmarking.
They are <strong>not</strong> engineering designs, and no claim of industrial safety,
standard certification, or operational validity is made. Line styles, glyphs and
legend are project-owned conventions. Signal lines never create process paths.
Automated geometry checks cannot certify human legibility; manual visual audit of
representative images is still required. Mock scores are pipeline checks, not model results.
</p>
<h3>Untested / unimplemented claims</h3>
<ul>
{"".join(f"<li>{html.escape(claim)}</li>" for claim in untested_claims)}
</ul>
<p class="small">Report generated locally from saved artifacts; no network access or credentials are used.</p>
</body>
</html>
"""
    (report_dir / "index.html").write_text(body, encoding="utf-8")

    summary = {
        "label": labels[0] if len(labels) == 1 else "MIXED" if labels else "NONE",
        "manifest_counts": counts,
        "diversity": diversity,
        "family_quota": quota,
        "saved_run_validation_ok": validation_ok,
        "pair_metrics": pair_metrics,
        "difficulty_proxy": difficulty_proxy,
        "shortcut_screen": shortcut,
        "untested_or_unimplemented_claims": untested_claims,
        "metrics": metrics_list,
        "tasks": [
            {
                "task_id": task.task_id,
                "image_ref": task.image_ref,
                "question_family": task.question_family,
                "answer": task.answer,
                "graph_hash": task.provenance.get("graph_hash"),
            }
            for task in tasks
        ],
        "real_models_evaluated": len(real_models),
        "real_model_names": real_models,
    }
    (report_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2),
        encoding="utf-8",
    )
    with (report_dir / "tasks.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["task_id", "image_ref", "question_family", "answer", "graph_hash"])
        for task in tasks:
            writer.writerow(
                [
                    task.task_id,
                    task.image_ref,
                    task.question_family,
                    task.answer,
                    task.provenance.get("graph_hash"),
                ]
            )

    if not tasks:
        raise ValidationError("empty_report", "Run contains no accepted tasks.")
    return report_dir / "index.html"
