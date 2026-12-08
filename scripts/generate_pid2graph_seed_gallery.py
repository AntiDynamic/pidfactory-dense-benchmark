#!/usr/bin/env python3
"""Create a small PID2Graph-seeded redraw gallery from local GraphML files."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from pidfactory.domain.pid2graph_seed import write_seed_redraw


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _contact_sheet(images: list[tuple[str, Path]], path: Path) -> None:
    thumb_w, thumb_h = 900, 650
    margin, header = 28, 56
    rows = (len(images) + 1) // 2
    canvas = Image.new(
        "RGB",
        (2 * thumb_w + 3 * margin, rows * (thumb_h + header) + (rows + 1) * margin),
        "#e9edf0",
    )
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=22)
    for index, (label, image_path) in enumerate(images):
        column, row = index % 2, index // 2
        x, y = margin + column * (thumb_w + margin), margin + row * (thumb_h + header + margin)
        draw.text((x, y), label, fill="#15212b", font=font)
        image = Image.open(image_path).convert("RGB")
        image.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (thumb_w, thumb_h), "white")
        tile.paste(image, ((thumb_w - image.width) // 2, (thumb_h - image.height) // 2))
        tile = ImageOps.expand(tile, border=1, fill="#9aa5ad")
        canvas.paste(tile, (x, y + header))
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-graphml", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=7301)
    parser.add_argument("--question-class", default=None)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    images: list[tuple[str, Path]] = []
    start = time.perf_counter()
    for index, graphml in enumerate(args.seed_graphml):
        local_seed = args.seed + index * 1009
        name = graphml.stem
        output = args.out / name
        metadata = write_seed_redraw(
            graphml,
            output,
            seed_value=local_seed,
            question_class=args.question_class,
        )
        metadata.update(
            {
                "source_filename": graphml.name,
                "source_file_sha256": _sha256(graphml),
                "output_directory": name,
                "elapsed_seconds": round(time.perf_counter() - start, 3),
            }
        )
        public_metadata = {key: value for key, value in metadata.items() if key != "answer"}
        (output / "provenance.json").write_text(
            json.dumps(public_metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        rows.append(public_metadata)
        images.append(
            (
                f"{name}: {metadata['component_count']} objects, "
                f"{metadata['physical_edge_count']} links",
                output / "diagram.png",
            )
        )

    _contact_sheet(images, args.out / "contact_sheet.png")
    manifest = {
        "schema_version": "pidfactory-seeded-redraw-gallery-1",
        "method": "topology-and-coordinate-seeded vector redraw",
        "model_evaluation": "not run",
        "count": len(rows),
        "elapsed_seconds": round(time.perf_counter() - start, 3),
        "items": rows,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
