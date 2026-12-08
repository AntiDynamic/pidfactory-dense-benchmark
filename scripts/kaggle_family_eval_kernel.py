"""Private Kaggle entry point for qualified multi-architecture smoke inference."""

from __future__ import annotations

import hashlib
import importlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zipfile import ZipFile

GPU = "NvidiaL4"
BUNDLE_SHA256 = "40d4749d69a2e614644dbd7320d987d28af33491c0cbcd74cadca67c037cafee"
INPUT_ROOT = Path("/kaggle/input")
WORK = Path("/kaggle/working/pidfactory_eval")
EXTRACT = Path("/kaggle/working/pidfactory_bundle")
PHASE = "qwen8_full_v6"


def _input_tree() -> list[str]:
    if not INPUT_ROOT.is_dir():
        return []
    return sorted(
        str(path.relative_to(INPUT_ROOT)) for path in INPUT_ROOT.rglob("*") if path.is_file()
    )


def _find_package() -> tuple[Path, Path, str]:
    """Locate the extracted package or extract the exact frozen ZIP bundle."""
    if not INPUT_ROOT.is_dir():
        raise FileNotFoundError(
            f"Kaggle input root is missing; visible inputs: {_input_tree()[:40]}"
        )
    package_candidates = sorted(
        path
        for path in INPUT_ROOT.rglob("family_inference_inputs_v1")
        if path.is_dir()
        and (path / "image_question" / "package_manifest.json").is_file()
        and (path / "question_only" / "package_manifest.json").is_file()
        and (path / "graph_question" / "package_manifest.json").is_file()
    )
    runner_candidates = sorted(INPUT_ROOT.rglob("run_multimodel_family_eval.py"))
    if package_candidates and runner_candidates:
        return package_candidates[0], runner_candidates[0], "extracted_dataset_files"

    for bundle in sorted(INPUT_ROOT.rglob("family_eval_colab_bundle_v1.zip")):
        actual_hash = hashlib.sha256(bundle.read_bytes()).hexdigest()
        if actual_hash != BUNDLE_SHA256:
            raise ValueError(f"bundle hash mismatch at {bundle}: {actual_hash}")
        if EXTRACT.exists():
            shutil.rmtree(EXTRACT)
        EXTRACT.mkdir(parents=True)
        with ZipFile(bundle) as archive:
            archive.extractall(EXTRACT)
        package_root = EXTRACT / "family_inference_inputs_v1"
        runner = EXTRACT / "scripts" / "run_multimodel_family_eval.py"
        if package_root.is_dir() and runner.is_file():
            return package_root, runner, "verified_zip_bundle"
        raise FileNotFoundError("verified ZIP does not contain the frozen package and runner")
    raise FileNotFoundError(
        "no frozen package or recognized ZIP was found under /kaggle/input; "
        f"visible inputs: {_input_tree()[:80]}"
    )


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    print("KAGGLE_INPUT_FILES", _input_tree()[:80], flush=True)
    package_root, runner, input_mode = _find_package()

    accelerate = importlib.import_module("accelerate")
    safetensors = importlib.import_module("safetensors")
    torch = importlib.import_module("torch")
    # Phi-3.5's pinned publisher code targets the Transformers 4 API. Keep this
    # worker isolated from the existing Qwen environment and pin the compatible
    # adapter runtime for both smoke-tested models.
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
            "num2words==0.5.14",
            "docopt==0.6.2",
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    print("TRANSFORMERS_PIN_INSTALL", install.returncode, install.stdout[-2000:], flush=True)
    if install.returncode != 0:
        raise RuntimeError("unable to establish the pinned Transformers runtime")
    transformers = importlib.import_module("transformers")

    runtime = {
        "phase": PHASE,
        "input_mode": input_mode,
        "bundle_sha256": BUNDLE_SHA256 if input_mode == "verified_zip_bundle" else None,
        "gpu_available": torch.cuda.is_available(),
        "torch_version": torch.__version__,
        "cuda_version": torch.version.cuda,
        "transformers_version": transformers.__version__,
        "accelerate_version": accelerate.__version__,
        "safetensors_version": safetensors.__version__,
        "python_version": sys.version,
    }
    if not torch.cuda.is_available():
        raise RuntimeError(f"Kaggle did not provide CUDA GPU: {runtime}")
    runtime["gpu_devices"] = [
        {
            "name": torch.cuda.get_device_properties(index).name,
            "total_memory_bytes": torch.cuda.get_device_properties(index).total_memory,
        }
        for index in range(torch.cuda.device_count())
    ]
    (WORK / "kaggle_runtime.json").write_text(json.dumps(runtime, indent=2) + "\n")
    print("RUNTIME", json.dumps(runtime), flush=True)

    sys.path.insert(0, str(runner.parent))
    from run_qwen3vl_family_eval import verify_package

    for condition in ("image_question", "question_only", "graph_question"):
        manifest, rows = verify_package(package_root / condition)
        print(
            "VERIFIED_PACKAGE",
            manifest["input_condition"],
            len(rows),
            manifest["request_order_sha256"],
            flush=True,
        )

    summary: dict[str, object] = {"phase": PHASE, "started_unix": time.time(), "models": {}}
    models = summary["models"]
    assert isinstance(models, dict)
    model_jobs = (
        (
            "qwen3vl_8b",
            runner.with_name("run_qwen3vl_family_eval.py"),
            "8b",
            "8b",
        ),
    )
    for model_key, model_runner, cli_model, output_key in model_jobs:
        command = [
            sys.executable,
            str(model_runner),
            "--package-root",
            str(package_root),
            "--out",
            str(WORK),
            "--model",
            cli_model,
            "--label",
            PHASE,
            "--condition",
            "all",
        ]
        print("RUN", model_key, PHASE, flush=True)
        result = subprocess.run(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        (WORK / f"{model_key}_{PHASE}.log").write_text(result.stdout, encoding="utf-8")
        print(result.stdout, flush=True)
        model_record: dict[str, object] = {"returncode": result.returncode}
        if result.returncode != 0:
            model_record["runtime_error"] = result.stdout[-4000:]
        if result.returncode == 0:
            conditions: dict[str, list[dict[str, object]]] = {}
            label = PHASE
            for condition in ("image_question", "question_only", "graph_question"):
                path = WORK / output_key / label / f"{condition}.jsonl"
                conditions[condition] = [
                    json.loads(line)
                    for line in path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
            model_record["conditions"] = conditions
        models[model_key] = model_record
    summary["finished_unix"] = time.time()
    (WORK / f"{PHASE}_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("RUN_SUMMARY", json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
