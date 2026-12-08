"""Run a paired Qwen3-VL image-resolution sensitivity pilot.

This is a separate experimental condition. It reuses the frozen image-question package,
question wording, request order, model revision, and decoding settings while changing only
the processor's maximum pixel budget. The default sweep ceilings are 0.5, 1, 2, and 4 MP.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from .run_qwen3vl_family_eval import (
        MODEL_REVISIONS,
        RESOLUTION_SWEEP_PIXELS,
        sha256_bytes,
        verify_package,
    )
except ImportError:  # Direct `python scripts/run_qwen3vl_resolution_sweep.py` execution.
    from run_qwen3vl_family_eval import (
        MODEL_REVISIONS,
        RESOLUTION_SWEEP_PIXELS,
        sha256_bytes,
        verify_package,
    )


def _pixel_label(max_pixels: int) -> str:
    names = {
        524_288: "0p5mp",
        1_048_576: "1mp",
        2_097_152: "2mp",
        4_194_304: "4mp",
    }
    return f"resolution_{names[max_pixels]}"


def run_sweep(
    *,
    package_root: Path,
    output_root: Path,
    model_key: str,
    runner_path: Path,
    max_pixels_values: tuple[int, ...] = RESOLUTION_SWEEP_PIXELS,
    limit: int | None = None,
) -> dict[str, Any]:
    """Run a fixed image package at registered pixel ceilings, preserving every output."""
    if model_key not in MODEL_REVISIONS:
        raise ValueError(f"unsupported model key: {model_key}")
    if not max_pixels_values or len(set(max_pixels_values)) != len(max_pixels_values):
        raise ValueError("pixel budgets must be a nonempty unique sequence")
    if any(value not in RESOLUTION_SWEEP_PIXELS for value in max_pixels_values):
        raise ValueError("pixel budgets must use the registered 0.5/1/2/4 MP sweep values")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    package_dir = package_root / "image_question"
    package_manifest, requests = verify_package(package_dir)
    source_rows = requests[:limit] if limit is not None else requests
    request_ids = [row["request_id"] for row in source_rows]
    package_manifest_bytes = (package_dir / "package_manifest.json").read_bytes()
    requests_bytes = (package_dir / "requests.jsonl").read_bytes()
    image_package_hash = sha256_bytes(
        json.dumps(
            {
                "package_manifest_sha256": sha256_bytes(package_manifest_bytes),
                "requests_sha256": sha256_bytes(requests_bytes),
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    )
    output_root.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "experiment": "qwen3vl_image_resolution_sensitivity_v1",
        "started_utc": datetime.now(UTC).isoformat(),
        "model_key": model_key,
        "model_id": MODEL_REVISIONS[model_key][0],
        "model_revision": MODEL_REVISIONS[model_key][1],
        "input_condition": "image_question",
        "image_package_sha256": image_package_hash,
        "request_order_sha256": package_manifest["request_order_sha256"],
        "request_ids": request_ids,
        "selected_count": len(request_ids),
        "sweep_max_pixels": list(max_pixels_values),
        "runs": [],
        "limitations": [
            "Processor pixel budgets are ceilings; achieved dimensions are read from the actual model inputs.",
            "The 4 MP ceiling cannot add source detail beyond the 1800x1100 native PNGs (1.98 MP).",
            "This intervention family is not a replicated sample of diagram structures.",
            "Native and processed text-glyph dimensions are not manually reviewed by this runner.",
        ],
    }
    for max_pixels in max_pixels_values:
        label = _pixel_label(max_pixels)
        command = [
            sys.executable,
            str(runner_path),
            "--package-root",
            str(package_root),
            "--out",
            str(output_root),
            "--model",
            model_key,
            "--condition",
            "image_question",
            "--max-pixels",
            str(max_pixels),
            "--label",
            label,
        ]
        if limit is not None:
            command.extend(("--limit", str(limit)))
        started = time.perf_counter()
        completed = subprocess.run(command, check=False, text=True, capture_output=True)
        run_root = output_root / model_key / label
        log_path = run_root / "resolution_sweep.log"
        run_root.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            completed.stdout
            + ("\n--- STDERR ---\n" + completed.stderr if completed.stderr else ""),
            encoding="utf-8",
        )
        rows_path = run_root / "image_question.jsonl"
        returned_ids: list[str] = []
        if rows_path.exists():
            returned_ids = [
                json.loads(line)["request_id"]
                for line in rows_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        report["runs"].append(
            {
                "label": label,
                "max_pixels": max_pixels,
                "exit_code": completed.returncode,
                "wall_seconds": round(time.perf_counter() - started, 3),
                "output_jsonl": str(rows_path),
                "output_sha256": (
                    sha256_bytes(rows_path.read_bytes()) if rows_path.exists() else None
                ),
                "log_file": str(log_path),
                "returned_request_count": len(returned_ids),
                "request_id_order_matches": returned_ids == request_ids,
            }
        )
        print(
            json.dumps(report["runs"][-1], sort_keys=True),
            flush=True,
        )
    report["finished_utc"] = datetime.now(UTC).isoformat()
    report_path = output_root / model_key / "resolution_sweep_manifest.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", choices=tuple(MODEL_REVISIONS), required=True)
    parser.add_argument(
        "--runner",
        type=Path,
        default=Path(__file__).with_name("run_qwen3vl_family_eval.py"),
    )
    parser.add_argument("--limit", type=int, help="Optional prefix of the frozen shuffled requests")
    parser.add_argument(
        "--max-pixels",
        type=int,
        nargs="+",
        choices=RESOLUTION_SWEEP_PIXELS,
        default=list(RESOLUTION_SWEEP_PIXELS),
    )
    args = parser.parse_args()
    run_sweep(
        package_root=args.package_root,
        output_root=args.out,
        model_key=args.model,
        runner_path=args.runner,
        max_pixels_values=tuple(args.max_pixels),
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
