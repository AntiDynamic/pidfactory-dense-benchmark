"""Content-aware framing must be measured, persisted and pair-stable."""

from __future__ import annotations

from collections.abc import Callable
from math import isclose

from tests.conftest import RenderedCase

from pidfactory.config import GeneratorConfig
from pidfactory.domain.schema import PatternId
from pidfactory.pipeline import render_graph
from pidfactory.render import parse_view_box
from pidfactory.task_schema import build_task


def test_content_frame_is_tighter_than_canvas_and_contains_all_geometry(
    make_rendered_case: Callable[..., RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.BYPASS, 42, 0)
    geometry = case.artifacts.geometry
    frame = case.artifacts.view_box
    assert frame is not None
    assert frame.width < geometry.canvas.width
    assert frame.height < geometry.canvas.height
    assert isclose(frame.width / frame.height, 1.6, rel_tol=1e-3)

    points = [point for route in geometry.routes.values() for point in route]
    points.extend(geometry.junction_points.values())
    points.extend(geometry.port_points.values())
    points.extend(crossing.point for crossing in geometry.crossings)
    for point in points:
        assert frame.x <= point.x <= frame.x + frame.width
        assert frame.y <= point.y <= frame.y + frame.height
    for label in geometry.labels:
        assert frame.x <= label.rect.x
        assert frame.y <= label.rect.y
        assert label.rect.x + label.rect.width <= frame.x + frame.width
        assert label.rect.y + label.rect.height <= frame.y + frame.height

    saved = parse_view_box(case.artifacts.svg_text)
    assert saved.as_tuple() == frame.as_tuple()


def test_task_frame_provenance_and_evidence_regions_use_saved_frame(
    make_rendered_case: Callable[..., RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    assert case.artifacts.view_box is not None
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    task = build_task(
        graph=case.graph,
        spec=case.spec,
        geometry=case.artifacts.geometry,
        image_ref=f"diagrams/{case.graph.id}.png",
        svg_hash=case.artifacts.svg_hash,
        png_hash=case.artifacts.png_hash,
        seed=config.seed,
        png_width=config.image_width,
        png_height=config.image_height,
        view_box=case.artifacts.view_box,
    )
    assert task.provenance["view_box"] == list(case.artifacts.view_box.as_tuple())
    for region in task.visual_evidence["image_regions"]:
        x, y, width, height = region["box"]
        assert 0 <= x <= config.image_width
        assert 0 <= y <= config.image_height
        assert 0 < width <= config.image_width
        assert 0 < height <= config.image_height


def test_explicit_frame_is_reused_for_a_layout_variant(
    make_rendered_case: Callable[..., RenderedCase],
) -> None:
    case = make_rendered_case(PatternId.TRANSFER, 42, 0)
    assert case.artifacts.view_box is not None
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    variant_graph = case.graph.model_copy(update={"layout_key": "mirror"})
    variant = render_graph(
        variant_graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        png_width=config.image_width,
        png_height=config.image_height,
        view_box=case.artifacts.view_box,
    )
    assert variant.view_box == case.artifacts.view_box
    assert parse_view_box(variant.svg_text).as_tuple() == case.artifacts.view_box.as_tuple()
