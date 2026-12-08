"""Render the project's industrial_cad symbols into a reviewable PNG sheet."""

from __future__ import annotations

from pathlib import Path

import cairosvg
import svgwrite

from pidfactory.domain.schema import ComponentType, EdgeKind
from pidfactory.layout.geometry import Rect
from pidfactory.render import _component_symbol, _stroke_for


def main() -> None:
    out = Path("docs/evidence/industrial_capability_v2_gallery/cad_style_comparison")
    out.mkdir(parents=True, exist_ok=True)
    width, height = 1800, 700
    drawing = svgwrite.Drawing(size=(width, height), viewBox=f"0 0 {width} {height}", debug=False)
    drawing.add(drawing.rect((0, 0), (width, height), fill="#ffffff"))
    types = tuple(ComponentType)
    cell_w, cell_h = 300, 190
    for index, component_type in enumerate(types):
        row, col = divmod(index, 6)
        x, y = 20 + col * cell_w, 24 + row * cell_h
        drawing.add(
            drawing.rect(
                (x, y), (cell_w - 14, cell_h - 12), fill="#fff", stroke="#d5dbe3", stroke_width=1
            )
        )
        sizes = {
            ComponentType.COLUMN: (64, 116),
            ComponentType.VESSEL: (150, 72),
            ComponentType.PUMP: (84, 62),
            ComponentType.VALVE: (84, 54),
            ComponentType.CONTROL_VALVE: (84, 54),
            ComponentType.EXCHANGER: (148, 86),
            ComponentType.INLET: (24, 50),
            ComponentType.OUTLET: (24, 50),
            ComponentType.PRESSURE_TRANSMITTER: (52, 42),
            ComponentType.CONTROLLER: (64, 42),
        }
        symbol_w, symbol_h = sizes[component_type]
        symbol_y = y + (22 if component_type is ComponentType.COLUMN else 42)
        box = Rect(
            x + (cell_w - symbol_w) / 2 - 7,
            symbol_y + (100 - symbol_h) / 2,
            symbol_w,
            symbol_h,
        )
        _component_symbol(
            drawing,
            component_type,
            box,
            f"SHEET-{component_type.value}",
            profile="industrial_cad",
        )
        drawing.add(
            drawing.text(
                component_type.value.replace("_", " ").title(),
                (x + (cell_w - 14) / 2, y + 154),
                text_anchor="middle",
                font_family="DejaVu Sans, Arial, sans-serif",
                font_size=16,
                font_weight="bold",
                fill="#172033",
            )
        )
    # Relationship samples demonstrate both restrained color and line pattern.
    for index, kind in enumerate(EdgeKind):
        color, line_width, dash = _stroke_for(kind, "industrial_cad")
        attrs = {"stroke": color, "stroke_width": line_width}
        if dash:
            attrs["stroke_dasharray"] = dash
        y = height - 105 + index * 21
        drawing.add(drawing.line((28, y), (198, y), **attrs))
        drawing.add(
            drawing.text(kind.value.replace("_", " "), (215, y + 5), font_size=13, fill="#172033")
        )
    svg = str(drawing.tostring())
    svg_path = out / "industrial_symbol_sheet.svg"
    png_path = out / "industrial_symbol_sheet.png"
    svg_path.write_text(svg)
    cairosvg.svg2png(
        bytestring=svg.encode(), write_to=str(png_path), output_width=width, output_height=height
    )
    print(f"Wrote {png_path}")


if __name__ == "__main__":
    main()
