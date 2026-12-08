"""Build a contact sheet of saved model-facing PNGs for human visual review.

Offline only. This is an inspection aid, not a certificate of rendering
correctness: automated validators still check geometry and raster integrity,
and a human must sign off on legibility.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def build(run: Path, out: Path, *, columns: int = 3, cell: tuple[int, int] = (520, 340)) -> None:
    images = sorted((run / "diagrams").glob("*.png"))
    if not images:
        raise SystemExit(f"no saved PNGs under {run / 'diagrams'}")
    rows = (len(images) + columns - 1) // columns
    label_height = 26
    sheet = Image.new(
        "RGB",
        (columns * cell[0], rows * (cell[1] + label_height)),
        "#e2e8f0",
    )
    draw = ImageDraw.Draw(sheet)
    for index, path in enumerate(images):
        column, row = index % columns, index // columns
        left, top = column * cell[0], row * (cell[1] + label_height)
        with Image.open(path) as image:
            thumb = image.convert("RGB")
            thumb.thumbnail((cell[0] - 8, cell[1] - 8))
            sheet.paste(thumb, (left + 4, top + 4))
        draw.text((left + 6, top + cell[1] + 5), path.stem, fill="#0f172a")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("docs/evidence/contact_sheet.png"))
    parser.add_argument("--columns", type=int, default=3)
    args = parser.parse_args()
    build(args.run, args.out, columns=args.columns)


if __name__ == "__main__":
    main()
