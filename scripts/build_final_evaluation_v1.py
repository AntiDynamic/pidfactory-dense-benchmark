#!/usr/bin/env python3
"""Freeze a balanced, answer-free 64-item evaluation package.

The primary set is selected from the already validated research_v4 foundation.
Matched and masked research tasks remain in the separate advanced diagnostic
package so their family structure is not broken by this independent-image
selection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/evidence/research_v4_common_development_20261203"
DEFAULT_OUT = ROOT / "docs/evidence/final_evaluation_v1/primary"
DEFAULT_KEY = ROOT / "runs/final_evaluation_v1_owner_key.private.json"
CAPABILITIES = (
    "branch_reasoning",
    "constrained_reachability",
    "crossing_junction_discrimination",
    "direct_connectivity",
    "directional_reasoning",
    "line_type_discrimination",
    "symbol_recognition",
    "text_recognition",
)
SEED = 20261203


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _spread(rows: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """Choose deterministically across the saved structural-complexity range."""
    ordered = sorted(
        rows,
        key=lambda row: (
            int(row.get("provenance", {}).get("complexity", {}).get("score", 0)),
            row["task_id"],
        ),
    )
    if len(ordered) < count:
        raise ValueError(f"need {count} eligible tasks, found {len(ordered)}")
    if count == len(ordered):
        return ordered
    indices = [round((index + 0.5) * len(ordered) / count - 0.5) for index in range(count)]
    return [ordered[index] for index in indices]


def _select(rows: list[dict[str, Any]], split: str) -> list[dict[str, Any]]:
    candidates = [row for row in rows if row["_split"] == split]
    selected: list[dict[str, Any]] = []
    for capability in CAPABILITIES:
        group = [row for row in candidates if row["primary_capability_id"] == capability]
        if capability == "line_type_discrimination":
            # Preserve measurement and controller-association coverage.
            by_family = defaultdict(list)
            for row in group:
                by_family[row["question_family"]].append(row)
            if split == "development":
                selected.extend(_spread(by_family["instrument"], 3))
                selected.extend(_spread(by_family["control"], 3))
            else:
                selected.extend(_spread(by_family["instrument"], 1))
                selected.extend(_spread(by_family["control"], 1))
        else:
            selected.extend(_spread(group, 6 if split == "development" else 2))
    return selected


def build(out: Path, key_path: Path) -> dict[str, Any]:
    if out.exists():
        raise FileExistsError(f"refusing to overwrite frozen package: {out}")
    if key_path.exists():
        raise FileExistsError(f"refusing to overwrite private owner key: {key_path}")

    split_record = json.loads((SOURCE / "graph_family_split.json").read_text())
    development = set(split_record["development_task_ids"])
    holdout = set(split_record["holdout_task_ids"])
    rows = [json.loads(line) for line in (SOURCE / "tasks.jsonl").read_text().splitlines()]
    for row in rows:
        task_id = row["task_id"]
        if task_id in development:
            row["_split"] = "development"
        elif task_id in holdout:
            row["_split"] = "holdout"
        else:
            raise ValueError(f"task absent from original split file: {task_id}")

    selected = _select(rows, "development") + _select(rows, "holdout")
    if len(selected) != 64:
        raise AssertionError(f"expected 64 selections, got {len(selected)}")
    if len({row["diagram_id"] for row in selected}) != 64:
        raise ValueError("primary benchmark selection reuses an image")

    out.mkdir(parents=True)
    image_dir = out / "images"
    image_dir.mkdir()
    requests: list[dict[str, Any]] = []
    owner_records: dict[str, dict[str, Any]] = {}
    for row in selected:
        request_id = (
            "r-"
            + hashlib.sha256(f"pidfactory-final-eval-v1:{row['task_id']}".encode()).hexdigest()[:20]
        )
        source_image = SOURCE / row["image_ref"]
        image_bytes = source_image.read_bytes()
        actual_hash = _sha(image_bytes)
        expected_hash = row["provenance"]["png_hash"]
        if actual_hash != expected_hash:
            raise ValueError(f"source image hash mismatch: {row['diagram_id']}")
        image_ref = f"images/{request_id}.png"
        (out / image_ref).write_bytes(image_bytes)
        answer_type = row["answer_type"]
        response_format, instruction = {
            "boolean": ("yes_no", "Return exactly YES or NO."),
            "integer": ("integer", "Return one base-10 integer only."),
            "tag": ("equipment_tag", "Return one equipment tag only."),
        }[answer_type]
        request = {
            "request_id": request_id,
            "image": image_ref,
            "image_sha256": actual_hash,
            "prompt": row["question"],
            "response_instruction": instruction,
            "response_format": response_format,
        }
        request["request_sha256"] = _sha(_canonical(request))
        requests.append(request)
        owner_records[request_id] = {
            "answer": row["answer"],
            "accepted_answers": row["accepted_answers"],
            "answer_type": answer_type,
            "capability": row["primary_capability_id"],
            "secondary_capabilities": row.get("secondary_capability_ids", []),
            "question_family": row["question_family"],
            "split": row["_split"],
            "source_task_id": row["task_id"],
            "source_diagram_id": row["diagram_id"],
            "source_png_sha256": actual_hash,
            "source_graph_hash": row["provenance"]["graph_hash"],
            "complexity": row["provenance"].get("complexity", {}),
            "pair_id": row.get("pair_id"),
        }

    random.Random(SEED).shuffle(requests)
    requests_bytes = "".join(json.dumps(item, sort_keys=True) + "\n" for item in requests).encode()
    (out / "requests.jsonl").write_bytes(requests_bytes)
    response_template = [
        {"request_id": request["request_id"], "raw_response": "", "status": "not_run"}
        for request in requests
    ]
    (out / "responses_template.jsonl").write_text(
        "".join(json.dumps(item, sort_keys=True) + "\n" for item in response_template)
    )

    by_cap_split = Counter(
        (record["capability"], record["split"]) for record in owner_records.values()
    )
    by_cap_family = Counter(
        (record["capability"], record["question_family"]) for record in owner_records.values()
    )
    manifest = {
        "schema_version": "pidfactory-eval-requests-v1",
        "dataset_version": "primary-64-v1",
        "status": "frozen development/holdout evaluation package; no new model responses included",
        "seed": SEED,
        "request_count": 64,
        "unique_images": 64,
        "split_counts": dict(Counter(record["split"] for record in owner_records.values())),
        "capability_counts": dict(
            Counter(record["capability"] for record in owner_records.values())
        ),
        "capability_split_counts": {
            f"{capability}:{split}": count
            for (capability, split), count in sorted(by_cap_split.items())
        },
        "instrument_line_family_counts": {
            f"{capability}:{family}": count
            for (capability, family), count in sorted(by_cap_family.items())
            if family in {"instrument", "control"}
        },
        "requests_sha256": _sha(requests_bytes),
        "source_dataset": str(SOURCE.relative_to(ROOT)),
        "source_manifest_sha256": _sha((SOURCE / "manifest.json").read_bytes()),
        "source_split_sha256": _sha((SOURCE / "graph_family_split.json").read_bytes()),
        "selection_policy": "8 per primary capability; 6 development and 2 holdout; one request per unique source image; complexity scores spread within each cell; paired counterpart images are not included",
        "model_facing_allowlist": [
            "README.md",
            "manifest.json",
            "requests.jsonl",
            "responses_template.jsonl",
            "images/*.png",
        ],
        "limitations": [
            "The selected items come from a development dataset, not an independently human-validated final test set.",
            "The source split groups semantic graph hashes, but typed topology overlap across source splits was previously observed.",
            "Counterfactual and evidence-sufficiency tasks remain in the separate advanced diagnostic package.",
            "The CAD-style candidate is an additional probe, not part of the balanced primary 64.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (out / "README.md").write_text(
        "# PIDFactory primary evaluation package v1\n\n"
        "This answer-free package contains 64 image-question requests, with 8 tasks per primary capability. It uses one unique image per request and carries forward the source dataset's development/holdout grouping (6/2 per capability). Where a selected source item belongs to a layout family, only its base image is included; the paired counterpart remains outside this independent-image package. The source holdout is small and shares some typed topology classes with development; this is not an unseen-topology generalization claim.\n\n"
        "## Model input\n\n"
        "Send each row in `requests.jsonl` with the referenced PNG and `prompt`, followed by `response_instruction`. Do not send owner keys or source artifacts. Preserve the opaque `request_id`. The request and image hashes are provided for integrity checks.\n\n"
        "## Response import\n\n"
        "Create a JSONL file with one record per request: `request_id`, `raw_response`, and optionally `status` (`ok` or an infrastructure error) plus `runtime_metadata`. Run `uv run python scripts/score_final_evaluation_v1.py --responses responses.jsonl --model-id MODEL_ID --out runs/final_evaluation_v1/MODEL_ID`. Missing or failed requests receive no correctness credit. Raw responses are retained in the score output.\n\n"
        "## Private references\n\n"
        "The answer mapping and per-request capability/split metadata are stored outside this package at `runs/final_evaluation_v1_owner_key.private.json`. Keep it private and never upload it with model inputs.\n\n"
        "The 63-record matched/advanced package remains separate at `docs/evidence/advanced_diagnostic_v1/`. The new industrial CAD image and style-representation pairs are supplemental probes, not part of the primary 64.\n"
    )

    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(
        json.dumps(
            {
                "schema_version": "pidfactory-owner-key-v1",
                "dataset_version": "primary-64-v1",
                "requests_sha256": manifest["requests_sha256"],
                "records": owner_records,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--owner-key", type=Path, default=DEFAULT_KEY)
    args = parser.parse_args()
    manifest = build(args.out, args.owner_key)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
