#!/usr/bin/env python3
"""Create a reproducibly shuffled, opaque-ID copy of matched diagnostic v2."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/evidence/response_collapse_matched_v2"
OUTPUT = ROOT / "docs/evidence/response_collapse_matched_v2_shuffled_v1"
OWNER_SOURCE = ROOT / "runs/response_collapse_matched_v2_owner_key.private.json"
OWNER_OUTPUT = ROOT / "runs/response_collapse_matched_v2_shuffled_v1_owner_key.private.json"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _opaque(prefix: str, seed: int, old_id: str) -> str:
    value = f"pidfactory-matched-v2-shuffle-v1:{seed}:{old_id}".encode()
    return f"{prefix}-{_sha(value)[:20]}"


def _request_hash(row: dict[str, Any]) -> str:
    canonical_row = dict(row)
    canonical_row["request_sha256"] = ""
    canonical = json.dumps(canonical_row, sort_keys=True, separators=(",", ":")).encode()
    return _sha(canonical)


def _replace_ids(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, str):
        return replacements.get(value, value)
    if isinstance(value, list):
        return [_replace_ids(item, replacements) for item in value]
    if isinstance(value, dict):
        return {key: _replace_ids(item, replacements) for key, item in value.items()}
    return value


def build(
    source: Path = SOURCE,
    owner_source: Path = OWNER_SOURCE,
    output: Path = OUTPUT,
    owner_output: Path = OWNER_OUTPUT,
    *,
    seed: int = 27012026,
) -> dict[str, Any]:
    if output.exists() or owner_output.exists():
        raise FileExistsError("refusing to overwrite an existing shuffled package or owner key")
    rows = [
        json.loads(line) for line in (source / "requests.jsonl").read_text().splitlines() if line
    ]
    owner = json.loads(owner_source.read_text())
    if len(rows) != 64 or owner.get("private") is not True:
        raise ValueError("expected the frozen 64-request matched-v2 package and private owner key")

    request_ids = {row["request_id"]: _opaque("req", seed, row["request_id"]) for row in rows}
    task_ids = {row["task_id"]: _opaque("task", seed, row["task_id"]) for row in rows}
    replacements = {**request_ids, **task_ids}
    source_hash = json.loads((source / "manifest.json").read_text())["requests_sha256"]

    shuffled: list[dict[str, Any]] = []
    image_sources: dict[str, str] = {}
    for original in rows:
        row = dict(original)
        row["request_id"] = request_ids[original["request_id"]]
        row["task_id"] = task_ids[original["task_id"]]
        if row.get("image"):
            old_image = row["image"]
            new_image = f"images/{row['task_id']}.png"
            image_sources[new_image] = old_image
            row["image"] = new_image
        row["request_sha256"] = ""
        row["request_sha256"] = _request_hash(row)
        shuffled.append(row)
    random.Random(seed).shuffle(shuffled)

    output.mkdir(parents=True)
    for new_image, old_image in image_sources.items():
        target = output / new_image
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / old_image, target)
    request_bytes = "".join(
        json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in shuffled
    ).encode()
    (output / "requests.jsonl").write_bytes(request_bytes)
    manifest = {
        "schema_version": "response-collapse-matched-v2-shuffled-v1",
        "generator_source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "source_requests_sha256": source_hash,
        "requests_sha256": _sha(request_bytes),
        "request_count": len(shuffled),
        "inference_status": "prepared_not_submitted",
        "seed": seed,
        "opaque_request_and_task_ids": True,
        "reproducibly_shuffled": True,
        "answer_key_in_package": False,
        "pair_mapping_in_package": False,
        "request_id_order": [row["request_id"] for row in shuffled],
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        "# Matched counterfactual v2: shuffled inference package\n\n"
        "This package preserves the frozen 16-pair/64-request matched-v2 experiment. Request rows are deterministically shuffled with seed `"
        f"{seed}` and both request and task identifiers are opaque derived IDs. The pair map and answer key are excluded from this directory and saved only to the local private owner key under `runs/`. The image bytes and question semantics are unchanged.\n\n"
        "This is a prepared workload, not an inference result; no new model requests have been submitted from this package. The earlier one-pair CPU smoke artifacts remain separate.\n\n"
        "`manifest.json` records the source request-manifest hash and the hash of this shuffled request file. Rebuild with `uv run python scripts/prepare_matched_v2_shuffled_package.py`. The script refuses to overwrite existing artifacts.\n",
        encoding="utf-8",
    )

    private_owner = _replace_ids(owner, replacements)
    private_owner["source_requests_sha256"] = source_hash
    private_owner["shuffled_requests_sha256"] = _sha(request_bytes)
    private_owner["shuffle_seed"] = seed
    owner_output.parent.mkdir(parents=True, exist_ok=True)
    owner_output.write_text(
        json.dumps(private_owner, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    owner_output.chmod(0o600)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=27012026)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--owner-source", type=Path, default=OWNER_SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--owner-output", type=Path, default=OWNER_OUTPUT)
    args = parser.parse_args()
    print(
        json.dumps(
            build(
                args.source,
                args.owner_source,
                args.output,
                args.owner_output,
                seed=args.seed,
            ),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
