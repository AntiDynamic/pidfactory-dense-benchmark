#!/usr/bin/env python3
"""Render a representative simple/intermediate/advanced gallery from primary-64."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKAGE = ROOT / "docs/evidence/final_evaluation_v1/primary"


def build(package: Path) -> Path:
    manifest = json.loads((package / "manifest.json").read_text())
    owner_key = json.loads((ROOT / "runs/final_evaluation_v1_owner_key.private.json").read_text())
    requests = [json.loads(line) for line in (package / "requests.jsonl").read_text().splitlines()]
    ordered = sorted(
        requests,
        key=lambda request: (
            int(owner_key["records"][request["request_id"]]["complexity"].get("score", 0)),
            request["request_id"],
        ),
    )
    first_cut = len(ordered) // 3
    second_cut = 2 * len(ordered) // 3
    groups = [ordered[:first_cut], ordered[first_cut:second_cut], ordered[second_cut:]]
    names = ["Simple construction", "Intermediate construction", "Advanced construction"]
    canvas = Image.new("RGB", (1800, 3 * 510), "#eef2f7")
    draw = ImageDraw.Draw(canvas)
    title_font: Any
    detail_font: Any
    try:
        title_font = ImageFont.truetype("DejaVuSans.ttf", 24)
        detail_font = ImageFont.truetype("DejaVuSans.ttf", 16)
    except OSError:
        title_font = ImageFont.load_default()
        detail_font = ImageFont.load_default()
    representatives: list[dict[str, object]] = []
    for row, (name, group) in enumerate(zip(names, groups, strict=True)):
        y = row * 510
        draw.text(
            (24, y + 12),
            f"{name} — generator complexity score, not model-calibrated difficulty",
            fill="#172033",
            font=title_font,
        )
        if not group:
            continue
        indices = sorted({0, len(group) // 2, len(group) - 1})
        for column, index in enumerate(indices):
            request = group[index]
            record = owner_key["records"][request["request_id"]]
            image = Image.open(package / request["image"]).convert("RGB")
            image.thumbnail((560, 400))
            x = 20 + column * 590
            canvas.paste(image, (x + (560 - image.width) // 2, y + 48))
            detail = (
                f"{record['capability']} | score {record['complexity'].get('score')} | "
                f"{record['complexity'].get('component_count')} components | {record['split']}"
            )
            draw.text((x + 8, y + 465), detail[:90], fill="#27364c", font=detail_font)
            representatives.append(
                {
                    "request_id": request["request_id"],
                    "band": name,
                    "capability": record["capability"],
                    "complexity_score": record["complexity"].get("score"),
                    "component_count": record["complexity"].get("component_count"),
                    "split": record["split"],
                    "image": request["image"],
                }
            )
    path = package / "complexity_gallery.png"
    canvas.save(path)
    (package / "complexity_gallery.json").write_text(
        json.dumps(
            {
                "dataset_version": manifest["dataset_version"],
                "bands": names,
                "selection": "tertiles of the saved generator complexity score across the primary 64",
                "model_difficulty_calibrated": False,
                "representatives": representatives,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", type=Path, default=DEFAULT_PACKAGE)
    args = parser.parse_args()
    print(build(args.package))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
