"""Freeze intervention-family examples into answer-key-free model packages."""

from __future__ import annotations

import hashlib
import io
import json
import random
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from pidfactory.errors import ValidationError
from pidfactory.model_io import InputCondition, answer_response_schema, neutral_graph_evidence

PACKAGE_VERSION = "pidfactory_family_input_v1"
DEFAULT_GENERATION_SETTINGS: dict[str, Any] = {
    "temperature": 0,
    "top_p": 1,
    "max_new_tokens": 64,
}


@dataclass(frozen=True)
class FrozenFamilyPackage:
    """Paths and integrity summary for safe model inputs and separate owner key."""

    package_dir: Path
    owner_key_path: Path
    manifest: dict[str, Any]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _opaque_id(salt: bytes, condition: str, stem: str) -> str:
    digest = hashlib.blake2s(
        condition.encode() + b"\0" + stem.encode(), key=salt, digest_size=10
    ).hexdigest()
    return f"item-{digest}"


def _load_source_records(source_dir: Path) -> list[dict[str, Any]]:
    manifest_path = source_dir / "family_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for family in manifest["families"]:
        for variant in family["variants"]:
            stem = str(variant["stem"])
            if stem in seen:
                raise ValidationError("duplicate_source_stem", f"Duplicate family artifact {stem}.")
            seen.add(stem)
            png_path = source_dir / "diagrams" / f"{stem}.png"
            graph_path = source_dir / "graphs" / f"{stem}.json"
            question_path = source_dir / "questions" / f"{stem}.json"
            image_bytes = png_path.read_bytes()
            if _sha256(image_bytes) != variant["png_sha256"]:
                raise ValidationError("source_image_hash_mismatch", f"Image hash mismatch: {stem}.")
            question = json.loads(question_path.read_text(encoding="utf-8"))
            graph = json.loads(graph_path.read_text(encoding="utf-8"))
            if question.get("answer_type") != "boolean" or not isinstance(
                question.get("answer"), bool
            ):
                raise ValidationError(
                    "unsupported_family_answer", f"Expected Boolean task: {stem}."
                )
            if question.get("answer") is not variant.get("answer"):
                raise ValidationError(
                    "source_answer_mismatch", f"Question/manifest mismatch: {stem}."
                )
            if not question.get("prompt"):
                raise ValidationError("empty_family_question", f"Missing question text: {stem}.")
            records.append(
                {
                    "stem": stem,
                    "family": family["family_id"],
                    "state": variant["state"],
                    "answer": question["answer"],
                    "question": question["prompt"],
                    "graph": graph,
                    "image_bytes": image_bytes,
                }
            )
    if len(records) != int(manifest.get("variant_count", -1)):
        raise ValidationError(
            "source_variant_count_mismatch", "Family manifest count is inconsistent."
        )
    return records


