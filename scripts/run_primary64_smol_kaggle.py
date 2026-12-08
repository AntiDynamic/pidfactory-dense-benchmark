"""Run the frozen answer-free primary package with pinned SmolVLM2 on Kaggle GPU."""

from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

MODEL_ID = "HuggingFaceTB/SmolVLM2-2.2B-Instruct"
MODEL_REVISION = "be92141c8d0ceb98596a923c308ac2bbb4a7c466"
TRANSFORMERS_VERSION = "4.57.1"
INPUT_PACKAGE = Path("/kaggle/input/pidfactory-primary64-eval-v1")
INPUT_ROOT = Path("/kaggle/input")
WORK = Path("/kaggle/working/pidfactory_primary64_smol2")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _find_package() -> Path:
    if (INPUT_PACKAGE / "manifest.json").is_file():
        return INPUT_PACKAGE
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
    rows: list[dict[str, Any]] = [
        json.loads(line) for line in request_bytes.decode().splitlines() if line
    ]
    if len(rows) != manifest["request_count"]:
        raise ValueError("request count mismatch")
    expected_files = {"README.md", "manifest.json", "requests.jsonl", "responses_template.jsonl"}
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


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    package = _find_package()
    manifest, rows = _verify_package(package)

    import torch  # type: ignore[import-not-found]

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle kernel has no CUDA GPU; no requests were submitted")
    gpu_devices = [
        {
            "name": torch.cuda.get_device_properties(index).name,
            "total_memory_bytes": torch.cuda.get_device_properties(index).total_memory,
        }
        for index in range(torch.cuda.device_count())
    ]
    install = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--quiet",
            "--no-deps",
            "transformers==4.57.1",
            "tokenizers==0.22.1",
            "huggingface_hub==0.36.0",
            "accelerate==1.15.0",
            "timm==1.0.15",
            "einops==0.8.1",
            "num2words==0.5.14",
        ],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (WORK / "dependency_install.log").write_text(install.stdout, encoding="utf-8")
    if install.returncode:
        raise RuntimeError(f"pinned dependencies failed: {install.stdout[-3000:]}")

    transformers = importlib.import_module("transformers")
    accelerate = importlib.import_module("accelerate")
    if transformers.__version__ != TRANSFORMERS_VERSION:
        raise RuntimeError(f"unexpected Transformers version {transformers.__version__}")
    processor = transformers.AutoProcessor.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
    )
    model_class = getattr(transformers, "AutoModelForImageTextToText", None)
    if model_class is None:
        raise RuntimeError("Transformers lacks AutoModelForImageTextToText")
    model = model_class.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        torch_dtype=torch.float16,
        device_map="auto",
        low_cpu_mem_usage=True,
        attn_implementation="sdpa",
    ).eval()
    processor_config = {
        field: getattr(processor.image_processor, field)
        for field in ("size", "max_image_size", "do_image_splitting", "do_resize")
        if getattr(processor.image_processor, field, None) is not None
    }
    runtime = {
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "dataset_requests_sha256": manifest["requests_sha256"],
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "transformers_version": transformers.__version__,
        "accelerate_version": accelerate.__version__,
        "gpu_devices": gpu_devices,
        "device_map": "auto",
        "model_device_map": getattr(model, "hf_device_map", None),
        "precision": "float16",
        "quantization": None,
        "attention_implementation": "sdpa",
        "image_processor": processor_config,
        "generation": {"do_sample": False, "max_new_tokens": 48},
    }
    (WORK / "runtime.json").write_text(json.dumps(runtime, indent=2, sort_keys=True) + "\n")

    output = WORK / "responses.jsonl"
    (WORK / "responses.metadata.json").write_text(
        json.dumps(runtime, indent=2, sort_keys=True) + "\n"
    )
    with output.open("w", encoding="utf-8") as stream:
        for index, row in enumerate(rows, start=1):
            request_id = row["request_id"]
            result: dict[str, object] = {
                "request_id": request_id,
                "request_sha256": row["request_sha256"],
                "status": "request_error",
                "raw_response": "",
                "error": None,
                "model_id": MODEL_ID,
                "model_revision": MODEL_REVISION,
                "runtime_metadata": {},
            }
            start = time.perf_counter()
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
                        "content": [{"type": "image"}, {"type": "text", "text": prompt}],
                    }
                ]
                templated = processor.apply_chat_template(
                    messages,
                    tokenize=False,
                    add_generation_prompt=True,
                )
                inputs = processor(
                    text=templated,
                    images=[image],
                    return_tensors="pt",
                ).to(model.device)
                with torch.inference_mode():
                    generated = model.generate(
                        **inputs,
                        do_sample=False,
                        max_new_tokens=48,
                    )
                tail = generated[:, inputs["input_ids"].shape[-1] :]
                raw = processor.batch_decode(
                    tail,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=False,
                )[0].strip()
                result.update(
                    {
                        "status": "ok" if raw else "empty_response",
                        "raw_response": raw,
                        "runtime_metadata": {
                            "original_image_dimensions": list(image.size),
                            "input_token_count": int(inputs["input_ids"].shape[-1]),
                            "pixel_values_shape": list(inputs["pixel_values"].shape)
                            if "pixel_values" in inputs
                            else None,
                            "generated_token_count": int(tail.shape[-1]),
                        },
                    }
                )
                del inputs, generated, tail
                torch.cuda.empty_cache()
            except Exception as error:
                result["error"] = f"{type(error).__name__}: {error}"
                torch.cuda.empty_cache()
            result["latency_ms"] = round((time.perf_counter() - start) * 1000)
            stream.write(json.dumps(result, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            import os

            os.fsync(stream.fileno())
            print(
                json.dumps(
                    {
                        "completed": index,
                        "total": len(rows),
                        "request_id": request_id,
                        "status": result["status"],
                        "latency_ms": result["latency_ms"],
                    }
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
