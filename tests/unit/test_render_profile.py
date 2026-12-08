"""Model-facing render output must not expose generator pattern metadata."""

from __future__ import annotations

from xml.etree import ElementTree

from tests.conftest import RenderedCase

from pidfactory.config import GeneratorConfig
from pidfactory.domain.schema import PatternId
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.pipeline import render_graph
from pidfactory.runverifier import validate_saved_svg


def _visible_svg_text(svg: str) -> str:
    root = ElementTree.fromstring(svg)
    return " ".join(
        "".join(element.itertext()).strip()
        for element in root.iter()
        if element.tag.endswith("text")
    )


def test_benchmark_clean_hides_pattern_metadata(
    make_rendered_case,
) -> None:
    case: RenderedCase = make_rendered_case(PatternId.TRANSFER, 42, 0)
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    clean_text = _visible_svg_text(case.artifacts.svg_text).lower()
    assert "transfer" not in clean_text
    assert "pattern=" not in clean_text
    assert "profile=" not in clean_text

    audit = render_graph(
        case.graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        png_width=config.image_width,
        png_height=config.image_height,
        profile="audit_preview",
    )
    assert "pattern=transfer" in _visible_svg_text(audit.svg_text).lower()


def test_industrial_cad_is_a_valid_refined_style_without_metadata_leakage(
    make_rendered_case,
) -> None:
    case: RenderedCase = make_rendered_case(PatternId.TRANSFER, 42, 0)
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    cad = render_graph(
        case.graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        png_width=config.image_width,
        png_height=config.image_height,
        profile="industrial_cad",
    )
    assert "pattern=" not in _visible_svg_text(cad.svg_text)
    assert 'data-role="glyph"' in cad.svg_text
    assert 'stroke-dasharray="8 5"' in cad.svg_text
    assert (
        validate_saved_svg(cad.svg_text, cad.graph, cad.geometry, expected_view_box=cad.view_box)
        == []
    )
    quality = audit_svg_geometry(
        cad.svg_text,
        cad.graph,
        cad.geometry,
        diagram_id=cad.graph.id,
        svg_ref="cad.svg",
        png_width=config.image_width,
        png_height=config.image_height,
        font_size=config.font_size,
        render_profile="industrial_cad",
    )
    assert quality.ok


def test_model_facing_crossings_have_no_coordinate_text_labels(make_rendered_case) -> None:
    case: RenderedCase = make_rendered_case(PatternId.CROSSING, 42, 0)
    assert case.artifacts.geometry.crossings
    clean = render_graph(
        case.graph,
        svg_width=1600,
        svg_height=1000,
        font_size=16,
        png_width=1600,
        png_height=1000,
        profile="industrial_cad",
    )
    visible = _visible_svg_text(clean.svg_text)
    assert "X@" not in visible
    assert not any(label.text.startswith("X@") for label in clean.geometry.labels)
    assert (
        validate_saved_svg(
            clean.svg_text, clean.graph, clean.geometry, expected_view_box=clean.view_box
        )
        == []
    )
