"""Answer-key-isolated export for independent image-only review."""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import random
from pathlib import Path
from typing import Any

from PIL import Image

from pidfactory.canonical import sha256_hex
from pidfactory.reviewpack import _read_jsonl, _safe_image_path


def export_blind_review(
    run: Path,
    out: Path,
    mapping_path: Path,
    *,
    seed: int = 0,
) -> dict[str, Any]:
    """Write a neutral reviewer package and a separate owner-only ID mapping.

    The reviewer directory contains only instructions, randomized neutral PNG
    names, opaque review IDs, questions, and answer types. The mapping contains
    source identifiers needed to reconnect reviews to the run; it contains no
    reference answers and must be kept private. IDs are stable pseudonyms for a
    seed, not a cryptographic confidentiality boundary.
    """
    run = run.resolve()
    out = out.resolve()
    mapping_path = mapping_path.resolve()
    if not run.is_dir():
        raise ValueError(f"run directory does not exist: {run}")
    if out == run or run in out.parents or out in run.parents:
        raise ValueError("review package must be outside the source run")
    if mapping_path == out or out in mapping_path.parents:
        raise ValueError("owner mapping must be outside the distributed review package")
    if out.exists() and any(out.iterdir()):
        raise ValueError("review package output directory must be empty")
    if mapping_path.exists():
        raise ValueError("owner mapping output already exists")

    records = [
        *((record, "main_task") for record in _read_jsonl(run / "tasks.jsonl")),
        *((record, "pair_variant") for record in _read_jsonl(run / "pairs.jsonl")),
    ]
    entries: list[dict[str, Any]] = []
    for record, record_type in records:
        task_id = record.get("task_id")
        image_ref = record.get("image_ref")
        question = record.get("question")
        answer_type = record.get("answer_type")
        if not all(
            isinstance(value, str) and value
            for value in (task_id, image_ref, question, answer_type)
        ):
            raise ValueError(
                "each review record needs task_id, image_ref, question, and answer_type"
            )
        entries.append({**record, "_review_record_type": record_type})
    if not entries:
        raise ValueError("run has no reviewable question images")
    if len({record["task_id"] for record in entries}) != len(entries):
        raise ValueError("task IDs must be unique across main and pair review records")

    # Seeded shuffle removes source ordering and pair adjacency while remaining reproducible.
    entries.sort(key=lambda item: str(item["task_id"]))
    random.Random(seed).shuffle(entries)
    key = str(seed).encode("utf-8")
    out.mkdir(parents=True, exist_ok=True)
    image_dir = out / "images"
    image_dir.mkdir()
    rows: list[dict[str, str]] = []
    owner_map: list[dict[str, str]] = []
    for index, record in enumerate(entries, start=1):
        task_id = str(record["task_id"])
        review_id = "rv_" + hmac.new(key, task_id.encode("utf-8"), hashlib.sha256).hexdigest()[:20]
        filename = f"image_{index:03d}.png"
        image_path = _safe_image_path(run, str(record["image_ref"]))
        with Image.open(image_path) as image:
            decoded = image.convert("RGBA")
            decoded.info.clear()
            decoded.save(image_dir / filename, format="PNG", optimize=False)
        source_sha256 = sha256_hex(image_path.read_bytes())
        review_sha256 = sha256_hex((image_dir / filename).read_bytes())
        rows.append(
            {
                "review_id": review_id,
                "image_file": f"images/{filename}",
                "image_sha256": review_sha256,
                "question": str(record["question"]),
                "answer_type": str(record["answer_type"]),
            }
        )
        owner_map.append(
            {
                "review_id": review_id,
                "task_id": task_id,
                "diagram_id": str(record.get("diagram_id", "")),
                "image_ref": str(record["image_ref"]),
                "source_png_sha256": source_sha256,
                "review_png_sha256": review_sha256,
                "record_type": str(record["_review_record_type"]),
                "pair_id": str(record.get("pair_id", "")),
            }
        )

    with (out / "questions.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["review_id", "image_file", "image_sha256", "question", "answer_type"],
        )
        writer.writeheader()
        writer.writerows(rows)
    (out / "INSTRUCTIONS.md").write_text(
        "# Blind image review\n\n"
        "For each review ID, answer using only the supplied image and question. "
        "Record an answer or mark it abstain, illegible, or ambiguous. Cite visible "
        "evidence briefly. Do not infer missing diagram information.\n",
        encoding="utf-8",
    )
    mapping_path.parent.mkdir(parents=True, exist_ok=True)
    mapping_path.write_text(
        json.dumps(owner_map, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8"
    )
    return {
        "questions": len(rows),
        "seed": seed,
        "review_package": str(out),
        "owner_mapping": str(mapping_path),
    }


__all__ = ["export_blind_review"]
