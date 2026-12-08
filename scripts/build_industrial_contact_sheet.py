"""Build a contact sheet from saved industrial-profile artifacts.

Example:
    uv run python scripts/build_industrial_contact_sheet.py \
        docs/evidence/industrial_dense_v1_m1 \
        docs/evidence/industrial_capability_v2_gallery/structural_v2 \
        --out docs/evidence/industrial_capability_v2_gallery/contact_sheet.png
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _caption(graph_path: Path) -> str:
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    metadata = graph.get("metadata", {})
    components = graph.get("components", [])
    variation = metadata.get("topology_variation", "")
    return f"{graph.get('id', graph_path.stem)}  |  {len(components)} components  |  {variation}"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    )
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--columns", type=int, default=2)
    args = parser.parse_args()

    cards: list[tuple[Path, str]] = []
    for run in args.runs:
        for graph_path in sorted((run / "graphs").glob("*.json")):
            image_path = run / "diagrams" / f"{graph_path.stem}.png"
            if image_path.exists():
                cards.append((image_path, _caption(graph_path)))
    if not cards:
        raise SystemExit("No saved PNG/graph pairs found in the input runs")

    card_width = 1160
    image_height = 626
    caption_height = 64
    margin = 36
    rows = (len(cards) + args.columns - 1) // args.columns
    sheet = Image.new(
        "RGB",
        (
            margin + args.columns * (card_width + margin),
            margin + rows * (image_height + caption_height + margin),
        ),
        "#f4f2ed",
    )
    draw = ImageDraw.Draw(sheet)
    title_font = _font(23)
    caption_font = _font(17)
    for index, (image_path, caption) in enumerate(cards):
        x = margin + (index % args.columns) * (card_width + margin)
        y = margin + (index // args.columns) * (image_height + caption_height + margin)
        with Image.open(image_path) as source:
            preview = source.convert("RGB")
            preview.thumbnail((card_width, image_height), Image.Resampling.LANCZOS)
            sheet.paste(preview, (x, y))
        draw.text((x, y + image_height + 8), caption[:135], fill="#17202b", font=caption_font)
        draw.text((x, y + image_height + 32), str(image_path), fill="#59616a", font=title_font)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.out, optimize=True)
    print(f"saved {len(cards)} images to {args.out}")


if __name__ == "__main__":
    main()
