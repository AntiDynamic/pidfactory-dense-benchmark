"""Run pinned Gemma 4 vision models on the frozen primary-64 Kaggle package."""

from __future__ import annotations

import gc
import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

TRANSFORMERS_VERSION = "5.20.0"
TOKENIZERS_VERSION = "0.23.1"
HUB_VERSION = "1.33.0"
INPUT_ROOT = Path("/kaggle/input")
WORK = Path("/kaggle/working/pidfactory_primary64_gemma4_v2")
MODEL_VARIANTS = (
    {
        "key": "gemma4_e2b",
        "model_id": "google/gemma-4-E2B-it",
        "revision": "4adf15748de9e1a0097b6274cee9c15836c41c37",
        "kaggle_model_path": "google/gemma-4/transformers/gemma-4-e2b-it/1",
        "kaggle_model_version": 1,
    },
    {
        "key": "gemma4_e4b",
        "model_id": "google/gemma-4-E4B-it",
        "revision": "4ecc2ba63bcac23ba4a767fc87025b1450f84c9c",
        "kaggle_model_path": "google/gemma-4/transformers/gemma-4-e4b-it/1",
        "kaggle_model_version": 1,
    },
    {
        "key": "gemma4_12b",
        "model_id": "google/gemma-4-12B-it",
        "revision": "43c9d014b231474fa7212dbb48a762566c2b255d",
        "kaggle_model_path": "google/gemma-4/transformers/gemma-4-12b-it/2",
        "kaggle_model_version": 2,
    },
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _extract_final_answer(decoded: str) -> tuple[str, str]:
    """Extract Gemma 4's final channel without retaining any thought channel."""
    text = decoded.strip()
    mode = "plain"
    if "<|channel>thought\n" in text:
        _, separator, text = text.partition("<channel|>")
        if not separator:
            return "", "incomplete_thought_channel"
        mode = "empty_thought_then_final"
    if "<|channel>final\n" in text:
        _, _, text = text.partition("<|channel>final\n")
        mode = "final_channel"
    if "<|turn>model\n" in text:
        _, _, text = text.rpartition("<|turn>model\n")
        mode = "model_turn_" + mode
    for ending in ("<turn|>", "<eos>", "<|tool_response>"):
        if ending in text:
            text = text.partition(ending)[0]
    return text.strip(), mode


def _find_package() -> Path:
    matches = sorted(
        path.parent
        for path in INPUT_ROOT.rglob("manifest.json")
        if (path.parent / "requests.jsonl").is_file() and any(path.parent.glob("images/*.png"))
    )
    if len(matches) != 1:
        raise FileNotFoundError(
            f"expected one primary64 package under {INPUT_ROOT}; found {matches}"
        )
    return matches[0]


def _verify_package(package: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manifest = json.loads((package / "manifest.json").read_text())
    request_bytes = (package / "requests.jsonl").read_bytes()
    if _sha(request_bytes) != manifest["requests_sha256"]:
        raise ValueError("request package hash mismatch")
    rows = [json.loads(line) for line in request_bytes.decode().splitlines() if line]
    if len(rows) != manifest["request_count"]:
        raise ValueError("request count mismatch")
    expected_files = {
        "README.md",
        "manifest.json",
        "requests.jsonl",
        "responses_template.jsonl",
    }
    for row in rows:
        unhashed = {key: value for key, value in row.items() if key != "request_sha256"}
        if _sha(_canonical(unhashed)) != row["request_sha256"]:
            raise ValueError(f"request hash mismatch: {row['request_id']}")
        image_name = row["image"]
        image_path = package / image_name
        if _sha(image_path.read_bytes()) != row["image_sha256"]:
            raise ValueError(f"image hash mismatch: {row['request_id']}")
        with Image.open(image_path) as image:
            image.verify()
            if image.format != "PNG":
                raise ValueError(f"image is not PNG: {row['request_id']}")
        expected_files.add(image_name)
    actual_files = {str(path.relative_to(package)) for path in package.rglob("*") if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("package contains missing or unallowlisted files")
    return manifest, rows


def _install_dependencies() -> str:
    command = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--quiet",
        f"transformers=={TRANSFORMERS_VERSION}",
        f"tokenizers=={TOKENIZERS_VERSION}",
        f"huggingface_hub=={HUB_VERSION}",
        "safetensors==0.8.0",
        "accelerate==1.15.0",
    ]
    process = subprocess.run(
        command,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (WORK / "dependency_install.log").write_text(process.stdout, encoding="utf-8")
    if process.returncode:
        raise RuntimeError(f"pinned dependencies failed: {process.stdout[-4000:]}")
    return process.stdout


def _run_model(
    variant: dict[str, str],
    package: Path,
    manifest: dict[str, Any],
    rows: list[dict[str, Any]],
    torch: Any,
    transformers: Any,
    accelerate: Any,
) -> dict[str, Any]:
    key = variant["key"]
    model_id = variant["model_id"]
    revision = variant["revision"]
    kaggle_model_path = variant["kaggle_model_path"]
    local_model_path = INPUT_ROOT / "models" / kaggle_model_path
    out_dir = WORK / key
    cache_candidates = [
        Path("/tmp") / f"pidfactory_{key}_hf_cache",
        Path("/kaggle/temp") / f"pidfactory_{key}_hf_cache",
        WORK / f"{key}_hf_cache",
    ]
    cache_candidates = [path for path in cache_candidates if path.parent.exists()]
    cache_dir = max(
        cache_candidates,
        key=lambda path: shutil.disk_usage(path.parent).free,
    )
    free_disk_bytes = shutil.disk_usage(cache_dir.parent).free
    out_dir.mkdir(parents=True, exist_ok=True)
    device_count = torch.cuda.device_count()
    gpu_devices = [
        {
            "name": torch.cuda.get_device_properties(index).name,
            "total_memory_bytes": torch.cuda.get_device_properties(index).total_memory,
        }
        for index in range(device_count)
    ]
    runtime: dict[str, Any] = {
        "model_id": model_id,
        "upstream_hf_revision_reference": revision,
        "kaggle_model_source": kaggle_model_path,
        "kaggle_model_version": variant["kaggle_model_version"],
        "dataset_requests_sha256": manifest["requests_sha256"],
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "transformers_version": transformers.__version__,
        "accelerate_version": accelerate.__version__,
        "gpu_devices": gpu_devices,
        "device_map": "auto",
        "precision": "float16",
        "quantization": None,
        "image_token_budget": 560,
        "cache_dir": str(cache_dir),
        "cache_parent_free_bytes_before_download": free_disk_bytes,
        "generation": {"do_sample": False, "max_new_tokens": 48},
    }
    (out_dir / "runtime.json").write_text(
        json.dumps(runtime, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    processor = None
    model = None
    try:
        processor_class = transformers.AutoProcessor
        model_class = transformers.AutoModelForMultimodalLM
        if not local_model_path.is_dir():
            raise FileNotFoundError(f"Kaggle model input is not mounted: {local_model_path}")
        processor = processor_class.from_pretrained(
            str(local_model_path), local_files_only=True, padding_side="left"
        )
        image_processor = processor.image_processor
        if not hasattr(image_processor, "max_soft_tokens"):
            raise RuntimeError("Gemma image processor has no max_soft_tokens setting")
        image_processor.max_soft_tokens = 560
        max_memory: dict[int | str, str] = {
            **{index: "14500MiB" for index in range(device_count)},
            "cpu": "32GiB",
        }
        model = model_class.from_pretrained(
            str(local_model_path),
            local_files_only=True,
            dtype=torch.float16,
            device_map="auto",
            max_memory=max_memory,
            low_cpu_mem_usage=True,
            attn_implementation="eager",
        ).eval()
        runtime.update(
            {
                "model_device_map": getattr(model, "hf_device_map", None),
                "processor_class": type(processor).__name__,
                "image_processor_class": type(image_processor).__name__,
                "actual_image_token_budget": image_processor.max_soft_tokens,
            }
        )
        (out_dir / "runtime.json").write_text(
            json.dumps(runtime, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        response_path = out_dir / "responses.jsonl"
        with response_path.open("w", encoding="utf-8") as stream:
            for index, row in enumerate(rows, start=1):
                request_id = row["request_id"]
                result: dict[str, Any] = {
                    "request_id": request_id,
                    "request_sha256": row["request_sha256"],
                    "status": "request_error",
                    "raw_response": "",
                    "error": None,
                    "model_id": model_id,
                    "model_source_version": variant["kaggle_model_version"],
                    "runtime_metadata": {},
                }
                started = time.perf_counter()
                try:
                    with Image.open(package / row["image"]) as source:
                        image = source.convert("RGB")
                    prompt = (
                        "Use only the provided image and question. The diagram is synthetic for evaluation.\n\n"
                        f"{row['prompt']}\n\n{row['response_instruction']}"
                    )
                    messages = [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "image",
                                    "url": str(package / row["image"]),
                                },
                                {"type": "text", "text": prompt},
                            ],
                        }
                    ]
                    inputs = processor.apply_chat_template(
                        messages,
                        tokenize=True,
                        return_dict=True,
                        return_tensors="pt",
                        add_generation_prompt=True,
                        enable_thinking=False,
                    ).to(model.device)
                    input_len = inputs["input_ids"].shape[-1]
                    with torch.inference_mode():
                        generated = model.generate(
                            **inputs,
                            do_sample=False,
                            max_new_tokens=48,
                        )
                    tail = generated[:, input_len:]
                    # Preserve Gemma 4's control tokens to identify the final
                    # channel, but persist only user-facing content, never thought.
                    decoded = processor.decode(
                        tail[0], skip_special_tokens=False, clean_up_tokenization_spaces=False
                    )
                    raw, response_channel = _extract_final_answer(decoded)
                    if not raw or "<pad>" in raw:
                        raise ValueError(
                            "Gemma response had no final answer or contained padding tokens"
                        )
                    result.update(
                        {
                            "status": "ok",
                            "raw_response": raw,
                            "runtime_metadata": {
                                "original_image_dimensions": list(image.size),
                                "input_token_count": int(input_len),
                                "generated_token_count": int(tail.shape[-1]),
                                "response_parser": "gemma4_control_token_parser_v1",
                                "response_channel": response_channel,
                                "ended_at_max_token_limit": int(tail.shape[-1]) >= 48,
                                "pixel_values_shape": list(inputs["pixel_values"].shape)
                                if "pixel_values" in inputs
                                else None,
                            },
                        }
                    )
                    del inputs, generated, tail
                    torch.cuda.empty_cache()
                except Exception as error:
                    result["error"] = f"{type(error).__name__}: {error}"
                    torch.cuda.empty_cache()
                result["latency_ms"] = round((time.perf_counter() - started) * 1000)
                stream.write(json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
                print(
                    json.dumps(
                        {
                            "model": key,
                            "completed": index,
                            "total": len(rows),
                            "request_id": request_id,
                            "status": result["status"],
                            "latency_ms": result["latency_ms"],
                        }
                    ),
                    flush=True,
                )
        runtime["response_file_sha256"] = _sha(response_path.read_bytes())
        runtime["n_responses"] = len(rows)
        runtime["n_success"] = sum(
            1
            for line in response_path.read_text(encoding="utf-8").splitlines()
            if json.loads(line).get("status") == "ok"
        )
        (out_dir / "responses.metadata.json").write_text(
            json.dumps(runtime, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        if runtime["n_success"] != len(rows):
            return {
                "model": key,
                "status": "incomplete",
                "n_success": runtime["n_success"],
                "n_requests": len(rows),
                "runtime": runtime,
            }
        return {"model": key, "status": "complete", "runtime": runtime}
    except Exception as error:
        failure = {
            "model_id": model_id,
            "upstream_hf_revision_reference": revision,
            "kaggle_model_source": kaggle_model_path,
            "kaggle_model_version": variant["kaggle_model_version"],
            "status": "model_error",
            "error": f"{type(error).__name__}: {error}",
        }
        (out_dir / "failure.json").write_text(
            json.dumps(failure, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return {"model": key, **failure}
    finally:
        del model, processor
        gc.collect()
        torch.cuda.empty_cache()
        shutil.rmtree(cache_dir, ignore_errors=True)


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    package = _find_package()
    manifest, rows = _verify_package(package)
    import torch  # type: ignore[import-not-found]

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle kernel has no CUDA GPU; no requests were submitted")
    _install_dependencies()
    transformers = importlib.import_module("transformers")
    accelerate = importlib.import_module("accelerate")
    if transformers.__version__ != TRANSFORMERS_VERSION:
        raise RuntimeError(f"unexpected Transformers version {transformers.__version__}")
    selected_key = os.environ.get("PIDFACTORY_GEMMA_VARIANT", "gemma4_12b")
    selected = [variant for variant in MODEL_VARIANTS if variant["key"] == selected_key]
    if len(selected) != 1:
        raise ValueError(f"unsupported PIDFACTORY_GEMMA_VARIANT={selected_key!r}")
    request_limit = int(os.environ.get("PIDFACTORY_GEMMA_REQUEST_LIMIT", "0"))
    if request_limit < 0:
        raise ValueError("PIDFACTORY_GEMMA_REQUEST_LIMIT must be nonnegative")
    selected_rows = rows[:request_limit] if request_limit else rows
    results = [
        _run_model(selected[0], package, manifest, selected_rows, torch, transformers, accelerate)
    ]
    (WORK / "run_summary.json").write_text(
        json.dumps(
            {"requests_sha256": manifest["requests_sha256"], "results": results},
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"run_summary": results}, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
