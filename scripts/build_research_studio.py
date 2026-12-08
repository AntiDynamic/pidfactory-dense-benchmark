#!/usr/bin/env python3
"""Build an offline interactive viewer for the advanced candidate and historical scores.

The generated local studio includes the private answer mapping. Keep its output
local and do not publish or upload it as an answer-free evaluation package.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKAGE = ROOT / "docs/evidence/advanced_diagnostic_v1"
DEFAULT_OWNER = ROOT / "runs/advanced_diagnostic_v1_owner_key.private.json"
DEFAULT_HISTORICAL = ROOT / "docs/evidence/model_comparison_dev_v4/summary.json"
DEFAULT_OUT = ROOT / "runs/research_studio_v1"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def build_studio(
    package: Path,
    owner_key: Path,
    historical_summary: Path,
    output: Path,
) -> Path:
    """Create a local interactive gallery with actual tasks and archived results."""
    if output.exists():
        raise FileExistsError(f"refusing to overwrite output directory: {output}")
    manifest = _json(package / "manifest.json")
    owner = _json(owner_key)
    requests_bytes = (package / "requests.jsonl").read_bytes()
    if _sha(requests_bytes) != manifest["request_sha256"]:
        raise ValueError("advanced request file hash differs from its manifest")
    if _sha((package / "manifest.json").read_bytes()) != owner["suite_manifest_sha256"]:
        raise ValueError("private key is not paired with this package manifest")
    if _sha(requests_bytes) != owner["requests_sha256"]:
        raise ValueError("private key is not paired with this request file")

    requests = [json.loads(line) for line in requests_bytes.decode().splitlines() if line.strip()]
    owner_by_id = {record["request_id"]: record for record in owner["records"]}
    if len(requests) != len(owner_by_id) or {row["request_id"] for row in requests} != set(
        owner_by_id
    ):
        raise ValueError("request and private owner-key mappings do not join exactly")
    output.mkdir(parents=True)
    image_dir = output / "images"
    image_dir.mkdir()
    rows: list[dict[str, Any]] = []
    for request in requests:
        image_rel = Path(request["image"])
        if image_rel.is_absolute() or ".." in image_rel.parts:
            raise ValueError(f"unsafe request image path: {image_rel}")
        source_image = package / image_rel
        image_data = source_image.read_bytes()
        if _sha(image_data) != request["image_sha256"]:
            raise ValueError(f"image fingerprint mismatch: {request['request_id']}")
        shutil.copyfile(source_image, image_dir / image_rel.name)
        private = owner_by_id[request["request_id"]]
        rows.append(
            {
                "request_id": request["request_id"],
                "task_id": request["task_id"],
                "capability": private["capability"],
                "split": request["split"],
                "family_group": private["family_group"],
                "source_group": private["source_group"],
                "source_id": private["source_id"],
                "prompt": request["prompt"],
                "image": f"images/{image_rel.name}",
                "answer": private["answer"],
                "answer_type": private["answer_type"],
                "masked_proof": private.get("masked_proof"),
                "validation": private["source_validation"],
                "graph_valid": private.get("graph_valid"),
                "oracle_valid": private.get("oracle_valid"),
                "topology_class": private.get("typed_topology_class"),
            }
        )
    history = _json(historical_summary)
    (output / "studio-data.json").write_text(
        json.dumps(
            {
                "suite_manifest": manifest,
                "tasks": rows,
                "historical_model_summary": history,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )
    page = _html_page(len(rows), history)
    (output / "index.html").write_text(page, encoding="utf-8")
    return output / "index.html"


def _html_page(task_count: int, historical: dict[str, Any]) -> str:
    models = historical.get("models", {})
    model_count = len(models)
    request_count = historical.get("request_count", "unknown")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>PIDFactory Research Studio</title>
<style>
:root {{ color-scheme: light dark; --bg:#f3f5f8; --panel:#fff; --ink:#17212b; --muted:#526170; --line:#d4dce5; --accent:#176b87; --soft:#e5f2f6; }}
@media(prefers-color-scheme:dark) {{ :root {{ --bg:#10171d; --panel:#18232c; --ink:#edf4f8; --muted:#a9bbc6; --line:#354753; --accent:#75c6dc; --soft:#203b46; }} }}
* {{ box-sizing:border-box; }} body {{ margin:0; background:var(--bg); color:var(--ink); font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif; }}
header {{ padding:1.2rem clamp(1rem,4vw,3rem); background:var(--panel); border-bottom:1px solid var(--line); }} header h1 {{ margin:0; font-size:clamp(1.55rem,3vw,2.2rem); }} header p {{ margin:.35rem 0 0; color:var(--muted); max-width:75ch; }}
main {{ max-width:1440px; margin:auto; padding:1.2rem clamp(.8rem,3vw,2.4rem) 3rem; }} .notice {{ border-left:4px solid #bd7b16; background:var(--panel); padding:.8rem 1rem; margin-bottom:1rem; }}
.stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(155px,1fr)); gap:.7rem; margin:1rem 0; }} .stat,.panel {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:1rem; }} .stat strong {{ display:block; font-size:1.35rem; }} .stat span,.muted {{ color:var(--muted); }}
.toolbar {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:.8rem; background:var(--panel); padding:1rem; border:1px solid var(--line); border-radius:12px; margin:1rem 0; }} label {{ display:block; font-size:.9rem; font-weight:650; }} select,button {{ color:var(--ink); background:var(--panel); border:1px solid var(--line); border-radius:8px; min-height:44px; padding:.55rem .7rem; font:inherit; }} select {{ width:100%; margin-top:.3rem; }} button {{ cursor:pointer; }} button:hover {{ border-color:var(--accent); }} button:focus-visible,select:focus-visible {{ outline:3px solid var(--accent); outline-offset:2px; }}
.workspace {{ display:grid; grid-template-columns:minmax(250px,330px) minmax(0,1fr); gap:1rem; align-items:start; }} .list {{ max-height:74vh; overflow:auto; }} .task-button {{ text-align:left; width:100%; margin:.25rem 0; }} .task-button[aria-current=true] {{ background:var(--soft); border-color:var(--accent); }} .diagram {{ width:100%; height:auto; max-height:68vh; object-fit:contain; background:#fff; border:1px solid var(--line); border-radius:8px; }} .detail-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:.7rem; margin-top:1rem; }} .tag {{ display:inline-block; background:var(--soft); border-radius:20px; padding:.15rem .6rem; margin:.1rem .2rem .1rem 0; }} .answer {{ font-weight:750; font-size:1.15rem; }} .siblings {{ display:flex; flex-wrap:wrap; gap:.4rem; margin-top:.7rem; }} .table-wrap {{ overflow-x:auto; }} table {{ border-collapse:collapse; width:100%; margin-top:.5rem; }} th,td {{ border-bottom:1px solid var(--line); text-align:left; padding:.55rem; }} .section {{ margin-top:1.5rem; }} [hidden] {{ display:none!important; }}
@media(max-width:760px) {{ .workspace {{ grid-template-columns:1fr; }} .list {{ max-height:35vh; }} }}
</style>
</head>
<body>
<header><h1>PIDFactory Research Studio</h1><p>Offline exploration of real generated diagrams, intervention families, evidence certificates and archived model aggregates.</p></header>
<main>
<div class="notice"><strong>Development candidate.</strong> The 63 advanced requests have not been model-evaluated or independently human-reviewed. This local studio reveals owner-key answers for inspection and must not be distributed as an answer-free inference package. Historical model results below are from an earlier four-graph-family benchmark.</div>
<section class="stats" aria-label="Dataset summary">
<div class="stat"><strong>{task_count}</strong><span>advanced candidate tasks</span></div><div class="stat"><strong>{model_count}</strong><span>historically evaluated configurations</span></div><div class="stat"><strong>{request_count}</strong><span>historical requests, prior benchmark</span></div><div class="stat"><strong>0</strong><span>new-set model runs</span></div>
</section>
<section class="toolbar" aria-label="Task filters">
<label>Capability<select id="capability"></select></label><label>Split<select id="split"><option value="all">All splits</option><option>development</option><option>holdout</option></select></label><label>Intervention family<select id="family"></select></label><label>Find task<input id="search" type="search" placeholder="Question or task ID" style="width:100%;min-height:44px;margin-top:.3rem;padding:.55rem .7rem;border:1px solid var(--line);border-radius:8px;font:inherit;background:var(--panel);color:var(--ink)"></label>
</section>
<section class="workspace" aria-label="Advanced task explorer">
<nav class="panel list" id="task-list" aria-label="Tasks"></nav>
<article class="panel" id="task-detail"><p>Select a task to inspect its diagram and validation evidence.</p></article>
</section>
<section class="section panel"><h2>Historical model results</h2><p class="muted">These are actual archived aggregates for the earlier 24-question, four-family benchmark. They are not results on this advanced candidate; aggregate rows are shown because per-request raw responses are not included in the consolidated comparison package.</p><div class="table-wrap"><table><thead><tr><th>Model</th><th>Image semantic accuracy</th><th>Graph semantic accuracy</th><th>Image complete families</th><th>Image pivotal pairs</th></tr></thead><tbody id="models"></tbody></table></div></section>
<footer class="section muted">All diagrams are synthetic benchmark artifacts, not engineering designs. The studio runs without network access or live model calls.</footer>
</main>
<script>
fetch('studio-data.json').then(r=>{{if(!r.ok)throw new Error('Could not load studio data');return r.json();}}).then(data=>{{
 const tasks=data.tasks, cap=document.querySelector('#capability'), split=document.querySelector('#split'), family=document.querySelector('#family'), search=document.querySelector('#search'), list=document.querySelector('#task-list'), detail=document.querySelector('#task-detail');
 const options=(el,vals,label)=>{{el.innerHTML='<option value="all">'+label+'</option>'+vals.map(v=>'<option>'+esc(v)+'</option>').join('');}};
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
 options(cap,[...new Set(tasks.map(t=>t.capability))].sort(),'All capabilities'); options(family,[...new Set(tasks.map(t=>t.family_group))].sort(),'All families');
 let selected=tasks[0]?.request_id;
 function matches(t){{return (cap.value==='all'||t.capability===cap.value)&&(split.value==='all'||t.split===split.value)&&(family.value==='all'||t.family_group===family.value)&&(!search.value||(`${{t.task_id}} ${{t.prompt}}`).toLowerCase().includes(search.value.toLowerCase()));}}
 function renderList(){{const items=tasks.filter(matches);list.innerHTML=items.length?items.map(t=>`<button class="task-button" data-id="${{esc(t.request_id)}}" aria-current="${{t.request_id===selected}}"><strong>${{esc(t.task_id)}}</strong><br><span class="muted">${{esc(t.capability)}} · ${{esc(t.split)}}</span></button>`).join(''):'<p class="muted">No tasks match these filters.</p>';list.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{{selected=b.dataset.id;renderList();renderDetail();}}));if(!items.some(t=>t.request_id===selected)){{selected=items[0]?.request_id;renderDetail();}}}}
 function renderDetail(){{const t=tasks.find(x=>x.request_id===selected);if(!t){{detail.innerHTML='<p>Select a task to inspect its diagram and validation evidence.</p>';return;}}const siblings=tasks.filter(x=>x.family_group===t.family_group);const proof=t.masked_proof;detail.innerHTML=`<div><span class="tag">${{esc(t.capability)}}</span><span class="tag">${{esc(t.split)}}</span><span class="tag">${{esc(t.answer_type)}}</span></div><h2>${{esc(t.task_id)}}</h2><img class="diagram" src="${{esc(t.image)}}" alt="Generated synthetic engineering diagram for ${{esc(t.task_id)}}"><h3>Question</h3><p>${{esc(t.prompt).replaceAll('\\n','<br>')}}</p><div class="detail-grid"><section><h3>Reference answer</h3><button id="reveal">Reveal answer</button><p id="answer" class="answer" hidden>${{esc(JSON.stringify(t.answer))}}</p></section><section><h3>Validation</h3><p>Graph valid: <strong>${{t.graph_valid===null?'not applicable':t.graph_valid?'yes':'no'}}</strong><br>Oracle recomputed: <strong>${{t.oracle_valid===null?'certificate only':t.oracle_valid?'yes':'no'}}</strong><br>Source artifact gates: <strong>${{esc(Object.entries(t.validation.historical_saved_artifact_gates||{{}}).filter(([,v])=>v).map(([k])=>k).join(', ')||'see source validation record')}}</strong></p></section></div><section><h3>Related states (${{siblings.length}})</h3><p class="muted">Family grouping is from the private scoring map. Switch state to inspect the corresponding actual image and answer.</p><div class="siblings">${{siblings.map(s=>`<button data-sibling="${{esc(s.request_id)}}" aria-label="Open related state ${{esc(s.task_id)}}">${{esc(s.task_id)}}</button>`).join('')}}</div></section><section><h3>Evidence sufficiency</h3>${{proof?`<p>Status: <strong>${{esc(proof.status)}}</strong>; feasible completions: ${{esc(proof.completion_count)}}; proof: ${{esc(proof.proof_method)}}</p><p>Feasible completion answers: ${{esc(JSON.stringify(proof.completion_answers))}}</p>`:'<p class="muted">No masked-evidence certificate applies to this task.</p>'}}</section><details><summary>Provenance and verification</summary><pre>${{esc(JSON.stringify({{source_group:t.source_group,source_id:t.source_id,topology_class:t.topology_class,validation:t.validation}},null,2))}}</pre></details>`;detail.querySelector('#reveal').addEventListener('click',e=>{{detail.querySelector('#answer').hidden=false;e.currentTarget.hidden=true;}});detail.querySelectorAll('[data-sibling]').forEach(b=>b.addEventListener('click',()=>{{selected=b.dataset.sibling;renderList();renderDetail();}}));}}
 [cap,split,family,search].forEach(el=>el.addEventListener('input',renderList)); [cap,split,family].forEach(el=>el.addEventListener('change',renderList));
 const body=document.querySelector('#models');const pct=x=>x==null?'—':`${{Math.round(x*100)}}%`;body.innerHTML=Object.entries(data.historical_model_summary.models).map(([name,m])=>{{const image=m.conditions.image_question.semantic, graph=m.conditions.graph_question.semantic;return `<tr><td>${{esc(name)}}</td><td>${{pct(image.accuracy)}} (${{image.correct}}/${{image.assigned}})</td><td>${{pct(graph.accuracy)}} (${{graph.correct}}/${{graph.assigned}})</td><td>${{image.complete_families_correct}}/${{image.family_count}}</td><td>${{image.pivotal_correct}}/${{image.pivotal_contexts}}</td></tr>`;}}).join('');renderList();renderDetail();
}}).catch(e=>document.querySelector('#task-detail').innerHTML='<p role="alert">'+String(e.message)+'</p>');
</script>
</body></html>"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--owner-key", type=Path, default=DEFAULT_OWNER)
    parser.add_argument("--historical-summary", type=Path, default=DEFAULT_HISTORICAL)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    page = build_studio(args.package, args.owner_key, args.historical_summary, args.out)
    print(f"Built local studio: {page}")
    print("The output includes answer mappings; keep it private and local.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
