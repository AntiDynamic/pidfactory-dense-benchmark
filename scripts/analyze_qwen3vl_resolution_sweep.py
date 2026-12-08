"""Join cloud preprocessing measurements to private SVG label-size metadata locally.

This owner-side analysis reads the private key and source SVGs, but writes no answers, family
states, source stems, or tag strings. Never copy the private key to the inference runtime.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from statistics import median
from typing import Any
from xml.etree import ElementTree as ET

from PIL import Image

try:
    from scripts.run_qwen3vl_family_eval import RESOLUTION_SWEEP_PIXELS, sha256_bytes
    from scripts.run_qwen3vl_resolution_sweep import _pixel_label
except (
    ModuleNotFoundError
):  # Direct `python scripts/analyze_qwen3vl_resolution_sweep.py` execution.
    from run_qwen3vl_family_eval import RESOLUTION_SWEEP_PIXELS, sha256_bytes
    from run_qwen3vl_resolution_sweep import _pixel_label

TAG_PATTERN = re.compile(r"\b[A-Z]{1,4}-\d{3,5}\b")


def _svg_tag_font_sizes(svg_path: Path, png_size: tuple[int, int]) -> dict[str, float]:
    root = ET.parse(svg_path).getroot()
    view_box = tuple(float(value) for value in root.attrib["viewBox"].split())
    if len(view_box) != 4 or view_box[2] <= 0 or view_box[3] <= 0:
        raise ValueError(f"invalid SVG viewBox in {svg_path}")
    scale_y = png_size[1] / view_box[3]
    font_sizes: dict[str, float] = {}
    for element in root.iter():
        if not element.tag.endswith("text"):
            continue
        label = "".join(element.itertext()).strip()
        raw_size = element.attrib.get("font-size")
        if label and raw_size:
            match = re.match(r"^([0-9]+(?:\.[0-9]+)?)", raw_size)
            if match:
                font_sizes[label] = float(match.group(1)) * scale_y
    return font_sizes


def analyze_resolution_sweep(
    *,
    package_root: Path,
    output_root: Path,
    owner_key_path: Path,
    source_diagrams: Path,
    model_key: str,
    out_path: Path,
) -> dict[str, Any]:
    image_package = package_root / "image_question"
    requests = [
        json.loads(line)
        for line in (image_package / "requests.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    request_by_id = {row["request_id"]: row for row in requests}
    if len(request_by_id) != len(requests):
        raise ValueError("duplicate request IDs in frozen image package")
    owner_key = json.loads(owner_key_path.read_text(encoding="utf-8"))
    owner_by_id = {
        row["request_id"]: row
        for row in owner_key["packages"]
        if row["input_condition"] == "image_question"
    }
    if set(owner_by_id) != set(request_by_id):
        raise ValueError("private owner mapping does not match the frozen image package")

    rows_by_budget: dict[int, list[dict[str, Any]]] = {}
    summaries: list[dict[str, Any]] = []
    for budget in RESOLUTION_SWEEP_PIXELS:
        path = output_root / model_key / _pixel_label(budget) / "image_question.jsonl"
        if not path.exists():
            raise FileNotFoundError(path)
        rows = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        ids = [row["request_id"] for row in rows]
        if len(ids) != len(set(ids)) or not set(ids).issubset(request_by_id):
            raise ValueError(f"unknown or duplicate request IDs at {budget} pixels")
        rows_by_budget[budget] = rows
        native_to_processed_ratios: list[float] = []
        processed_label_sizes: list[float] = []
        for row in rows:
            request = request_by_id[row["request_id"]]
            owner = owner_by_id[row["request_id"]]
            image_path = image_package / request["image_file"]
            if sha256_bytes(image_path.read_bytes()) != owner["image_sha256"]:
                raise ValueError("image bytes differ from the private owner mapping")
            with Image.open(image_path) as image:
                native_size = image.size
            source_stem = owner.get("source_stem")
            if not isinstance(source_stem, str) or Path(source_stem).name != source_stem:
                raise ValueError("invalid private source-stem mapping")
            font_sizes = _svg_tag_font_sizes(source_diagrams / f"{source_stem}.svg", native_size)
            referenced_tags = set(TAG_PATTERN.findall(request["question"]))
            referenced_sizes = [font_sizes[tag] for tag in referenced_tags if tag in font_sizes]
            if referenced_tags and len(referenced_sizes) != len(referenced_tags):
                raise ValueError("could not measure every question-referenced SVG tag")
            processed_size = row.get("processor_image_size_pixels")
            processed_sizes: list[float] = []
            if processed_size and native_size[1] > 0:
                scale_y = int(processed_size[1]) / native_size[1]
                processed_sizes = [round(value * scale_y, 3) for value in referenced_sizes]
                if row.get("status") in ("ok", "abstain"):
                    native_to_processed_ratios.append(scale_y)
                    processed_label_sizes.extend(processed_sizes)
            row["_owner_resolution_metrics"] = {
                "native_referenced_label_em_height_px": [
                    round(value, 3) for value in referenced_sizes
                ],
                "processed_referenced_label_em_height_px": processed_sizes,
            }

        for row in rows:
            metrics = row.pop("_owner_resolution_metrics")
            row.update(metrics)
        summaries.append(
            {
                "max_pixels": budget,
                "label": _pixel_label(budget),
                "n": len(rows),
                "answered_n": sum(row["status"] in ("ok", "abstain") for row in rows),
                "median_native_to_processed_scale_y": (
                    round(median(native_to_processed_ratios), 6)
                    if native_to_processed_ratios
                    else None
                ),
                "median_processed_referenced_label_em_height_px": (
                    round(median(processed_label_sizes), 3) if processed_label_sizes else None
                ),
                "min_processed_referenced_label_em_height_px": (
                    round(min(processed_label_sizes), 3) if processed_label_sizes else None
                ),
            }
        )

    reference_ids = [row["request_id"] for row in rows_by_budget[RESOLUTION_SWEEP_PIXELS[0]]]
    if not reference_ids:
        raise ValueError("resolution sweep has no model request rows")
    for budget in RESOLUTION_SWEEP_PIXELS[1:]:
        if [row["request_id"] for row in rows_by_budget[budget]] != reference_ids:
            raise ValueError("resolution conditions do not preserve request ordering")

    report = {
        "experiment": "qwen3vl_image_resolution_sensitivity_v1",
        "model_key": model_key,
        "package": "family_inference_inputs_v1/image_question",
        "package_request_count": len(requests),
        "selected_count": len(reference_ids),
        "partial_package_subset": len(reference_ids) < len(requests),
        "conditions": summaries,
        "limitations": [
            "SVG font-size projected through the observed resize is a nominal em-height estimate, not an ink-mask glyph bounding box.",
            "The private owner key and source SVGs were used locally and are not part of model inputs or this report.",
            "One intervention family is not a replicated diagram-complexity sample.",
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--owner-key", type=Path, required=True)
    parser.add_argument("--source-diagrams", type=Path, required=True)
    parser.add_argument("--model", choices=("2b", "4b"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = analyze_resolution_sweep(
        package_root=args.package_root,
        output_root=args.output_root,
        owner_key_path=args.owner_key,
        source_diagrams=args.source_diagrams,
        model_key=args.model,
        out_path=args.out,
    )
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
