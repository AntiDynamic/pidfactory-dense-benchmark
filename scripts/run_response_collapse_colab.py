"""Execute a frozen response package on Colab with Qwen3-VL-2B.

The answer key is never read. GPU is preferred; CPU execution requires explicit
``PIDFACTORY_ALLOW_CPU=1``. Configure selection through ``PIDFACTORY_*``
environment variables when invoking this file with ``colab exec -f``.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

MODEL_ID = "Qwen/Qwen3-VL-2B-Instruct"
MODEL_REVISION = "89644892e4d85e24eaac8bacfd4f463576704203"
TRANSFORMERS_VERSION = "4.57.1"
MAX_PIXELS = 1_048_576
MIN_PIXELS = 224 * 224


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _install_runtime() -> None:
    import importlib.util
    import subprocess
    from importlib.metadata import PackageNotFoundError, version

    try:
        installed_transformers = version("transformers")
    except PackageNotFoundError:
        installed_transformers = None
    try:
        installed_accelerate = version("accelerate")
    except PackageNotFoundError:
        installed_accelerate = None

    if (
        installed_transformers != TRANSFORMERS_VERSION
        or installed_accelerate is None
        or importlib.util.find_spec("transformers") is None
        or importlib.util.find_spec("accelerate") is None
    ):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--upgrade",
                f"transformers=={TRANSFORMERS_VERSION}",
                "accelerate>=1.2,<2",
            ],
            check=True,
        )


def _strict_answer(raw: str, response_format: str, choices: dict[str, str] | None) -> bool | None:
    if response_format == "boolean_json":
        try:
            parsed = json.loads(raw.strip())
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict) or set(parsed) != {"answer"}:
            return None
        value = parsed["answer"]
        return value if isinstance(value, bool) else None
    if response_format == "plain_yes_no":
        value = raw.strip().upper()
        return value == "YES" if value in {"YES", "NO"} else None
    value = raw.strip().upper()
    if (
        value not in {"A", "B"}
        or choices is None
        or set(choices) != {"A", "B"}
        or set(choices.values()) != {"YES", "NO"}
    ):
        return None
    return choices[value] == "YES"


def _semantic_answer(raw: str, response_format: str, choices: dict[str, str] | None) -> bool | None:
    strict = _strict_answer(raw, response_format, choices)
    if strict is not None:
        return strict
    text = raw.strip()
    if response_format == "randomized_multiple_choice" and choices is not None:
        match = re.fullmatch(r"([AB])(?:[.):\s-]+(YES|NO))?", text, flags=re.IGNORECASE)
        if match:
            option = match.group(1).upper()
            mapped = choices[option].strip().upper()
            stated = match.group(2)
            if stated is None or stated.upper() == mapped:
                return mapped == "YES"
            return None
    if text.casefold() in {"yes", "no"}:
        return text.casefold() == "yes"
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[^{}]*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    value = parsed.get("answer") if isinstance(parsed, dict) else None
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().casefold() in {"true", "false"}:
        return value.strip().casefold() == "true"
    return None


def _completed_request_ids(output: Path, rows: list[dict[str, Any]]) -> set[str]:
    """Load resumable outputs only when each stored request hash still matches."""
    if not output.exists():
        return set()
    request_by_id = {row["request_id"]: row for row in rows}
    if len(request_by_id) != len(rows):
        raise ValueError("current request contract contains duplicate request IDs")
    completed: set[str] = set()
    for line in output.read_text().splitlines():
        result = json.loads(line)
        request_id = result.get("request_id")
        expected = request_by_id.get(request_id)
        if (
            expected is None
            or request_id in completed
            or result.get("request_sha256") != expected.get("request_sha256")
        ):
            raise ValueError("resume output contains unknown, duplicate, or changed requests")
        completed.add(request_id)
    return completed


def main() -> None:
    import torch
    import transformers
    from PIL import Image

    cuda_available = torch.cuda.is_available()
    allow_cpu = os.environ.get("PIDFACTORY_ALLOW_CPU", "0") == "1"
    if not cuda_available and not allow_cpu:
        raise RuntimeError("Colab did not provide CUDA; set PIDFACTORY_ALLOW_CPU=1 for CPU smoke")
    if transformers.__version__ != TRANSFORMERS_VERSION:
        raise RuntimeError(
            f"expected Transformers {TRANSFORMERS_VERSION}; got {transformers.__version__}"
        )

    package_zip = Path(
        os.environ.get("PIDFACTORY_PACKAGE_ZIP", "/content/response_collapse_diagnostic_v1.zip")
    )
    package_dir = Path(
        os.environ.get("PIDFACTORY_PACKAGE_DIR", "/content/response_collapse_diagnostic_v1")
    )
    output = Path(os.environ.get("PIDFACTORY_OUTPUT", "/content/predictions.jsonl"))
    package_dir.mkdir(parents=True, exist_ok=True)
    source_commit = os.environ.get("PIDFACTORY_REF", "uploaded-package")
    if not (package_dir / "requests.jsonl").is_file():
        if package_zip.is_file():
            with zipfile.ZipFile(package_zip) as archive:
                archive.extractall(package_dir)
        else:
            repository = os.environ.get(
                "PIDFACTORY_REPOSITORY",
                "https://github.com/priyanshuchawda/pidfactory-visual-benchmark.git",
            )
            clone_dir = Path("/content/pidfactory-visual-benchmark")
            if not clone_dir.exists():
                subprocess.run(
                    [
                        "git",
                        "clone",
                        "--depth",
                        "1",
                        "--branch",
                        "main",
                        repository,
                        str(clone_dir),
                    ],
                    check=True,
                )
            if source_commit != "uploaded-package" and source_commit != "main":
                subprocess.run(
                    ["git", "-C", str(clone_dir), "fetch", "--depth", "1", "origin", source_commit],
                    check=True,
                )
                subprocess.run(["git", "-C", str(clone_dir), "checkout", "FETCH_HEAD"], check=True)
            source_package = clone_dir / "docs/evidence/response_collapse_diagnostic_v1"
            if not (source_package / "requests.jsonl").is_file():
                raise FileNotFoundError(f"frozen package not found: {source_package}")
            package_dir = source_package
            source_commit = subprocess.run(
                ["git", "-C", str(clone_dir), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
    manifest = json.loads((package_dir / "manifest.json").read_text())
    request_bytes = (package_dir / "requests.jsonl").read_bytes()
    if _sha(request_bytes) != manifest["requests_sha256"]:
        raise ValueError("frozen requests hash mismatch")
    rows = [json.loads(line) for line in request_bytes.splitlines() if line]

    representation = os.environ.get("PIDFACTORY_REPRESENTATION")
    response_format = os.environ.get("PIDFACTORY_RESPONSE_FORMAT")
    level = os.environ.get("PIDFACTORY_LEVEL")
    if representation:
        rows = [row for row in rows if row["evidence_representation"] == representation]
    if response_format:
        rows = [row for row in rows if row["response_format"] == response_format]
    if level:
        rows = [row for row in rows if row["level"] == level]
    limit = int(os.environ.get("PIDFACTORY_LIMIT", "0"))
    if limit:
        rows = rows[:limit]
    selection_contract = {
        "representation": representation,
        "response_format": response_format,
        "level": level,
        "limit": limit,
        "selected_request_ids_sha256": _sha("\n".join(row["request_id"] for row in rows).encode()),
    }
    expected_ids: set[str] = set()
    for row in rows:
        supplied_hash = row["request_sha256"]
        unhashed = dict(row)
        unhashed["request_sha256"] = ""
        if (
            _sha(json.dumps(unhashed, sort_keys=True, separators=(",", ":")).encode())
            != supplied_hash
        ):
            raise ValueError(f"request integrity failure: {row['request_id']}")
        expected_ids.add(row["request_id"])
        if row["image"]:
            image_bytes = (package_dir / row["image"]).read_bytes()
            if _sha(image_bytes) != row["image_sha256"]:
                raise ValueError(f"image integrity failure: {row['request_id']}")

    gpu_devices = [
        {
            "index": index,
            "name": torch.cuda.get_device_properties(index).name,
            "total_memory_bytes": torch.cuda.get_device_properties(index).total_memory,
        }
        for index in range(torch.cuda.device_count())
    ]
    processor = transformers.AutoProcessor.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        min_pixels=MIN_PIXELS,
        max_pixels=MAX_PIXELS,
    )
    model = transformers.Qwen3VLForConditionalGeneration.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        dtype=torch.float16 if cuda_available else torch.float32,
        device_map="auto" if cuda_available else "cpu",
        low_cpu_mem_usage=True,
        attn_implementation="sdpa",
    ).eval()
    resolved_device_map = getattr(model, "hf_device_map", None)
    if resolved_device_map is not None:
        resolved_device_map = {
            str(key): str(value) if isinstance(value, torch.device) else value
            for key, value in resolved_device_map.items()
        }
    max_new_tokens = int(os.environ.get("PIDFACTORY_MAX_NEW_TOKENS", "64"))
    if max_new_tokens <= 0:
        raise ValueError("PIDFACTORY_MAX_NEW_TOKENS must be positive")
    metadata = {
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "transformers": transformers.__version__,
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "gpu_devices": gpu_devices,
        "precision": "float16" if cuda_available else "float32",
        "runtime_device": "cuda" if cuda_available else "cpu",
        "quantization": None,
        "device_map": resolved_device_map,
        "processor_min_pixels": MIN_PIXELS,
        "processor_max_pixels": MAX_PIXELS,
        "generation": {"do_sample": False, "max_new_tokens": max_new_tokens},
        "package_sha256": _sha(request_bytes),
        "source_commit": source_commit,
        "selection_contract": selection_contract,
    }
    metadata_path = output.with_suffix(".metadata.json")
    if metadata_path.exists():
        existing = json.loads(metadata_path.read_text())
        if existing != metadata:
            raise ValueError("resume contract differs from existing run metadata")
    else:
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")

    completed = _completed_request_ids(output, rows)
    if not completed.issubset(expected_ids):
        raise ValueError("resume output contains IDs outside the selected request contract")
    with output.open("a", encoding="utf-8") as stream:
        for index, row in enumerate(rows, 1):
            if row["request_id"] in completed:
                continue
            started = time.perf_counter()
            image = None
            content: list[dict[str, Any]] = []
            if row["image"]:
                image = Image.open(package_dir / row["image"]).convert("RGB")
                content.append({"type": "image", "image": image})
            if row["evidence_text"]:
                content.append(
                    {"type": "text", "text": row["evidence_text"] + "\n\n" + row["prompt"]}
                )
            else:
                content.append({"type": "text", "text": row["prompt"]})
            record: dict[str, Any] = {
                "request_id": row["request_id"],
                "task_id": row["task_id"],
                "request_sha256": row["request_sha256"],
                "evidence_representation": row["evidence_representation"],
                "response_format": row["response_format"],
                "level": row["level"],
                "model_id": MODEL_ID,
                "model_revision": MODEL_REVISION,
                "status": "request_error",
                "strict_answer": None,
                "semantic_answer": None,
                "raw_response": "",
                "latency_ms": None,
                "native_image_size": list(image.size) if image else None,
                "processor_pixel_values_shape": None,
                "processor_input_ids_shape": None,
                "processor_image_grid_thw": None,
                "input_token_count": None,
                "generated_token_count": None,
                "max_new_tokens": max_new_tokens,
                "eos_observed": None,
                "generation_limit_reached": None,
                "finish_reason": None,
                "error": None,
            }
            try:
                inputs = processor.apply_chat_template(
                    [{"role": "user", "content": content}],
                    tokenize=True,
                    add_generation_prompt=True,
                    return_dict=True,
                    return_tensors="pt",
                ).to(model.device)
                if "pixel_values" in inputs:
                    record["processor_pixel_values_shape"] = list(inputs["pixel_values"].shape)
                if "input_ids" in inputs:
                    record["processor_input_ids_shape"] = list(inputs["input_ids"].shape)
                    record["input_token_count"] = int(inputs["input_ids"].shape[-1])
                if "image_grid_thw" in inputs:
                    record["processor_image_grid_thw"] = (
                        inputs["image_grid_thw"].detach().cpu().tolist()
                    )
                if cuda_available:
                    torch.cuda.reset_peak_memory_stats()
                with torch.inference_mode():
                    generated = model.generate(
                        **inputs, do_sample=False, max_new_tokens=max_new_tokens
                    )
                tail = generated[0, inputs["input_ids"].shape[-1] :]
                generated_token_count = int(tail.shape[-1])
                eos_token_ids = model.generation_config.eos_token_id
                if eos_token_ids is None:
                    eos_ids: set[int] = set()
                elif isinstance(eos_token_ids, int):
                    eos_ids = {eos_token_ids}
                else:
                    eos_ids = {int(token_id) for token_id in eos_token_ids}
                eos_observed = any(int(token_id) in eos_ids for token_id in tail.tolist())
                limit_reached = generated_token_count >= max_new_tokens and not eos_observed
                raw = processor.decode(
                    tail, skip_special_tokens=True, clean_up_tokenization_spaces=False
                ).strip()
                record.update(
                    {
                        "raw_response": raw,
                        "generated_token_count": generated_token_count,
                        "eos_observed": eos_observed,
                        "generation_limit_reached": limit_reached,
                        "finish_reason": "eos"
                        if eos_observed
                        else "max_tokens"
                        if limit_reached
                        else "other",
                        "cuda_peak_memory_allocated_bytes": (
                            torch.cuda.max_memory_allocated() if cuda_available else None
                        ),
                    }
                )
                strict = _strict_answer(raw, row["response_format"], row.get("choice_map"))
                semantic = _semantic_answer(raw, row["response_format"], row.get("choice_map"))
                record.update(
                    {
                        "status": "ok" if strict is not None else "invalid_response",
                        "strict_answer": strict,
                        "semantic_answer": semantic,
                    }
                )
            except Exception as error:  # preserve first attempt; infrastructure errors are data
                record["error"] = f"{type(error).__name__}: {error}"
                record["status"] = (
                    "response_parse_error" if record["raw_response"] else "request_error"
                )
                if cuda_available:
                    torch.cuda.empty_cache()
            record["latency_ms"] = round((time.perf_counter() - started) * 1000)
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            print(
                json.dumps(
                    {
                        "progress": f"{index}/{len(rows)}",
                        "request_id": row["request_id"],
                        "condition": f"{row['evidence_representation']}:{row['response_format']}",
                        "status": record["status"],
                        "semantic_answer": record["semantic_answer"],
                        "latency_ms": record["latency_ms"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            if image is not None:
                image.close()
            if cuda_available:
                torch.cuda.empty_cache()
    print(
        json.dumps(
            {"completed": len(rows), "metadata": metadata, "output": str(output)}, sort_keys=True
        ),
        flush=True,
    )
    bundle = json.dumps(
        {
            "metadata": metadata,
            "predictions_jsonl": output.read_text(encoding="utf-8"),
        },
        sort_keys=True,
    ).encode("utf-8")
    encoded = base64.b64encode(gzip.compress(bundle)).decode("ascii")
    print(f"PIDFACTORY_RESULT_GZIP_BASE64:{encoded}", flush=True)


if __name__ == "__main__":
    _install_runtime()
    main()
