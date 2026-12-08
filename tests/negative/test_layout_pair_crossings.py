"""A mirror that changes the drawn crossings is not a valid layout pair."""

from __future__ import annotations

from pidfactory.config import GeneratorConfig
from pidfactory.domain.grammar import choose_rewrite_steps, compose_graph_detailed
from pidfactory.domain.schema import PatternId, QuestionFamily
from pidfactory.oracle import generate_question
from pidfactory.pairs import make_layout_variant
from pidfactory.pipeline import prepare_graph_geometry, render_graph


def test_mirror_with_different_crossings_is_skipped() -> None:
    config = GeneratorConfig(seed=40, count=1, output_dir="")
    graph = compose_graph_detailed(
        PatternId.TRANSFER,
        seed=40,
        attempt_index=1,
        rewrite_steps=choose_rewrite_steps(40, 1, 1, 3),
    ).graph
    graph, status = prepare_graph_geometry(
        graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
    )
    assert status == "crossings_added"
    assert graph.metadata["crossing_ids"]
    base = render_graph(
        graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        png_width=config.image_width,
        png_height=config.image_height,
        profile=config.image_profile,
    )
    _mirrored, mirror_status = prepare_graph_geometry(
        graph.model_copy(update={"layout_key": "mirror"}),
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        layout_key="mirror",
    )
    assert mirror_status != "unchanged"
    spec = generate_question(graph, (QuestionFamily.DIRECT,), seed=40, sample_index=0)
    assert spec is not None
    assert make_layout_variant(base, spec, config, "pair-layout-test") is None
