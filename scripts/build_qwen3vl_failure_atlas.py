"""Build an owner-view visual atlas from real model outputs and the local answer key."""

from __future__ import annotations

import argparse
import html
import json
from collections import Counter
from pathlib import Path
from typing import Any

CONDITIONS = ("image_question", "graph_question", "question_only")
MODELS = ("2b", "4b")


def _jsonl(path: Path) -> list[dict[str, Any]]:
    values = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    if any(not isinstance(value, dict) for value in values):
        raise ValueError(f"non-object record in {path}")
    return values


def _display(record: dict[str, Any] | None) -> str:
    if record is None:
        return "<span class=muted>not run</span>"
    answer = record.get("answer")
    parsed = record.get("parsed_json")
    parsed_answer = parsed.get("answer") if isinstance(parsed, dict) else None
    safe_answer = html.escape(json.dumps(answer, ensure_ascii=False))
    safe_parsed = html.escape(json.dumps(parsed_answer, ensure_ascii=False))
    raw = html.escape(str(record.get("raw_response", "")))
    status = html.escape(str(record.get("status", "unknown")))
    return (
        f"<b>{status}</b><br>normalized={safe_answer}<br>parsed={safe_parsed}"
        f"<details><summary>raw response</summary><pre>{raw}</pre></details>"
    )


def build_atlas(
    *, package_root: Path, owner_key_path: Path, run_root: Path, out: Path
) -> dict[str, Any]:
    owner_key = json.loads(owner_key_path.read_text(encoding="utf-8"))
    owner_by_condition = {
        condition: {
            row["request_id"]: row
            for row in owner_key["packages"]
            if row["input_condition"] == condition
        }
        for condition in CONDITIONS
    }
    request_by_condition: dict[str, dict[str, dict[str, Any]]] = {}
    for condition in CONDITIONS:
        request_rows = _jsonl(package_root / condition / "requests.jsonl")
        request_by_condition[condition] = {row["request_id"]: row for row in request_rows}

    prediction_by_condition: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    for model in MODELS:
        prediction_by_condition[model] = {}
        for condition in CONDITIONS:
            rows = _jsonl(run_root / model / "development_v2" / f"{condition}.jsonl")
            prediction_by_condition[model][condition] = {row["request_id"]: row for row in rows}

    joined: dict[tuple[str, str], dict[str, Any]] = {}
    for condition in CONDITIONS:
        for request_id, owner in owner_by_condition[condition].items():
            state_key = json.dumps(owner["state"], sort_keys=True, separators=(",", ":"))
            key = (str(owner["family_id"]), state_key)
            item = joined.setdefault(key, {"owner": owner, "records": {}, "request_ids": {}})
            request = request_by_condition[condition].get(request_id)
            if request is None:
                raise ValueError(f"owner key request {request_id} is missing from {condition}")
            item["records"][condition] = request
            item["request_ids"][condition] = request_id

    counts: Counter[str] = Counter()
    rows_html: list[tuple[int, str]] = []
    for (_family_id, _state_key), item in joined.items():
        image_request_id = item["request_ids"]["image_question"]
        image_request = item["records"]["image_question"]
        image_file = image_request.get("image_file")
        if not isinstance(image_file, str):
            raise ValueError("image request is missing its image_file")
        image_src = (
            "../diagnostic_v3_2026-12-01/family_inference_inputs_v1/image_question/"
            + html.escape(image_file)
        )
        prompt = html.escape(str(image_request["question"]))
        expected = bool(item["owner"]["answer"])
        status_cells: list[str] = []
        failure_count = 0
        for model in MODELS:
            for condition in CONDITIONS:
                request_id = item["request_ids"][condition]
                prediction = prediction_by_condition[model][condition].get(request_id)
                counts[
                    f"{model}:{condition}:{prediction.get('status') if prediction else 'not_run'}"
                ] += 1
                if (
                    prediction is None
                    or prediction.get("status") != "ok"
                    or prediction.get("answer") is not expected
                ):
                    failure_count += 1
                status_cells.append(f"<td>{_display(prediction)}</td>")
        case_id = html.escape(image_request_id)
        row = (
            "<tr>"
            f'<td><a href="{image_src}" target="_blank" rel="noreferrer">'
            f'<img loading="lazy" src="{image_src}" alt="P&amp;ID {case_id}"></a>'
            f"<small>{case_id}</small></td>"
            f"<td>{prompt}<br><b>Reference: {str(expected).upper()}</b></td>"
            + "".join(status_cells)
            + "</tr>"
        )
        rows_html.append((failure_count, row))

    rows_html.sort(key=lambda value: (-value[0], value[1]))
    table_header = "".join(
        f"<th>{html.escape(model)} · {html.escape(condition)}</th>"
        for model in MODELS
        for condition in CONDITIONS
    )
    summary_rows = "".join(
        f"<li>{html.escape(label)}: {count}</li>" for label, count in sorted(counts.items())
    )
    document = f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Qwen3-VL development failure atlas</title>
<style>
body{{font:15px/1.45 system-ui,sans-serif;margin:1.5rem;color:#18212b}} table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #cbd5df;padding:.6rem;vertical-align:top}} th{{position:sticky;top:0;background:#eef3f8}}
td:first-child{{min-width:250px}} td:nth-child(2){{min-width:280px}} img{{width:240px;max-width:100%;height:auto;display:block}}
small,.muted{{color:#617080}} pre{{white-space:pre-wrap;overflow-wrap:anywhere;max-width:320px}} details{{margin-top:.35rem}}
</style>
<h1>Qwen3-VL development failure atlas</h1>
<p>Owner-view inspection of real outputs from four development families. Rows are ordered by the number of strict model-condition errors. Reference answers and model-facing IDs are shown for analysis; this is not a blind-review package.</p>
<p>Rows: {len(rows_html)}. One row represents a matched intervention state. The six response columns are separate evidence conditions and models.</p>
<h2>Observed record statuses</h2><ul>{summary_rows}</ul>
<table><thead><tr><th>Image and opaque case ID</th><th>Question and reference</th>{table_header}</tr></thead>
<tbody>{"".join(row for _, row in rows_html)}</tbody></table>
<p>These outputs support behavioral descriptions only. A wrong answer does not identify its internal cause. Independent review is pending.</p>
</html>
"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(document, encoding="utf-8")
    return {"rows": len(rows_html), "status_counts": dict(sorted(counts.items()))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            build_atlas(
                package_root=args.package_root,
                owner_key_path=args.owner_key,
                run_root=args.run_root,
                out=args.out,
            )
        )
    )


if __name__ == "__main__":
    main()
