"""Private Kaggle worker for the frozen primary-64 InternVL3.5 evaluation."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any
from zipfile import ZipFile

from PIL import Image

MODEL_ID = "OpenGVLab/InternVL3_5-8B-Instruct"
MODEL_REVISION = "27506812aa9914804018996329e895977ee2d0c8"
TRANSFORMERS_VERSION = "4.57.1"
DATASET_INPUT = Path("/kaggle/input/pidfactory-primary64-eval-v1")
INPUT_ROOT = Path("/kaggle/input")
WORK = Path("/kaggle/working/pidfactory_primary64_internvl35")
EXTRACT = Path("/kaggle/working/primary64_internvl_inputs")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(data: dict[str, object]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def _find_package_or_archive() -> tuple[Path | None, Path | None]:
    if (DATASET_INPUT / "manifest.json").is_file() and (DATASET_INPUT / "requests.jsonl").is_file():
        return DATASET_INPUT, None
    packages = sorted(
        path.parent
        for path in INPUT_ROOT.rglob("manifest.json")
        if (path.parent / "requests.jsonl").is_file() and any(path.parent.glob("images/*.png"))
    )
    if len(packages) == 1:
        return packages[0], None
    archives = sorted(INPUT_ROOT.rglob("primary64_model_inputs.zip"))
    if len(archives) == 1:
        return None, archives[0]
    raise FileNotFoundError(
        f"expected one primary64 package or archive under {INPUT_ROOT}; "
        f"packages={packages}, archives={archives}"
    )


def _verify_package(package: Path, archive_sha: str | None = None) -> dict[str, object]:
    manifest = json.loads((package / "manifest.json").read_text())
    request_bytes = (package / "requests.jsonl").read_bytes()
    if _sha(request_bytes) != manifest["requests_sha256"]:
        raise ValueError("request package fingerprint mismatch")
    requests = [json.loads(line) for line in request_bytes.decode().splitlines() if line]
    if len(requests) != manifest["request_count"]:
        raise ValueError("request count does not match manifest")
    expected_files = {"README.md", "manifest.json", "requests.jsonl", "responses_template.jsonl"}
    for request in requests:
        fingerprint = request["request_sha256"]
        unhashed = {key: value for key, value in request.items() if key != "request_sha256"}
        if _sha(_canonical(unhashed)) != fingerprint:
            raise ValueError(f"request hash mismatch: {request['request_id']}")
        image_rel = request["image"]
        if (
            not isinstance(image_rel, str)
            or PurePosixPath(image_rel).is_absolute()
            or ".." in PurePosixPath(image_rel).parts
        ):
            raise ValueError(f"unsafe image path: {image_rel}")
        image_path = package / image_rel
        image_bytes = image_path.read_bytes()
        if _sha(image_bytes) != request["image_sha256"]:
            raise ValueError(f"image hash mismatch: {request['request_id']}")
        with Image.open(image_path) as image:
            image.verify()
            if image.format != "PNG":
                raise ValueError(f"image is not PNG: {request['request_id']}")
        expected_files.add(image_rel)
    actual_files = {str(path.relative_to(package)) for path in package.rglob("*") if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("archive has missing or unallowlisted files")
    return {
        "archive_sha256": archive_sha,
        "requests_sha256": manifest["requests_sha256"],
        "request_count": len(requests),
    }


def _internvl_grid(width: int, height: int, max_tiles: int = 4) -> tuple[int, int]:
    aspect = width / height
    ratios = {
        (columns, rows)
        for count in range(1, max_tiles + 1)
        for columns in range(1, count + 1)
        for rows in range(1, count + 1)
        if 1 <= columns * rows <= max_tiles
    }
    ordered = sorted(ratios, key=lambda ratio: ratio[0] * ratio[1])
    target = (1, 1)
    best_difference = float("inf")
    for ratio in ordered:
        difference = abs(aspect - ratio[0] / ratio[1])
        if difference < best_difference:
            best_difference = difference
            target = ratio
        elif difference == best_difference and width * height > (
            0.5 * 448 * 448 * ratio[0] * ratio[1]
        ):
            target = ratio
    return target


def _tiles(image: Image.Image, torch: Any) -> tuple[Any, int, tuple[int, int]]:
    import torchvision.transforms as transforms  # type: ignore[import-not-found]
    from torchvision.transforms.functional import (  # type: ignore[import-not-found]
        InterpolationMode,
    )

    target = _internvl_grid(*image.size)
    resized = image.resize((448 * target[0], 448 * target[1]), Image.Resampling.BICUBIC)
    tiles = [
        resized.crop((col * 448, row * 448, (col + 1) * 448, (row + 1) * 448))
        for row in range(target[1])
        for col in range(target[0])
    ]
    if len(tiles) > 1:
        tiles.append(image.resize((448, 448), Image.Resampling.BICUBIC))
    transform = transforms.Compose(
        [
            transforms.Lambda(lambda item: item.convert("RGB")),
            transforms.Resize((448, 448), interpolation=InterpolationMode.BICUBIC),
            transforms.ToTensor(),
            transforms.Normalize((0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),
        ]
    )
    return torch.stack([transform(tile) for tile in tiles]), len(tiles), target


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    package, archive = _find_package_or_archive()
    archive_sha = None
    if archive is not None:
        archive_sha = _sha(archive.read_bytes())
        if EXTRACT.exists():
            import shutil

            shutil.rmtree(EXTRACT)
        EXTRACT.mkdir(parents=True)
        with ZipFile(archive) as archive_file:
            for name in archive_file.namelist():
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"unsafe path in answer-free archive: {name}")
            archive_file.extractall(EXTRACT)
        package = EXTRACT
    if package is None:
        raise FileNotFoundError("Kaggle input package was not resolved")
    package_facts = _verify_package(package, archive_sha)

    import torch  # type: ignore[import-not-found]

    if not torch.cuda.is_available():
        raise RuntimeError("Kaggle kernel has no CUDA device; no model requests were submitted")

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
    config = transformers.AutoConfig.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        trust_remote_code=True,
    )
    config.use_flash_attn = False
    if hasattr(config, "llm_config"):
        config.llm_config._attn_implementation = "eager"
    model = transformers.AutoModel.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        config=config,
        trust_remote_code=True,
        torch_dtype=torch.float16,
        device_map="auto",
        low_cpu_mem_usage=True,
        use_flash_attn=False,
        attn_implementation="eager",
    ).eval()
    tokenizer = transformers.AutoTokenizer.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        trust_remote_code=True,
        use_fast=False,
    )
    runtime = {
        **package_facts,
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "python_version": sys.version,
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "transformers_version": transformers.__version__,
        "accelerate_version": accelerate.__version__,
        "gpu_devices": gpu_devices,
        "precision": "float16",
        "quantization": None,
        "device_map": "auto",
        "model_device_map": getattr(model, "hf_device_map", None),
        "attention_implementation": "eager",
        "remote_code_revision_pinned": True,
        "processor": "InternVL dynamic 448px grid, max four tiles plus thumbnail",
        "generation": {"do_sample": False, "max_new_tokens": 48},
        "prompt_contract": "same image/question/instruction text as Qwen primary64",
    }
    (WORK / "runtime.json").write_text(json.dumps(runtime, indent=2, sort_keys=True) + "\n")

    requests = [
        json.loads(line)
        for line in (package / "requests.jsonl").read_text().splitlines()
        if line.strip()
    ]
    output_path = WORK / "responses.jsonl"
    metadata_path = WORK / "responses.metadata.json"
    metadata = {
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "requests_sha256": package_facts["requests_sha256"],
        "runtime": runtime,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    started = time.time()
    with output_path.open("w", encoding="utf-8") as stream:
        for index, row in enumerate(requests, start=1):
            request_id = row["request_id"]
            response: dict[str, object] = {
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
                pixel_values, tile_count, grid = _tiles(image, torch)
                pixel_values = pixel_values.to(device=model.device, dtype=torch.float16)
                prompt = (
                    "Use only the provided image and question. The diagram is synthetic for evaluation.\n\n"
                    f"{row['prompt']}\n\n{row['response_instruction']}"
                )
                with torch.inference_mode():
                    raw = model.chat(
                        tokenizer,
                        pixel_values,
                        prompt,
                        {"do_sample": False, "max_new_tokens": 48},
                        history=None,
                        return_history=False,
                    ).strip()
                response.update(
                    {
                        "status": "ok" if raw else "empty_response",
                        "raw_response": raw,
                        "runtime_metadata": {
                            "original_image_dimensions": list(image.size),
                            "tile_count": tile_count,
                            "tile_grid": list(grid),
                            "tile_size": [448, 448],
                        },
                    }
                )
                del pixel_values
                torch.cuda.empty_cache()
            except Exception as error:
                response["error"] = f"{type(error).__name__}: {error}"
                torch.cuda.empty_cache()
            response["latency_ms"] = round((time.perf_counter() - start) * 1000)
            stream.write(json.dumps(response, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            print(
                json.dumps(
                    {
                        "completed": index,
                        "total": len(requests),
                        "request_id": request_id,
                        "status": response["status"],
                        "latency_ms": response["latency_ms"],
                    }
                ),
                flush=True,
            )
    summary = {
        "request_count": len(requests),
        "started_unix": started,
        "finished_unix": time.time(),
        "runtime": runtime,
    }
    (WORK / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print("PRIMARY64_SUMMARY", json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
