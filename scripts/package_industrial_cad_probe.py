#!/usr/bin/env python3
"""Export the validated industrial CAD example as one answer-free request."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/evidence/industrial_capability_v2_gallery/industrial_cad_seed620"
DEFAULT_OUT = ROOT / "docs/evidence/final_evaluation_v1/industrial_cad_probe"
DEFAULT_KEY = ROOT / "runs/final_evaluation_v1/industrial_cad_probe_owner_key.private.json"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def build(out: Path, key_path: Path) -> dict[str, Any]:
    if out.exists() or key_path.exists():
        raise FileExistsError("refusing to overwrite the CAD probe package or owner key")
    question = json.loads((SOURCE / "question_with_reference_answer.json").read_text())
    source_manifest = json.loads((SOURCE / "manifest.json").read_text())
    source_png = SOURCE / "diagrams" / f"{question['diagram_id']}.png"
    image_bytes = source_png.read_bytes()
    if _sha(image_bytes) != source_manifest["png_sha256"]:
        raise ValueError("industrial CAD source image hash mismatch")
    out.mkdir(parents=True)
    (out / "images").mkdir()
    request_id = (
        "r-"
        + hashlib.sha256(
            f"cad-probe-v1|{source_manifest['png_sha256']}|{question['question']}".encode()
        ).hexdigest()[:20]
    )
    image_name = f"images/{request_id}.png"
    (out / image_name).write_bytes(image_bytes)
    request: dict[str, Any] = {
        "request_id": request_id,
        "image": image_name,
        "image_sha256": _sha(image_bytes),
        "prompt": question["question"],
        "response_instruction": "Return one equipment tag only.",
        "response_format": "equipment_tag",
    }
    request["request_sha256"] = _sha(_canonical(request))
    request_bytes = (json.dumps(request, sort_keys=True) + "\n").encode()
    (out / "requests.jsonl").write_bytes(request_bytes)
    (out / "responses_template.jsonl").write_text(
        json.dumps(
            {"request_id": request_id, "raw_response": "", "status": "not_run"}, sort_keys=True
        )
        + "\n"
    )
    manifest = {
        "schema_version": "pidfactory-eval-requests-v1",
        "dataset_version": "industrial-cad-probe-v1",
        "status": "single validated supplementary image; no model response",
        "request_count": 1,
        "unique_images": 1,
        "primary_capability": "route_selected_instrumentation",
        "component_count": source_manifest["component_count"],
        "connection_count": source_manifest["connection_count"],
        "requests_sha256": _sha(request_bytes),
        "source_manifest_sha256": _sha((SOURCE / "manifest.json").read_bytes()),
        "model_facing_allowlist": [
            "README.md",
            "manifest.json",
            "requests.jsonl",
            "responses_template.jsonl",
            "images/*.png",
        ],
        "limitations": [
            "One validated candidate only; batch generation yield is low and not estimated from this request.",
            "No real model inference or human review is included.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (out / "README.md").write_text(
        "# Industrial CAD supplementary probe\n\n"
        "This single answer-free request uses the newly generated 24-component industrial CAD image. It is supplemental and not part of the balanced primary benchmark. The reference answer is held in the local private owner key. No model response is included.\n"
    )
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_text(
        json.dumps(
            {
                "schema_version": "pidfactory-owner-key-v1",
                "requests_sha256": manifest["requests_sha256"],
                "records": {
                    request_id: {
                        "answer": question["reference_answer"],
                        "accepted_answers": [question["reference_answer"]],
                        "answer_type": "tag",
                        "capability": "route_selected_instrumentation",
                        "split": "supplementary",
                        "source_graph_id": question["diagram_id"],
                        "source_commit": source_manifest["source_commit"],
                    }
                },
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
    print(json.dumps(build(args.out, args.owner_key), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
