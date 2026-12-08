"""Pure geometry primitives and independent intersection checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isclose, sqrt
from typing import Literal

from pidfactory.domain.schema import EdgeKind


@dataclass(frozen=True)
class Point:
    x: float
    y: float

    def distance_to(self, other: Point) -> float:
        return sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2)

    def as_list(self) -> list[float]:
        return [self.x, self.y]


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def center(self) -> Point:
        return Point(self.x + self.width / 2, self.y + self.height / 2)

    def port_point(self, side: str, *, offset: float = 0.0, orientation: int = 0) -> Point:
        """Return an equipment port anchor including its side offset and rotation.

        ``offset`` is normalized to the local side length. The rectangle stores
        the final axis-aligned bounds; for quarter-turn orientations its logical
        width and height are therefore swapped before the point is rotated.
        """
        logical_width, logical_height = self.width, self.height
        if orientation in {90, 270}:
            logical_width, logical_height = self.height, self.width
        if side == "left":
            x, y = -logical_width / 2, offset * logical_height
        elif side == "right":
            x, y = logical_width / 2, offset * logical_height
        elif side == "top":
            x, y = offset * logical_width, -logical_height / 2
        elif side == "bottom":
            x, y = offset * logical_width, logical_height / 2
        else:
            raise ValueError(f"unknown port side: {side}")
        if orientation == 90:
            x, y = -y, x
        elif orientation == 180:
            x, y = -x, -y
        elif orientation == 270:
            x, y = y, -x
        return Point(self.center.x + x, self.center.y + y)

    def as_list(self) -> list[float]:
        return [self.x, self.y, self.width, self.height]

    def overlaps(self, other: Rect, *, padding: float = 0.0) -> bool:
        return (
            self.x - padding < other.x + other.width
            and self.x + self.width + padding > other.x
            and self.y - padding < other.y + other.height
            and self.y + self.height + padding > other.y
        )


@dataclass(frozen=True)
class Segment:
    edge_id: str
    kind: EdgeKind
    start: Point
    end: Point

    @property
    def is_axis_aligned(self) -> bool:
        return isclose(self.start.x, self.end.x) or isclose(self.start.y, self.end.y)


@dataclass(frozen=True)
class SegmentContact:
    """Geometric contact between two rendered axis-aligned line segments."""

    kind: Literal[
        "proper_intersection",
        "endpoint_touch",
        "endpoint_to_interior_touch",
        "collinear_overlap",
        "near_contact",
    ]
    point: Point
    distance: float = 0.0


@dataclass(frozen=True)
class LabelBox:
    text: str
    rect: Rect
    owner_id: str


@dataclass(frozen=True)
class CrossingPoint:
    id: str
    point: Point
    edge_ids: tuple[str, ...]


@dataclass(frozen=True)
class GeometryIR:
    canvas: Rect
    component_boxes: dict[str, Rect]
    junction_points: dict[str, Point]
    port_points: dict[str, Point]
    routes: dict[str, tuple[Point, ...]]
    segments: tuple[Segment, ...]
    labels: tuple[LabelBox, ...]
    crossings: tuple[CrossingPoint, ...]
    diagnostics: dict[str, object] = field(default_factory=dict)

    def segments_of(self, edge_id: str) -> tuple[Segment, ...]:
        return tuple(segment for segment in self.segments if segment.edge_id == edge_id)

    def to_dict(self) -> dict[str, object]:
        return {
            "canvas": self.canvas.as_list(),
            "component_boxes": {
                key: value.as_list() for key, value in self.component_boxes.items()
            },
            "junction_points": {
                key: value.as_list() for key, value in self.junction_points.items()
            },
            "port_points": {key: value.as_list() for key, value in self.port_points.items()},
            "routes": {
                key: [point.as_list() for point in points] for key, points in self.routes.items()
            },
            "labels": [
                {"text": label.text, "rect": label.rect.as_list(), "owner_id": label.owner_id}
                for label in self.labels
            ],
            "crossings": [
                {
                    "id": crossing.id,
                    "point": crossing.point.as_list(),
                    "edge_ids": crossing.edge_ids,
                }
                for crossing in self.crossings
            ],
            "diagnostics": dict(self.diagnostics),
        }


def segment_intersection(first: Segment, second: Segment) -> Point | None:
    """Return the single crossing point of two non-collinear axis-aligned segments."""
    if not (first.is_axis_aligned and second.is_axis_aligned):
        return None
    a, b = first.start, first.end
    c, d = second.start, second.end
    if isclose(a.x, b.x) and isclose(c.y, d.y):
        point = Point(a.x, c.y)
    elif isclose(a.y, b.y) and isclose(c.x, d.x):
        point = Point(c.x, a.y)
    else:
        return None

    def between(value: float, low: float, high: float) -> bool:
        return min(low, high) - 1e-6 <= value <= max(low, high) + 1e-6

    if not (between(point.x, a.x, b.x) and between(point.y, a.y, b.y)):
        return None
    if not (between(point.x, c.x, d.x) and between(point.y, c.y, d.y)):
        return None
    return point


def collinear_overlap(first: Segment, second: Segment) -> bool:
    """Return whether two collinear segments overlap along a nonzero length."""
    a, b = first.start, first.end
    c, d = second.start, second.end
    if isclose(a.x, b.x) and isclose(c.x, d.x) and isclose(a.x, c.x):
        return min(max(a.y, b.y), max(c.y, d.y)) - max(min(a.y, b.y), min(c.y, d.y)) > 1e-6
    if isclose(a.y, b.y) and isclose(c.y, d.y) and isclose(a.y, c.y):
        return min(max(a.x, b.x), max(c.x, d.x)) - max(min(a.x, b.x), min(c.x, d.x)) > 1e-6
    return False


def classify_segment_contact(
    first: Segment, second: Segment, *, tolerance: float = 1e-6
) -> SegmentContact | None:
    """Classify exact or near contacts between two orthogonal segments.

    ``tolerance`` is a centerline distance in drawing units. Callers should set
    it from rendered stroke widths plus numeric serialization tolerance.
    Endpoint status is determined independently for each segment, so vertex to
    vertex and endpoint to interior contacts are not lost.
    """
    if not first.is_axis_aligned or not second.is_axis_aligned:
        return None
    if tolerance < 0:
        raise ValueError("contact tolerance must be non-negative")

    def bounds(segment: Segment) -> tuple[float, float, float, float]:
        return (
            min(segment.start.x, segment.end.x),
            min(segment.start.y, segment.end.y),
            max(segment.start.x, segment.end.x),
            max(segment.start.y, segment.end.y),
        )

    def endpoint(point: Point, segment: Segment) -> bool:
        return min(point.distance_to(segment.start), point.distance_to(segment.end)) <= tolerance

    ax0, ay0, ax1, ay1 = bounds(first)
    bx0, by0, bx1, by1 = bounds(second)
    first_horizontal = abs(ay1 - ay0) <= 1e-9
    second_horizontal = abs(by1 - by0) <= 1e-9

    if first_horizontal and second_horizontal:
        line_gap = abs(ay0 - by0)
        overlap_start = max(ax0, bx0)
        overlap_end = min(ax1, bx1)
        interval_gap = max(0.0, overlap_start - overlap_end)
        distance = (line_gap * line_gap + interval_gap * interval_gap) ** 0.5
        if distance > tolerance:
            return None
        point = Point((overlap_start + overlap_end) / 2, (ay0 + by0) / 2)
        if line_gap <= 1e-9 and overlap_end - overlap_start > 1e-6:
            return SegmentContact("collinear_overlap", point)
        if line_gap <= 1e-9 and abs(overlap_end - overlap_start) <= 1e-6:
            return SegmentContact("endpoint_touch", point)
        return SegmentContact("near_contact", point, distance)

    if not first_horizontal and not second_horizontal:
        line_gap = abs(ax0 - bx0)
        overlap_start = max(ay0, by0)
        overlap_end = min(ay1, by1)
        interval_gap = max(0.0, overlap_start - overlap_end)
        distance = (line_gap * line_gap + interval_gap * interval_gap) ** 0.5
        if distance > tolerance:
            return None
        point = Point((ax0 + bx0) / 2, (overlap_start + overlap_end) / 2)
        if line_gap <= 1e-9 and overlap_end - overlap_start > 1e-6:
            return SegmentContact("collinear_overlap", point)
        if line_gap <= 1e-9 and abs(overlap_end - overlap_start) <= 1e-6:
            return SegmentContact("endpoint_touch", point)
        return SegmentContact("near_contact", point, distance)

    horizontal, vertical = (first, second) if first_horizontal else (second, first)
    hx0, hy0, hx1, _ = bounds(horizontal)
    vx0, vy0, _, vy1 = bounds(vertical)
    x, y = vx0, hy0
    closest_x = min(max(x, hx0), hx1)
    closest_y = min(max(y, vy0), vy1)
    dx, dy = x - closest_x, y - closest_y
    distance = (dx * dx + dy * dy) ** 0.5
    if distance > tolerance:
        return None
    if distance > 1e-9:
        return SegmentContact(
            "near_contact", Point((x + closest_x) / 2, (y + closest_y) / 2), distance
        )

    point = Point(x, y)
    first_endpoint = endpoint(point, first)
    second_endpoint = endpoint(point, second)
    if first_endpoint and second_endpoint:
        kind: Literal[
            "proper_intersection",
            "endpoint_touch",
            "endpoint_to_interior_touch",
            "collinear_overlap",
            "near_contact",
        ] = "endpoint_touch"
    elif first_endpoint or second_endpoint:
        kind = "endpoint_to_interior_touch"
    else:
        kind = "proper_intersection"
    return SegmentContact(kind, point)


def compute_crossings(
    segments: tuple[Segment, ...],
    junction_points: dict[str, Point],
) -> tuple[CrossingPoint, ...]:
    """Find unambiguous non-junction intersections of process segments."""
    junctions = list(junction_points.values())
    process = [segment for segment in segments if segment.kind is EdgeKind.PROCESS_PIPE]
    found: dict[tuple[float, float], CrossingPoint] = {}
    for index, first in enumerate(process):
        for second in process[index + 1 :]:
            if first.edge_id == second.edge_id:
                continue
            if collinear_overlap(first, second):
                continue
            point = segment_intersection(first, second)
            if point is None:
                continue
            if any(point.distance_to(junction) < 1e-6 for junction in junctions):
                continue
            touches_first = any(
                point.distance_to(endpoint) < 1e-6 for endpoint in (first.start, first.end)
            )
            touches_second = any(
                point.distance_to(endpoint) < 1e-6 for endpoint in (second.start, second.end)
            )
            if touches_first and touches_second:
                continue
            key = (round(point.x, 6), round(point.y, 6))
            found.setdefault(
                key,
                CrossingPoint(
                    id=f"X@{key[0]:g},{key[1]:g}",
                    point=point,
                    edge_ids=tuple(sorted({first.edge_id, second.edge_id})),
                ),
            )
    return tuple(found[key] for key in sorted(found))


# Normalized DejaVu Sans Bold advances for ASCII 32..126, measured once from the
# bundled renderer font at size 1000 and embedded so layout and validation use
# identical deterministic metrics on every host. Values are advances, not ink
# bounding boxes; the extra padding keeps labels clear of anti-aliased strokes.
_DEJAVU_BOLD_ADVANCES: tuple[float, ...] = (
    0.3481,
    0.4561,
    0.521,
    0.8379,
    0.6958,
    1.002,
    0.8721,
    0.3062,
    0.457,
    0.457,
    0.523,
    0.8379,
    0.3799,
    0.415,
    0.3799,
    0.3652,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.6958,
    0.3999,
    0.3999,
    0.8379,
    0.8379,
    0.8379,
    0.5801,
    1.0,
    0.7739,
    0.7622,
    0.7339,
    0.8301,
    0.6831,
    0.6831,
    0.8208,
    0.8369,
    0.3721,
    0.3721,
    0.7749,
    0.6372,
    0.9951,
    0.8369,
    0.8501,
    0.7329,
    0.8501,
    0.77,
    0.7202,
    0.6821,
    0.812,
    0.7739,
    1.103,
    0.771,
    0.7241,
    0.7251,
    0.457,
    0.3652,
    0.457,
    0.8379,
    0.5,
    0.5,
    0.6748,
    0.7158,
    0.5928,
    0.7158,
    0.6782,
    0.4351,
    0.7158,
    0.7119,
    0.3428,
    0.3428,
    0.665,
    0.3428,
    1.042,
    0.7119,
    0.687,
    0.7158,
    0.7158,
    0.4932,
    0.5952,
    0.478,
    0.7119,
    0.6519,
    0.9238,
    0.645,
    0.6519,
    0.582,
    0.7119,
    0.3652,
    0.7119,
    0.8379,
)


def segment_rect_overlap_midpoint(rect: Rect, segment: Segment) -> Point | None:
    """Midpoint of the part of an axis-aligned segment inside ``rect``."""
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    if abs(y0 - y1) < 1e-6:
        low, high = max(x0, rect.x), min(x1, rect.x + rect.width)
        if high <= low or not rect.y <= y0 <= rect.y + rect.height:
            return None
        return Point((low + high) / 2, y0)
    if abs(x0 - x1) < 1e-6:
        low, high = max(y0, rect.y), min(y1, rect.y + rect.height)
        if high <= low or not rect.x <= x0 <= rect.x + rect.width:
            return None
        return Point(x0, (low + high) / 2)
    return None


def distance_point_to_segment(point: Point, segment: Segment) -> float:
    """Euclidean distance from a point to an axis-aligned segment."""
    x0, x1 = sorted((segment.start.x, segment.end.x))
    y0, y1 = sorted((segment.start.y, segment.end.y))
    nearest_x = min(max(point.x, x0), x1)
    nearest_y = min(max(point.y, y0), y1)
    return point.distance_to(Point(nearest_x, nearest_y))


def estimate_text_width(text: str, font_size: int) -> float:
    """Conservative label width for CairoSVG's rendered DejaVu bold glyphs.

    The font advances are nominal metrics; raster inspection found that they
    under-covered some bold uppercase tag combinations at the PNG scale. The
    20% safety margin is applied consistently to placement and validation.
    """
    advance = sum(
        _DEJAVU_BOLD_ADVANCES[ord(char) - 32] if 32 <= ord(char) <= 126 else 0.85 for char in text
    )
    return advance * font_size * 1.2 + 8.0
