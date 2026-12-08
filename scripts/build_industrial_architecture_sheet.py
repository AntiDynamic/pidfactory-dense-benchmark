"""Create a review sheet from two saved, validated generator architectures."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path("docs/evidence/industrial_capability_v2_gallery")
FONT = "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"
FONT_BOLD = "/usr/share/fonts/liberation/LiberationSans-Bold.ttf"


def fit(image: Image.Image, box: tuple[int, int]) -> Image.Image:
    image = image.convert("RGB")
    image.thumbnail(box)
    canvas = Image.new("RGB", box, "white")
    canvas.paste(image, ((box[0] - image.width) // 2, (box[1] - image.height) // 2))
    return canvas


def main() -> None:
    left_dir = ROOT / "industrial_cad_seed620"
    left_info = json.loads((left_dir / "question_with_reference_answer.json").read_text())
    right_rows = json.loads((ROOT / "cad_style_dense_sheet" / "style_comparison.json").read_text())
    right_info = right_rows[0]
    left_png = next((left_dir / "diagrams").glob("*.png"))
    right_png = Path(right_info["png"])
    width, panel_width = 3000, 1480
    image_height = 900
    out = Image.new("RGB", (width, 1460), "#f3f5f7")
    draw = ImageDraw.Draw(out)
    title = ImageFont.truetype(FONT_BOLD, 40)
    heading = ImageFont.truetype(FONT_BOLD, 25)
    body = ImageFont.truetype(FONT, 20)
    small = ImageFont.truetype(FONT, 16)
    draw.text((48, 30), "PIDFactory generated architectures", font=title, fill="#142033")
    draw.text(
        (50, 90),
        "Original synthetic diagrams • exact graph-derived answers shown for reference",
        font=body,
        fill="#46556b",
    )
    panels = [(30, left_info, left_png), (1500, right_info, right_png)]
    for x, info, path in panels:
        draw.rounded_rectangle(
            (x, 145, x + panel_width, 1415), radius=18, fill="white", outline="#ccd3dc", width=2
        )
        draw.text((x + 26, 166), info["diagram_id"], font=heading, fill="#142033")
        im = fit(Image.open(path), (panel_width - 48, image_height))
        out.paste(im, (x + 24, 210))
        q = str(info["question"])
        draw.multiline_text(
            (x + 28, 1132), textwrap.fill(q, width=100), font=body, fill="#263548", spacing=7
        )
        answer = str(info.get("reference_answer", info.get("reference_answer")))
        draw.text(
            (x + 28, 1315), f"Oracle reference answer: {answer}", font=heading, fill="#075985"
        )
        draw.text(
            (x + 28, 1365), "No model response was run for this image.", font=small, fill="#64748b"
        )
    target = ROOT / "architecture_gallery.png"
    out.save(target)
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
