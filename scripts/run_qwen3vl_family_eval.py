"""Run one frozen intervention-family package with Qwen3-VL in a GPU runtime.

This runner is intentionally cloud-focused and imports Transformers only after GPU preflight.
It never reads the private owner key.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image

MODEL_REVISIONS = {
    "2b": ("Qwen/Qwen3-VL-2B-Instruct", "89644892e4d85e24eaac8bacfd4f463576704203"),
    "4b": ("Qwen/Qwen3-VL-4B-Instruct", "ebb281ec70b05090aa6165b016eac8ec08e71b17"),
    "8b": ("Qwen/Qwen3-VL-8B-Instruct", "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b"),
}
PROMPT_VERSION = "pidfactory_boolean_json_v2"
PROMPT_INSTRUCTION = (
    "Answer the question using only the provided evidence. Return exactly one JSON object with "
    'keys "answer" and "confidence". For a yes/no answer, "answer" must be the unquoted JSON '
    'boolean literal true or false (never the string "true" or "false"). Use the exact string '
    '"ABSTAIN" only if the provided evidence is insufficient. Confidence may be a number or null.'
)
MIN_PIXELS = 224 * 224
MAX_PIXELS = 1_048_576
RESOLUTION_SWEEP_PIXELS = (524_288, 1_048_576, 2_097_152, 4_194_304)


def validate_pixel_budget(max_pixels: int) -> int:
    """Accept only the frozen baseline or documented resolution-sweep ceilings."""
    if max_pixels not in RESOLUTION_SWEEP_PIXELS:
        choices = ", ".join(str(value) for value in RESOLUTION_SWEEP_PIXELS)
        raise ValueError(f"max_pixels must be one of: {choices}")
    if max_pixels < MIN_PIXELS:
        raise ValueError(f"max_pixels must be at least min_pixels ({MIN_PIXELS})")
    return max_pixels


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_package(package_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Verify package manifests, each request record, and every supplied image byte."""
    manifest = json.loads((package_dir / "package_manifest.json").read_text(encoding="utf-8"))
    requests_bytes = (package_dir / "requests.jsonl").read_bytes()
    if sha256_bytes(requests_bytes) != manifest["request_order_sha256"]:
        raise ValueError(f"requests hash mismatch in {package_dir}")
    rows = [json.loads(line) for line in requests_bytes.splitlines()]
    records = {record["request_id"]: record for record in manifest["records"]}
    if len(records) != len(rows) or len(rows) != manifest["request_count"]:
        raise ValueError(f"request count mismatch in {package_dir}")
    expected_files = {"package_manifest.json", "requests.jsonl"}
    for row, line in zip(rows, requests_bytes.splitlines(keepends=True), strict=True):
        item = records.get(row.get("request_id"))
        if item is None or sha256_bytes(line) != item["request_sha256"]:
            raise ValueError(f"request record integrity failure: {row.get('request_id')}")
        if row.get("input_condition") != manifest["input_condition"]:
            raise ValueError("request/package condition mismatch")
        if any(field in row for field in ("answer", "state", "family_id", "oracle", "source_stem")):
            raise ValueError("model-facing package contains answer-bearing metadata")
        if manifest["input_condition"] == "image_question":
            if "graph_evidence" in row:
                raise ValueError("image package request unexpectedly contains graph evidence")
            name = row.get("image_file")
            if not isinstance(name, str) or Path(name).name != name:
                raise ValueError("invalid image file reference")
            expected_files.add(name)
            image_bytes = (package_dir / name).read_bytes()
            if sha256_bytes(image_bytes) != item["image_sha256"]:
                raise ValueError(f"image integrity failure: {name}")
            with Image.open(io.BytesIO(image_bytes)) as image:
                image.verify()
                if image.format != "PNG":
                    raise ValueError(f"model image is not PNG: {name}")
        elif manifest["input_condition"] == "graph_question":
            if "image_file" in row:
                raise ValueError("graph package request unexpectedly contains image bytes")
            evidence = row.get("graph_evidence")
            if (
                not isinstance(evidence, str)
                or sha256_bytes(evidence.encode()) != item["graph_evidence_sha256"]
            ):
                raise ValueError("graph evidence integrity failure")
        elif manifest["input_condition"] == "question_only":
            if "image_file" in row or "graph_evidence" in row:
                raise ValueError("question-only package contains visual evidence")
        else:
            raise ValueError("unsupported input condition")
        answer_schema = row.get("response_schema", {}).get("properties", {}).get("answer")
        if answer_schema != {"anyOf": [{"type": "boolean"}, {"const": "ABSTAIN"}]}:
            raise ValueError("package response schema is not the expected Boolean contract")
    actual_files = {path.name for path in package_dir.iterdir() if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("package contains missing or unmanifested files")
    return manifest, rows


def normalize_response(raw: str) -> tuple[str, bool | None, dict[str, Any] | None]:
    """Normalize only an explicit JSON Boolean or ABSTAIN; retain everything else as invalid."""
    candidates = [raw.strip()]
    match = re.search(r"\{[^{}]*\}", raw, flags=re.DOTALL)
    if match and match.group(0) not in candidates:
        candidates.append(match.group(0))
    parsed: dict[str, Any] | None = None
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            parsed = value
            break
    if parsed is None or "answer" not in parsed:
        return "invalid_response", None, parsed
    value = parsed["answer"]
    if isinstance(value, bool):
        return "ok", value, parsed
    if isinstance(value, str) and value.strip().upper() == "ABSTAIN":
        return "abstain", None, parsed
    return "invalid_response", None, parsed


def _request_text(row: dict[str, Any]) -> str:
    question = str(row["question"])
    condition = str(row["input_condition"])
    if condition == "graph_question":
        evidence = str(row["graph_evidence"])
        question = f"Graph evidence (visible entities and typed connections):\n{evidence}\n\nQuestion: {question}"
    return f"{PROMPT_INSTRUCTION}\n\n{question}"


def _load_results(path: Path, request_ids: set[str]) -> set[str]:
    if not path.exists():
        return set()
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        request_id = row.get("request_id")
        if request_id not in request_ids or request_id in seen:
            raise ValueError("existing results contain an unknown or duplicate request ID")
        seen.add(request_id)
    return seen


def run_condition(
    *,
    model: Any,
    processor: Any,
    torch: Any,
    model_id: str,
    revision: str,
    package_dir: Path,
    output_path: Path,
    runtime_metadata: dict[str, Any],
    max_pixels: int = MAX_PIXELS,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run independent one-turn requests and append durable normalized response rows."""
    manifest, rows = verify_package(package_dir)
    request_ids = {str(row["request_id"]) for row in rows}
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive")
        rows = rows[:limit]
        request_ids = {str(row["request_id"]) for row in rows}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path = output_path.with_suffix(".metadata.json")
    run_metadata = {
        "model_id": model_id,
        "model_revision": revision,
        "input_condition": manifest["input_condition"],
        "package_request_order_sha256": manifest["request_order_sha256"],
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": sha256_bytes(PROMPT_INSTRUCTION.encode()),
        "precision": "float16",
        "quantization": None,
        "attention_implementation": "sdpa",
        "max_pixels": max_pixels,
        "min_pixels": MIN_PIXELS,
        "generation": {"do_sample": False, "max_new_tokens": 64},
        "runtime": runtime_metadata,
    }
    if output_path.exists() and not metadata_path.exists():
        raise ValueError("refusing to resume output without matching run metadata")
    if metadata_path.exists():
        existing_meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        for key, value in run_metadata.items():
            if existing_meta.get(key) != value:
                raise ValueError(f"resume metadata mismatch for {key}")
    else:
        metadata_path.write_text(json.dumps(run_metadata, indent=2, sort_keys=True) + "\n")

    completed = _load_results(output_path, request_ids)
    mode = "a" if output_path.exists() else "w"
    with output_path.open(mode, encoding="utf-8") as result_file:
        for index, row in enumerate(rows):
            request_id = str(row["request_id"])
            if request_id in completed:
                continue
            inputs = None
            started = time.perf_counter()
            output: dict[str, Any] = {
                "request_id": request_id,
                "status": "request_error",
                "answer": None,
                "raw_response": "",
                "model_id": model_id,
                "model_revision": revision,
                "input_condition": manifest["input_condition"],
                "request_sha256": next(
                    item["request_sha256"]
                    for item in manifest["records"]
                    if item["request_id"] == request_id
                ),
                "prompt_version": PROMPT_VERSION,
                "latency_ms": None,
                "native_image_size": None,
                "native_image_area_pixels": None,
                "processor_image_grid_thw": None,
                "processor_image_grid_cells": None,
                "processor_visual_tokens_estimate": None,
                "processor_image_size_pixels": None,
                "processor_image_area_pixels": None,
                "processor_image_area_ratio": None,
                "processor_pixel_values_shape": None,
                "processor_input_ids_shape": None,
                "error": None,
            }
            try:
                content: list[dict[str, Any]] = []
                if manifest["input_condition"] == "image_question":
                    image_bytes = (package_dir / row["image_file"]).read_bytes()
                    with Image.open(io.BytesIO(image_bytes)) as opened:
                        image = opened.convert("RGB")
                    output["native_image_size"] = [int(image.width), int(image.height)]
                    native_area = int(image.width * image.height)
                    output["native_image_area_pixels"] = native_area
                    content.append({"type": "image", "image": image})
                content.append({"type": "text", "text": _request_text(row)})
                messages = [{"role": "user", "content": content}]
                inputs = processor.apply_chat_template(
                    messages,
                    tokenize=True,
                    add_generation_prompt=True,
                    return_dict=True,
                    return_tensors="pt",
                ).to(model.device)
                if "image_grid_thw" in inputs:
                    image_grid = inputs["image_grid_thw"].detach().cpu().tolist()
                    output["processor_image_grid_thw"] = image_grid
                    patch_size = getattr(processor.image_processor, "patch_size", None)
                    merge_size = getattr(processor.image_processor, "merge_size", None)
                    output["processor_patch_size"] = patch_size
                    if len(image_grid) == 1 and len(image_grid[0]) >= 3:
                        temporal, grid_height, grid_width = (
                            int(value) for value in image_grid[0][:3]
                        )
                        grid_cells = temporal * grid_height * grid_width
                        output["processor_image_grid_cells"] = grid_cells
                        if merge_size and grid_cells % (int(merge_size) ** 2) == 0:
                            output["processor_visual_tokens_estimate"] = grid_cells // (
                                int(merge_size) ** 2
                            )
                    if patch_size and len(image_grid) == 1 and len(image_grid[0]) >= 3:
                        processed_size = [
                            int(image_grid[0][2]) * int(patch_size),
                            int(image_grid[0][1]) * int(patch_size),
                        ]
                        processed_area = processed_size[0] * processed_size[1]
                        output["processor_image_size_pixels"] = processed_size
                        output["processor_image_area_pixels"] = processed_area
                        output["processor_image_area_ratio"] = round(
                            processed_area / native_area, 6
                        )
                if "pixel_values" in inputs:
                    output["processor_pixel_values_shape"] = list(inputs["pixel_values"].shape)
                output["processor_input_ids_shape"] = list(inputs["input_ids"].shape)
                torch.cuda.reset_peak_memory_stats()
                with torch.inference_mode():
                    generated = model.generate(
                        **inputs,
                        do_sample=False,
                        max_new_tokens=64,
                    )
                generated_tokens = generated[0, inputs["input_ids"].shape[-1] :]
                raw = processor.decode(
                    generated_tokens,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=False,
                ).strip()
                status, answer, parsed = normalize_response(raw)
                output.update(
                    {
                        "status": status,
                        "answer": answer,
                        "raw_response": raw,
                        "parsed_json": parsed,
                        "cuda_peak_memory_allocated_bytes": torch.cuda.max_memory_allocated(),
                    }
                )
            except Exception as exc:  # errors are data; preserve and continue to next item
                output["error"] = f"{type(exc).__name__}: {exc}"
                torch.cuda.empty_cache()
            output["latency_ms"] = round((time.perf_counter() - started) * 1000)
            result_file.write(json.dumps(output, ensure_ascii=False, sort_keys=True) + "\n")
            result_file.flush()
            os.fsync(result_file.fileno())
            del inputs
            torch.cuda.empty_cache()
            print(f"{index + 1}/{len(rows)} {request_id} {output['status']}", flush=True)
    return {
        "condition": manifest["input_condition"],
        "selected": len(rows),
        "newly_written": len(rows) - len(completed),
        "output": str(output_path),
        "metadata": str(metadata_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", choices=tuple(MODEL_REVISIONS), required=True)
    parser.add_argument(
        "--condition",
        choices=("all", "image_question", "question_only", "graph_question"),
        default="all",
    )
    parser.add_argument("--limit", type=int, help="Run first N shuffled requests per condition")
    parser.add_argument("--label", default="full", help="Output namespace such as smoke or full")
    parser.add_argument(
        "--max-pixels",
        type=int,
        choices=RESOLUTION_SWEEP_PIXELS,
        default=MAX_PIXELS,
        help="Qwen processor pixel ceiling; default 1 MP is the frozen primary condition",
    )
    args = parser.parse_args()
    args.max_pixels = validate_pixel_budget(args.max_pixels)

    import importlib

    torch = importlib.import_module("torch")

    if not torch.cuda.is_available():
        raise SystemExit(
            "CUDA GPU is required. In Colab choose Runtime > Change runtime type > GPU."
        )
    transformers = importlib.import_module("transformers")
    AutoProcessor = transformers.AutoProcessor
    Qwen3VLForConditionalGeneration = transformers.Qwen3VLForConditionalGeneration

    model_id, revision = MODEL_REVISIONS[args.model]
    gpu_devices = [
        {
            "name": torch.cuda.get_device_properties(index).name,
            "total_memory_bytes": torch.cuda.get_device_properties(index).total_memory,
        }
        for index in range(torch.cuda.device_count())
    ]
    gpu = torch.cuda.get_device_properties(0)
    print(
        json.dumps(
            {
                "gpu": gpu.name,
                "gpu_total_memory_bytes": gpu.total_memory,
                "gpu_devices": gpu_devices,
                "torch_version": torch.__version__,
                "cuda_version": torch.version.cuda,
                "transformers_version": __import__("transformers").__version__,
                "model_id": model_id,
                "model_revision": revision,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    processor = AutoProcessor.from_pretrained(
        model_id,
        revision=revision,
        min_pixels=MIN_PIXELS,
        max_pixels=args.max_pixels,
    )
    runtime_metadata = {
        "gpu": gpu.name,
        "gpu_total_memory_bytes": gpu.total_memory,
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "transformers_version": transformers.__version__,
        "python_version": sys.version,
        "precision": "float16",
        "quantization": None,
        "attention_implementation": "sdpa",
        "min_pixels": MIN_PIXELS,
        "max_pixels": args.max_pixels,
        "processor_patch_size": getattr(processor.image_processor, "patch_size", None),
        "device_map": "auto",
        "gpu_devices": gpu_devices,
    }
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        model_id,
        revision=revision,
        torch_dtype=torch.float16,
        device_map="auto",
        low_cpu_mem_usage=True,
        attn_implementation="sdpa",
    ).eval()
    runtime_metadata["model_device_map"] = getattr(model, "hf_device_map", None)
    conditions = (
        ("image_question", "question_only", "graph_question")
        if args.condition == "all"
        else (args.condition,)
    )
    results = []
    for condition in conditions:
        package_dir = args.package_root / condition
        results.append(
            run_condition(
                model=model,
                processor=processor,
                torch=torch,
                model_id=model_id,
                revision=revision,
                package_dir=package_dir,
                output_path=args.out / args.model / args.label / f"{condition}.jsonl",
                runtime_metadata=runtime_metadata,
                max_pixels=args.max_pixels,
                limit=args.limit,
            )
        )
    summary = {
        "model_id": model_id,
        "model_revision": revision,
        "runtime": runtime_metadata,
        "runtime_utc": datetime.now(UTC).isoformat(),
        "results": results,
    }
    summary_path = args.out / args.model / args.label / "run_summary.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
