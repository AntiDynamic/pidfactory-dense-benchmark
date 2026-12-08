#!/usr/bin/env python3
"""Run the frozen primary-64 package with pinned SmolVLM2 on Colab CPU."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

MODEL_ID = "HuggingFaceTB/SmolVLM2-2.2B-Instruct"
MODEL_REVISION = "be92141c8d0ceb98596a923c308ac2bbb4a7c466"
TRANSFORMERS_VERSION = "4.57.1"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _completed(output: Path, request_map: dict[str, dict[str, Any]]) -> set[str]:
    if not output.exists():
        return set()
    done: set[str] = set()
    for line in output.read_text().splitlines():
        row = json.loads(line)
        request_id = row.get("request_id")
        request = request_map.get(request_id)
        if (
            request is None
            or row.get("request_sha256") != request["request_sha256"]
            or request_id in done
        ):
            raise ValueError("resume output has an unknown, duplicate, or changed request")
        done.add(request_id)
    return done


def run(
    package: Path,
    output: Path,
    *,
    max_new_tokens: int = 48,
) -> dict[str, Any]:
    import torch  # type: ignore[import-not-found]
    import transformers  # type: ignore[import-not-found]
    from PIL import Image

    if transformers.__version__ != TRANSFORMERS_VERSION:
        raise RuntimeError(
            f"expected Transformers {TRANSFORMERS_VERSION}; found {transformers.__version__}"
        )
    if torch.cuda.is_available():
        raise RuntimeError("this run is the authorized CPU configuration; CUDA appeared")

    manifest = json.loads((package / "manifest.json").read_text())
    request_bytes = (package / "requests.jsonl").read_bytes()
    if _sha(request_bytes) != manifest["requests_sha256"]:
        raise ValueError("request package hash mismatch")
    requests = [json.loads(line) for line in request_bytes.decode().splitlines() if line]
    request_map = {row["request_id"]: row for row in requests}
    if len(request_map) != len(requests):
        raise ValueError("duplicate request IDs")
    for row in requests:
        supplied = row["request_sha256"]
        unhashed = {key: value for key, value in row.items() if key != "request_sha256"}
        if _sha(_canonical(unhashed)) != supplied:
            raise ValueError(f"request fingerprint mismatch: {row['request_id']}")
        if _sha((package / row["image"]).read_bytes()) != row["image_sha256"]:
            raise ValueError(f"image fingerprint mismatch: {row['request_id']}")

    thread_count = min(4, os.cpu_count() or 1)
    torch.set_num_threads(thread_count)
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
        torch_dtype=torch.float32,
        device_map="cpu",
        low_cpu_mem_usage=True,
        attn_implementation="sdpa",
    ).eval()

    processor_image = getattr(processor, "image_processor", None)
    processor_config: dict[str, Any] = {}
    for field in ("size", "max_image_size", "do_image_splitting", "do_resize"):
        value = getattr(processor_image, field, None)
        if value is not None:
            processor_config[field] = value
    contract = {
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "transformers": transformers.__version__,
        "torch": torch.__version__,
        "runtime_device": "cpu",
        "cpu_count": os.cpu_count(),
        "torch_threads": thread_count,
        "precision": "float32",
        "quantization": None,
        "image_processor": processor_config,
        "generation": {"do_sample": False, "max_new_tokens": max_new_tokens},
        "request_package_sha256": _sha(request_bytes),
    }
    metadata_path = output.with_suffix(".metadata.json")
    if metadata_path.exists():
        if json.loads(metadata_path.read_text()) != contract:
            raise ValueError("resume metadata does not match this model/input contract")
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text(json.dumps(contract, indent=2, sort_keys=True) + "\n")

    done = _completed(output, request_map)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("a", encoding="utf-8") as stream:
        for index, row in enumerate(requests, start=1):
            request_id = row["request_id"]
            if request_id in done:
                continue
            started = time.perf_counter()
            status = "request_error"
            raw = ""
            error_text = None
            input_metadata: dict[str, Any] = {}
            try:
                with Image.open(package / row["image"]) as source:
                    image = source.convert("RGB")
                    original_size = list(image.size)
                prompt = (
                    "Use only the provided image and question. The diagram is synthetic for evaluation.\n\n"
                    f"{row['prompt']}\n\n{row['response_instruction']}"
                )
                conversation = [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image"},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ]
                templated = processor.apply_chat_template(
                    conversation,
                    add_generation_prompt=True,
                )
                inputs = processor(
                    text=templated,
                    images=[image],
                    return_tensors="pt",
                ).to(model.device)
                input_metadata = {
                    "original_image_dimensions": original_size,
                    "input_token_count": int(inputs["input_ids"].shape[-1]),
                    "pixel_values_shape": list(inputs["pixel_values"].shape)
                    if "pixel_values" in inputs
                    else None,
                }
                with torch.inference_mode():
                    generated = model.generate(
                        **inputs,
                        do_sample=False,
                        max_new_tokens=max_new_tokens,
                    )
                tail = generated[0, inputs["input_ids"].shape[-1] :]
                raw = processor.decode(
                    tail,
                    skip_special_tokens=True,
                    clean_up_tokenization_spaces=False,
                ).strip()
                eos_config = model.generation_config.eos_token_id
                eos_ids = (
                    set()
                    if eos_config is None
                    else {int(eos_config)}
                    if isinstance(eos_config, int)
                    else {int(item) for item in eos_config}
                )
                generated_tokens = int(tail.shape[-1])
                eos_observed = any(int(token) in eos_ids for token in tail.tolist())
                hit_limit = generated_tokens >= max_new_tokens and not eos_observed
                status = "ok" if raw else "empty_response"
                input_metadata.update(
                    {
                        "generated_token_count": generated_tokens,
                        "eos_observed": eos_observed,
                        "generation_limit_reached": hit_limit,
                        "termination_condition": "eos"
                        if eos_observed
                        else "max_new_tokens"
                        if hit_limit
                        else "other",
                    }
                )
            except Exception as exc:  # keep the frozen run moving; preserve failures
                error_text = f"{type(exc).__name__}: {exc}"
            record = {
                "request_id": request_id,
                "request_sha256": row["request_sha256"],
                "raw_response": raw,
                "status": status,
                "error": error_text,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "model_id": MODEL_ID,
                "model_revision": MODEL_REVISION,
                "runtime_metadata": input_metadata,
            }
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            print(
                json.dumps(
                    {
                        "completed": index,
                        "total": len(requests),
                        "status": status,
                        "latency_ms": record["latency_ms"],
                    }
                ),
                flush=True,
            )
    return contract


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=Path("/content/primary64"))
    parser.add_argument(
        "--output", type=Path, default=Path("/content/primary64_smol_responses.jsonl")
    )
    parser.add_argument("--max-new-tokens", type=int, default=48)
    # Colab's IPython launcher injects its own ``-f kernel.json`` arguments.
    args, _unknown = parser.parse_known_args()
    contract = run(args.package, args.output, max_new_tokens=args.max_new_tokens)
    print(json.dumps(contract, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
