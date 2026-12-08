#!/usr/bin/env python3
"""Create a bounded, validated CAD-redraft pool from existing task images."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any

from PIL import Image, ImageDraw

from pidfactory.diversity import topology_classes
from pidfactory.domain.schema import DiagramGraph

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/evidence/research_v4_common_development_20261203"
PRIMARY_KEY = ROOT / "runs/final_evaluation_v1_owner_key.private.json"
DEFAULT_OUT = ROOT / "docs/evidence/final_evaluation_v1/cad_style_controls_frozen"
DEFAULT_PRIVATE = ROOT / "runs/final_evaluation_v1/cad_style_controls_frozen_owner_key.private.json"
RENDER_SCRIPT = ROOT / "scripts/render_industrial_style_gallery.py"
SEED = 771203


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _select(rows: list[dict[str, Any]], count: int, excluded: set[str]) -> list[dict[str, Any]]:
    available = [
        row
        for row in rows
        if row["task_id"] not in excluded
        and row.get("pair_id") is None
        and row.get("validation", {}).get("status") == "passed"
    ]
    by_pattern: dict[str, list[dict[str, Any]]] = {}
    for row in available:
        by_pattern.setdefault(row["provenance"]["pattern_id"], []).append(row)
    chosen: list[dict[str, Any]] = []
    for pattern in sorted(by_pattern):
        ranked = sorted(
            by_pattern[pattern],
            key=lambda row: (
                -int(row["provenance"].get("complexity", {}).get("score", 0)),
                row["task_id"],
            ),
        )
        if ranked:
            chosen.append(ranked[0])
    if len(chosen) > count:
        chosen = chosen[:count]
    selected_ids = {row["task_id"] for row in chosen}
    remaining = [row for row in available if row["task_id"] not in selected_ids]
    remaining.sort(
        key=lambda row: (
            -int(row["provenance"].get("complexity", {}).get("score", 0)),
            hashlib.sha256(f"{SEED}|{row['task_id']}".encode()).hexdigest(),
        )
    )
    chosen.extend(remaining[: max(0, count - len(chosen))])
    return chosen


def _mini_run(row: dict[str, Any], scratch: Path, source_manifest: Path) -> Path:
    run = scratch / "source"
    (run / "graphs").mkdir(parents=True)
    (run / "diagrams").mkdir()
    graph_id = row["diagram_id"]
    shutil.copy2(SOURCE / "graphs" / f"{graph_id}.json", run / "graphs" / f"{graph_id}.json")
    for suffix in ("svg", "png"):
        shutil.copy2(
            SOURCE / "diagrams" / f"{graph_id}.{suffix}", run / "diagrams" / f"{graph_id}.{suffix}"
        )
    (run / "tasks.jsonl").write_text(json.dumps(row, sort_keys=True) + "\n")
    (run / "manifest.json").write_bytes(source_manifest.read_bytes())
    return run


def build(out: Path, count: int, private_path: Path = DEFAULT_PRIVATE) -> dict[str, Any]:
    if out.exists():
        raise FileExistsError(f"refusing to overwrite candidate pool: {out}")
    if private_path.exists():
        raise FileExistsError(f"refusing to overwrite private key: {private_path}")
    private_path.parent.mkdir(parents=True, exist_ok=True)
    primary_key = json.loads(PRIMARY_KEY.read_text())
    excluded = {record["source_task_id"] for record in primary_key["records"].values()}
    rows = [json.loads(line) for line in (SOURCE / "tasks.jsonl").read_text().splitlines()]
    candidates = _select(rows, count, excluded)
    out.mkdir(parents=True)
    images_dir = out / "images"
    images_dir.mkdir()
    requests: list[dict[str, Any]] = []
    private: dict[str, dict[str, Any]] = {}
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    runtimes: list[float] = []
    source_manifest = SOURCE / "manifest.json"

    for row in candidates:
        graph_id = row["diagram_id"]
        source_png = SOURCE / row["image_ref"]
        if not (SOURCE / "diagrams" / f"{graph_id}.svg").is_file():
            rejected.append({"diagram_id": graph_id, "reason": "source_svg_missing"})
            continue
        source_bytes = source_png.read_bytes()
        if _sha(source_bytes) != row["provenance"]["png_hash"]:
            rejected.append({"diagram_id": graph_id, "reason": "source_png_hash_mismatch"})
            continue
        began = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix="pidfactory-cad-style-") as temp_name:
                temp = Path(temp_name)
                mini = _mini_run(row, temp, source_manifest)
                destination = temp / "result"
                process = subprocess.run(
                    [sys.executable, str(RENDER_SCRIPT), str(mini), str(destination)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
                if process.returncode != 0:
                    raise RuntimeError((process.stderr or process.stdout).strip()[-600:])
                cad_png_temp = destination / "diagrams" / f"{graph_id}.png"
                cad_svg_temp = destination / "diagrams" / f"{graph_id}.svg"
                cad_png = cad_png_temp.read_bytes()
                cad_svg = cad_svg_temp.read_bytes()
                with Image.open(cad_png_temp) as im:
                    im.verify()
                pair_id = "style-" + hashlib.sha256(row["task_id"].encode()).hexdigest()[:16]
                image_records = []
                for style, image_bytes, _suffix in (
                    ("benchmark_clean", source_bytes, "original"),
                    ("industrial_cad", cad_png, "cad"),
                ):
                    request_id = (
                        "r-" + hashlib.sha256(f"{pair_id}|{style}".encode()).hexdigest()[:20]
                    )
                    image_name = f"{request_id}.png"
                    (images_dir / image_name).write_bytes(image_bytes)
                    answer_type = row["answer_type"]
                    response_format, instruction = {
                        "boolean": ("yes_no", "Return exactly YES or NO."),
                        "integer": ("integer", "Return one base-10 integer only."),
                        "tag": ("equipment_tag", "Return one equipment tag only."),
                    }[answer_type]
                    request = {
                        "request_id": request_id,
                        "image": f"images/{image_name}",
                        "image_sha256": _sha(image_bytes),
                        "prompt": row["question"],
                        "response_instruction": instruction,
                        "response_format": response_format,
                    }
                    request["request_sha256"] = _sha(
                        json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
                    )
                    requests.append(request)
                    private[request_id] = {
                        "answer": row["answer"],
                        "accepted_answers": row.get("accepted_answers", [row["answer"]]),
                        "answer_type": answer_type,
                        "capability": row["primary_capability_id"],
                        "source_task_id": row["task_id"],
                        "source_graph_hash": row["provenance"]["graph_hash"],
                        "pair_id": pair_id,
                        "render_condition": style,
                        "split": "supplementary",
                    }
                    image_records.append(
                        {"request_id": request_id, "style": style, "image": f"images/{image_name}"}
                    )
                svg_dir = out.parent / f"{out.name}_svgs"
                svg_dir.mkdir(parents=True, exist_ok=True)
                cad_svg_path = svg_dir / f"{graph_id}.industrial_cad.svg"
                cad_svg_path.write_bytes(cad_svg)
                elapsed = time.monotonic() - began
                runtimes.append(elapsed)
                accepted.append(
                    {
                        "diagram_id": graph_id,
                        "source_task_id": row["task_id"],
                        "pattern_id": row["provenance"]["pattern_id"],
                        "primary_capability": row["primary_capability_id"],
                        "question": row["question"],
                        "reference_answer_private": row["answer"],
                        "graph_hash": row["provenance"]["graph_hash"],
                        "source_png_sha256": _sha(source_bytes),
                        "cad_png_sha256": _sha(cad_png),
                        "cad_svg_sha256": _sha(cad_svg),
                        "cad_svg": cad_svg_path.name,
                        "validated_by": "render_industrial_style_gallery.py route/anchor, SVG visual quality, and PNG checks",
                        "runtime_seconds": round(elapsed, 4),
                        "requests": image_records,
                    }
                )
                tile_before = Image.open(source_png).convert("RGB")
                tile_after = Image.open(cad_png_temp).convert("RGB")
                tile_before.thumbnail((720, 440))
                tile_after.thumbnail((720, 440))
                row_image = Image.new("RGB", (1460, 480), "white")
                row_image.paste(tile_before, ((730 - tile_before.width) // 2, 8))
                row_image.paste(tile_after, (730 + (730 - tile_after.width) // 2, 8))
                draw = ImageDraw.Draw(row_image)
                draw.text(
                    (10, 458),
                    f"{graph_id} / {row['provenance']['pattern_id']} — benchmark_clean",
                    fill="#111",
                )
                draw.text(
                    (740, 458),
                    f"{graph_id} / {row['provenance']['pattern_id']} — industrial_cad",
                    fill="#111",
                )
                contact_dir = out / "_contact_rows"
                contact_dir.mkdir(exist_ok=True)
                row_image.save(contact_dir / f"{graph_id}.png")
        except Exception as exc:  # candidate failures are recorded, not hidden
            rejected.append(
                {
                    "diagram_id": graph_id,
                    "pattern_id": row["provenance"]["pattern_id"],
                    "reason": str(exc).replace("\n", " ")[:700],
                    "runtime_seconds": round(time.monotonic() - began, 4),
                }
            )

    requests.sort(
        key=lambda item: hashlib.sha256(f"{SEED}|{item['request_id']}".encode()).hexdigest()
    )
    requests_bytes = "".join(json.dumps(item, sort_keys=True) + "\n" for item in requests).encode()
    (out / "requests.jsonl").write_bytes(requests_bytes)
    contact_rows = []
    rows_dir = out / "_contact_rows"
    for row in accepted:
        contact_rows.append(Image.open(rows_dir / f"{row['diagram_id']}.png").convert("RGB"))
    if contact_rows:
        sheet = Image.new("RGB", (1460, 480 * len(contact_rows)), "#d8dee8")
        for index, image in enumerate(contact_rows):
            sheet.paste(image, (0, index * 480))
        sheet.save(out.parent / f"{out.name}_contact_sheet.png")
    shutil.rmtree(rows_dir, ignore_errors=True)
    private_path.write_text(
        json.dumps(
            {
                "schema_version": "pidfactory-owner-key-v1",
                "requests_sha256": _sha(requests_bytes),
                "records": private,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    (private_path.parent / "cad_style_controls_frozen_families.private.json").write_text(
        json.dumps({"families": accepted, "rejections": rejected}, indent=2, sort_keys=True) + "\n"
    )
    selected_graphs = [
        DiagramGraph.model_validate_json(
            (SOURCE / "graphs" / f"{row['diagram_id']}.json").read_text()
        )
        for row in candidates
    ]
    rejection_codes = Counter(
        code
        for item in rejected
        for code in (
            "unrelated_edge_contact",
            "false_junction",
            "undeclared_crossing",
            "canvas_clipping",
            "source_png_hash_mismatch",
            "source_svg_missing",
        )
        if code in item.get("reason", "")
    )
    total_runtime = sum(runtimes) + sum(float(item.get("runtime_seconds", 0)) for item in rejected)
    manifest = {
        "schema_version": "pidfactory-style-control-v1",
        "status": "validated appearance-control candidate package; not model-evaluated",
        "seed": SEED,
        "source_dataset": str(SOURCE.relative_to(ROOT)),
        "candidate_count": len(candidates),
        "accepted_family_count": len(accepted),
        "accepted_request_count": len(requests),
        "rejected_count": len(rejected),
        "acceptance_fraction": len(accepted) / len(candidates) if candidates else None,
        "rejection_code_counts": dict(rejection_codes),
        "accepted_pattern_counts": dict(Counter(item["pattern_id"] for item in accepted)),
        "accepted_capability_counts": dict(
            Counter(item["primary_capability"] for item in accepted)
        ),
        "accepted_unique_source_graph_hashes": len({item["graph_hash"] for item in accepted}),
        "candidate_exact_typed_topology_classes": len(topology_classes(selected_graphs)),
        "total_candidate_runtime_seconds": round(total_runtime, 3),
        "median_runtime_seconds_per_accepted_family": median(runtimes) if runtimes else None,
        "requests_sha256": _sha(requests_bytes),
        "dataset_version": "cad-style-controls-v1",
        "model_facing_allowlist": [
            "README.md",
            "manifest.json",
            "requests.jsonl",
            "responses_template.jsonl",
            "images/*.png",
        ],
        "non_model_facing_analysis": [
            "family map",
            "rejection records",
            "contact sheet",
            "SVG artifacts",
        ],
        "limitations": [
            "The candidate list is a deterministic complexity/pattern-stratified sample, not a random sample of all generated diagrams.",
            "Each family compares two renderings of the same saved graph and question; these are not independent structures.",
            "The source dataset passed hash checks, while exact rerender replay under the current working tree differs from its historical renderer version.",
            "No model inference or human review is included.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (out / "responses_template.jsonl").write_text(
        "".join(
            json.dumps(
                {"request_id": request["request_id"], "raw_response": "", "status": "not_run"},
                sort_keys=True,
            )
            + "\n"
            for request in requests
        )
    )
    (out / "README.md").write_text(
        "# Industrial CAD appearance controls\n\n"
        "Each accepted family shows one existing question and graph in the historical `benchmark_clean` image and a re-rendered `industrial_cad` image. The semantic question and reference answer stay fixed. These are supplementary appearance controls, not independent benchmark items.\n\n"
        "Every CAD image was checked by the saved-SVG route/anchor validator, SVG visual-quality audit, and saved-PNG validator. Only the allowlisted request files and PNGs are model inputs; do not send analysis artifacts or reveal the paired image mapping. Rejections, family mappings, SVGs, and the contact sheet are kept outside this request folder. The private answer key is under `runs/final_evaluation_v1/`.\n"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--count", type=int, default=16)
    parser.add_argument("--owner-key", type=Path, default=DEFAULT_PRIVATE)
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.count, args.owner_key), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
