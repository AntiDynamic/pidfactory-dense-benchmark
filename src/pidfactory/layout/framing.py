"""Deterministic content-aware framing for model-facing diagrams.

The layout engine works in a stable drawing coordinate system. Framing is a
separate, purely visual transform: the SVG ``viewBox`` is tightened around all
measured visual bounds while reserving a top header strip and a bottom legend
strip. Element coordinates and semantic ``data-*`` anchors are not rewritten, so
saved-byte verification still compares routes against the saved geometry IR.

The same frame can be reused for a counterfactual pair, which keeps the page
scale and origin fixed while the intended graph relation changes.
"""

from __future__ import annotations

from dataclasses import dataclass

from pidfactory.layout.geometry import GeometryIR, Point, Rect

_SIDE_PADDING = 34.0
_TOP_PADDING = 38.0
_BOTTOM_PADDING = 92.0
_MARKER_PADDING = 10.0
_MIN_FRAME_WIDTH = 320.0
_MIN_FRAME_HEIGHT = 200.0


@dataclass(frozen=True)
class ViewBox:
    """SVG view rectangle in the original drawing coordinate system."""

    x: float
    y: float
    width: float
    height: float

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.width, self.height)

    def as_svg(self) -> str:
        return f"{self.x:g} {self.y:g} {self.width:g} {self.height:g}"


def _content_rect(geometry: GeometryIR) -> Rect:
    points: list[Point] = []
    for route in geometry.routes.values():
        points.extend(route)
    points.extend(geometry.junction_points.values())
    points.extend(geometry.port_points.values())
    points.extend(crossing.point for crossing in geometry.crossings)
    boxes = list(geometry.component_boxes.values())
    boxes.extend(label.rect for label in geometry.labels)
    if not points and not boxes:
        return geometry.canvas
    xs = (
        [point.x for point in points]
        + [box.x for box in boxes]
        + [box.x + box.width for box in boxes]
    )
    ys = (
        [point.y for point in points]
        + [box.y for box in boxes]
        + [box.y + box.height for box in boxes]
    )
    return Rect(
        min(xs) - _MARKER_PADDING,
        min(ys) - _MARKER_PADDING,
        max(xs) - min(xs) + 2 * _MARKER_PADDING,
        max(ys) - min(ys) + 2 * _MARKER_PADDING,
    )


def compute_content_view_box(
    geometry: GeometryIR,
    *,
    png_width: int,
    png_height: int,
) -> ViewBox:
    """Return a stable viewBox that contains all content plus header/legend space."""
    content = _content_rect(geometry)
    aspect = png_width / png_height
    width = max(_MIN_FRAME_WIDTH, content.width + 2 * _SIDE_PADDING)
    height = max(_MIN_FRAME_HEIGHT, content.height + _TOP_PADDING + _BOTTOM_PADDING)
    if width / height < aspect:
        width = height * aspect
    else:
        height = width / aspect

    canvas = geometry.canvas
    max_width = min(canvas.width, canvas.height * aspect)
    max_height = min(canvas.height, canvas.width / aspect)
    width = min(width, max_width)
    height = min(height, max_height)
    if width / height < aspect:
        width = min(height * aspect, max_width)
    else:
        height = min(width / aspect, max_height)

    center_x = content.x + content.width / 2
    center_y = content.y + content.height / 2 + (_BOTTOM_PADDING - _TOP_PADDING) / 2
    x = center_x - width / 2
    y = center_y - height / 2
    x = min(max(x, 0.0), max(0.0, canvas.width - width))
    y = min(max(y, 0.0), max(0.0, canvas.height - height))
    return ViewBox(
        round(x, 3),
        round(y, 3),
        round(width, 3),
        round(height, 3),
    )
