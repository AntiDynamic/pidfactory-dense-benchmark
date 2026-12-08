#!/usr/bin/env python3
"""Import and score primary-64 model responses without discarding raw text."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKAGE = ROOT / "docs/evidence/final_evaluation_v1/primary"
DEFAULT_KEY = ROOT / "runs/final_evaluation_v1_owner_key.private.json"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _expected(value: Any, answer_type: str) -> str:
    if answer_type == "boolean":
        if not isinstance(value, bool):
            raise ValueError("Boolean key contains non-Boolean answer")
        return "YES" if value else "NO"
    if answer_type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Integer key contains non-integer answer")
        return str(value)
    if answer_type == "tag":
        if not isinstance(value, str):
            raise ValueError("Tag key contains non-string answer")
        return value.strip().upper()
    raise ValueError(f"unsupported primary answer type: {answer_type}")


def _semantic(raw: str, answer_type: str, accepted: list[Any]) -> str | None:
    text = raw.strip()
    if answer_type == "boolean":
        tokens = re.findall(r"\b(yes|no)\b", text, flags=re.IGNORECASE)
        if len(tokens) != 1:
            return None
        return str(tokens[0]).upper()
    if answer_type == "integer":
        tokens = re.findall(r"(?<![A-Za-z0-9])[-+]?\d+(?![A-Za-z0-9])", text)
        if len(tokens) != 1:
            return None
        try:
            return str(int(tokens[0]))
        except ValueError:
            return None
    if answer_type == "tag":
        tokens = re.findall(r"\b[A-Z]{1,8}(?:-[A-Z0-9]{1,10})+\b", text.upper())
        unique = list(dict.fromkeys(tokens))
        return unique[0] if len(unique) == 1 else None
    return None


def score(
    package: Path,
    owner_key: Path,
    responses_path: Path,
    model_id: str,
    out: Path,
) -> dict[str, Any]:
    manifest = json.loads((package / "manifest.json").read_text())
    key = json.loads(owner_key.read_text())
    request_bytes = (package / "requests.jsonl").read_bytes()
    request_hash = _sha(request_bytes)
    if request_hash != manifest["requests_sha256"] or request_hash != key["requests_sha256"]:
        raise ValueError("request package hash does not match manifest/private key")
    requests = [json.loads(line) for line in request_bytes.decode().splitlines()]
    for request in requests:
        stored = request.pop("request_sha256", None)
        if stored != _sha(_canonical(request)):
            raise ValueError(f"request fingerprint mismatch: {request.get('request_id')}")
        image_hash = _sha((package / request["image"]).read_bytes())
        if image_hash != request["image_sha256"]:
            raise ValueError(f"image fingerprint mismatch: {request['request_id']}")

    response_rows: dict[str, dict[str, Any]] = {}
    for line_number, line in enumerate(responses_path.read_text().splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        request_id = row.get("request_id")
        if not isinstance(request_id, str) or request_id not in key["records"]:
            raise ValueError(f"unknown/missing request_id on response line {line_number}")
        if request_id in response_rows:
            raise ValueError(f"duplicate response for request {request_id}")
        response_rows[request_id] = row

    scored_rows: list[dict[str, Any]] = []
    by_cap: dict[str, list[dict[str, Any]]] = defaultdict(list)
    strict_count = semantic_count = valid_count = infra_count = 0
    for request in requests:
        request_id = request["request_id"]
        expected_record = key["records"][request_id]
        response = response_rows.get(request_id)
        status = response.get("status", "ok") if response else "missing"
        raw_value = response.get("raw_response") if response else None
        raw = raw_value if isinstance(raw_value, str) else ""
        correct: bool | None = None
        strict_correct: bool | None = None
        parsed: str | None = None
        if response is not None and status == "ok" and raw:
            valid_count += 1
            answer_type = expected_record["answer_type"]
            _expected(expected_record["answer"], answer_type)
            accepted = expected_record.get("accepted_answers", [expected_record["answer"]])
            accepted_values = {_expected(value, answer_type) for value in accepted}
            parsed = _semantic(raw, answer_type, accepted)
            correct = parsed in accepted_values if parsed is not None else False
            strict_correct = raw.strip() in accepted_values
            semantic_count += int(correct)
            strict_count += int(strict_correct)
        elif response is not None and status != "ok":
            infra_count += 1
        record = {
            "request_id": request_id,
            "raw_response": raw,
            "status": status,
            "parsed_response": parsed,
            "strict_correct": strict_correct,
            "semantic_correct": correct,
            "runtime_metadata": response.get("runtime_metadata", {}) if response else {},
            "private_reference_answer": expected_record["answer"],
            "capability": expected_record["capability"],
            "split": expected_record["split"],
        }
        scored_rows.append(record)
        by_cap[expected_record["capability"]].append(record)

    total = len(requests)
    missing_count = sum(row["status"] == "missing" for row in scored_rows)
    invalid_count = sum(row["status"] == "ok" and not row["raw_response"] for row in scored_rows)
    summary = {
        "schema_version": "pidfactory-evaluation-score-v1",
        "model_id": model_id,
        "dataset_version": manifest["dataset_version"],
        "requests_sha256": request_hash,
        "response_file_sha256": _sha(responses_path.read_bytes()),
        "n_requests": total,
        "n_valid_responses": valid_count,
        "n_missing": missing_count,
        "n_infrastructure_failures": infra_count,
        "n_empty_or_invalid": invalid_count,
        "strict_correct": strict_count,
        "strict_accuracy_over_all_requests": strict_count / total if total else None,
        "semantic_correct": semantic_count,
        "semantic_accuracy_over_all_requests": semantic_count / total if total else None,
        "capability_scores": {},
    }
    for capability, records in sorted(by_cap.items()):
        denom = len(records)
        summary["capability_scores"][capability] = {
            "n": denom,
            "n_valid": sum(
                item["status"] == "ok" and bool(item["raw_response"]) for item in records
            ),
            "strict_correct": sum(item["strict_correct"] is True for item in records),
            "semantic_correct": sum(item["semantic_correct"] is True for item in records),
            "strict_accuracy": sum(item["strict_correct"] is True for item in records) / denom,
            "semantic_accuracy": sum(item["semantic_correct"] is True for item in records) / denom,
        }
    out.mkdir(parents=True, exist_ok=False)
    (out / "scored_responses.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in scored_rows)
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    # Preserve exact input responses separately for audit/replay.
    (out / "raw_responses.jsonl").write_bytes(responses_path.read_bytes())
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    parser.add_argument("--owner-key", type=Path, default=DEFAULT_KEY)
    parser.add_argument("--responses", type=Path, required=True)
    parser.add_argument("--model-id", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            score(args.package, args.owner_key, args.responses, args.model_id, args.out), indent=2
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