def export_intervention_family_packages(
    source_dir: Path,
    package_root: Path,
    owner_key_path: Path,
    *,
    id_salt: bytes | None = None,
    shuffle_seed: int | None = None,
    generation_settings: dict[str, Any] | None = None,
) -> list[FrozenFamilyPackage]:
    """Export shuffled, opaque-ID packages for the three supported evidence conditions.

    The private owner key is written outside the model-facing package tree. Model package
    records never contain answers, intervention states, family IDs, or source file stems.
    """
    source_dir = source_dir.resolve(strict=True)
    package_root = package_root.resolve()
    owner_key_path = owner_key_path.resolve()
    if package_root == owner_key_path or package_root in owner_key_path.parents:
        raise ValidationError(
            "owner_key_inside_package", "Owner key must be outside model package."
        )
    if package_root.exists() and any(package_root.iterdir()):
        raise ValidationError("package_output_not_empty", "Package output must be new or empty.")
    if owner_key_path.exists():
        raise ValidationError("owner_key_exists", "Refusing to overwrite an existing owner key.")

    records = _load_source_records(source_dir)
    salt = id_salt if id_salt is not None else secrets.token_bytes(32)
    settings = dict(generation_settings or DEFAULT_GENERATION_SETTINGS)
    conditions = (
        InputCondition.IMAGE_QUESTION,
        InputCondition.QUESTION_ONLY,
        InputCondition.GRAPH_QUESTION,
    )
    base_seed = shuffle_seed if shuffle_seed is not None else secrets.randbits(64)
    package_root.mkdir(parents=True, exist_ok=True)
    owner_rows: list[dict[str, Any]] = []
    packages: list[FrozenFamilyPackage] = []
    for condition_index, condition in enumerate(conditions):
        name = condition.value
        condition_dir = package_root / name
        condition_dir.mkdir()
        ids = {record["stem"]: _opaque_id(salt, name, record["stem"]) for record in records}
        order = list(records)
        random.Random(base_seed + condition_index * 1009).shuffle(order)
        request_lines: list[bytes] = []
        item_hashes: list[dict[str, Any]] = []
        for record in order:
            request_id = ids[record["stem"]]
            row: dict[str, Any] = {
                "request_id": request_id,
                "question": record["question"],
                "response_schema": answer_response_schema("boolean"),
                "generation_settings": settings,
                "input_condition": condition.value,
            }
            image_hash: str | None = None
            graph_hash: str | None = None
            if condition == InputCondition.IMAGE_QUESTION:
                image_name = f"{request_id}.png"
                (condition_dir / image_name).write_bytes(record["image_bytes"])
                row["image_file"] = image_name
                image_hash = _sha256(record["image_bytes"])
            elif condition == InputCondition.GRAPH_QUESTION:
                evidence = neutral_graph_evidence(record["graph"])
                row["graph_evidence"] = evidence
                graph_hash = _sha256(evidence.encode())
            encoded = json.dumps(row, sort_keys=True, separators=(",", ":")).encode() + b"\n"
            request_lines.append(encoded)
            item_hashes.append(
                {
                    "request_id": request_id,
                    "request_sha256": _sha256(encoded),
                    "image_sha256": image_hash,
                    "graph_evidence_sha256": graph_hash,
                }
            )
            owner_rows.append(
                {
                    "input_condition": condition.value,
                    "request_id": request_id,
                    "family_id": record["family"],
                    "state": record["state"],
                    "answer": record["answer"],
                    "source_stem": record["stem"],
                    "image_sha256": image_hash,
                    "graph_evidence_sha256": graph_hash,
                }
            )
        requests_bytes = b"".join(request_lines)
        (condition_dir / "requests.jsonl").write_bytes(requests_bytes)
        manifest = {
            "package_version": PACKAGE_VERSION,
            "input_condition": condition.value,
            "request_count": len(order),
            "request_order_sha256": _sha256(requests_bytes),
            "records": item_hashes,
            "response_schema": answer_response_schema("boolean"),
            "generation_settings": settings,
            "limitations": [
                "Development family package; not independently reviewed.",
                "No model predictions are included.",
                "Graph condition tests reasoning from supplied structure, not image extraction.",
            ],
        }
        manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        (condition_dir / "package_manifest.json").write_bytes(manifest_bytes)
        packages.append(FrozenFamilyPackage(condition_dir, owner_key_path, manifest))

    owner_key_path.parent.mkdir(parents=True, exist_ok=True)
    owner_key = {
        "key_version": "pidfactory_family_owner_key_v1",
        "source_manifest_sha256": _sha256((source_dir / "family_manifest.json").read_bytes()),
        "packages": owner_rows,
    }
    owner_key_path.write_text(
        json.dumps(owner_key, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return packages


def verify_intervention_family_package(package_dir: Path) -> dict[str, Any]:
    """Validate a frozen model package and reject answer/family leakage or byte tampering."""
    package_dir = package_dir.resolve(strict=True)
    manifest = json.loads((package_dir / "package_manifest.json").read_text(encoding="utf-8"))
    condition = InputCondition(manifest["input_condition"])
    raw_requests = (package_dir / "requests.jsonl").read_bytes()
    if _sha256(raw_requests) != manifest["request_order_sha256"]:
        raise ValidationError(
            "request_file_hash_mismatch", "requests.jsonl hash differs from manifest."
        )
    rows = [json.loads(line) for line in raw_requests.splitlines()]
    declared = {record["request_id"]: record for record in manifest["records"]}
    if len(rows) != manifest["request_count"] or len(rows) != len(declared):
        raise ValidationError("request_count_mismatch", "Package request count is inconsistent.")
    seen: set[str] = set()
    allowed_fields = {
        "request_id",
        "question",
        "response_schema",
        "generation_settings",
        "input_condition",
        "image_file",
        "graph_evidence",
    }
    for row, line in zip(rows, raw_requests.splitlines(keepends=True), strict=True):
        request_id = row.get("request_id")
        if (
            not isinstance(request_id, str)
            or len(request_id) != 25
            or not request_id.startswith("item-")
            or any(character not in "0123456789abcdef" for character in request_id[5:])
            or request_id in seen
            or request_id not in declared
        ):
            raise ValidationError("request_id_invalid", "Request IDs must be unique and declared.")
        seen.add(request_id)
        if set(row) - allowed_fields:
            raise ValidationError(
                "forbidden_model_field", "Model package contains unsupported metadata."
            )
        if any(key in row for key in ("answer", "state", "family_id", "oracle", "source_stem")):
            raise ValidationError(
                "answer_key_leak", "Model package contains private family metadata."
            )
        if row["input_condition"] != condition.value:
            raise ValidationError(
                "condition_mismatch", "Request condition differs from package manifest."
            )
        record_manifest = declared[request_id]
        if _sha256(line) != record_manifest["request_sha256"]:
            raise ValidationError(
                "request_record_hash_mismatch", f"Request record changed: {request_id}."
            )
        if condition == InputCondition.IMAGE_QUESTION:
            if "graph_evidence" in row:
                raise ValidationError(
                    "image_condition_leak", "Image condition cannot include graph text."
                )
            filename = row.get("image_file")
            if not filename or Path(filename).name != filename:
                raise ValidationError(
                    "image_reference_invalid", "Image reference must be a local filename."
                )
            image_path = package_dir / filename
            if not image_path.is_file():
                raise ValidationError("image_missing", f"Model input image missing: {filename}.")
            image_bytes = image_path.read_bytes()
            if _sha256(image_bytes) != record_manifest["image_sha256"]:
                raise ValidationError(
                    "image_hash_mismatch", f"Model input image changed: {filename}."
                )
            try:
                with Image.open(io.BytesIO(image_bytes)) as image:
                    image.verify()
                    if image.format != "PNG":
                        raise ValueError("not PNG")
            except (OSError, ValueError) as exc:
                raise ValidationError(
                    "model_image_invalid", f"Model input image is not a valid PNG: {filename}."
                ) from exc
        elif condition == InputCondition.QUESTION_ONLY and (
            "image_file" in row or "graph_evidence" in row
        ):
            raise ValidationError(
                "question_only_leak", "Question-only record contains visual evidence."
            )
        elif condition == InputCondition.GRAPH_QUESTION and (
            "image_file" in row or not isinstance(row.get("graph_evidence"), str)
        ):
            raise ValidationError(
                "graph_condition_invalid", "Graph condition must contain graph text only."
            )
        elif (
            condition == InputCondition.GRAPH_QUESTION
            and _sha256(row["graph_evidence"].encode()) != record_manifest["graph_evidence_sha256"]
        ):
            raise ValidationError("graph_evidence_hash_mismatch", "Graph evidence changed.")
    expected_files = {"requests.jsonl", "package_manifest.json"}
    if condition == InputCondition.IMAGE_QUESTION:
        expected_files.update(row["image_file"] for row in rows)
    actual_files = {path.name for path in package_dir.iterdir() if path.is_file()}
    if actual_files != expected_files:
        raise ValidationError("package_file_set_mismatch", "Package contains unmanifested files.")
    return {
        "ok": True,
        "input_condition": condition.value,
        "request_count": len(rows),
        "request_order_sha256": _sha256(raw_requests),
        "package_files": len(actual_files),
    }
