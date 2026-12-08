from __future__ import annotations

import random
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

pytest.importorskip("cv2")

from pidfactory.domain.patterns import build_multi_stage
from pidfactory.pipeline import render_graph
from pidfactory.raster_reconstruction import reconstruct_straight_serial_png


def _render_case():
    graph = build_multi_stage(880, random.Random(1))
    rendered = render_graph(
        graph,
        svg_width=1800,
        svg_height=1000,
        font_size=24,
        png_width=1600,
        png_height=1000,
    )
    return graph, rendered


def test_png_only_reconstruction_recovers_supported_serial_process_chain() -> None:
    graph, rendered = _render_case()
    candidate_tags = tuple(component.tag for component in graph.components)

    reconstruction = reconstruct_straight_serial_png(rendered.png_bytes, candidate_tags)

    tags_by_id = {component.id: component.tag for component in graph.components}
    ports = graph.port_map()
    expected = {
        (
            tags_by_id[ports[connection.source.id].component_id],
            tags_by_id[ports[connection.target.id].component_id],
        )
        for connection in graph.connections
        if connection.kind.value == "process_pipe"
    }
    actual = {(edge.source_tag, edge.target_tag) for edge in reconstruction.process_edges}
    assert reconstruction.complete, reconstruction.issues
    assert actual == expected


def test_png_only_reconstruction_rejects_an_erased_arrow() -> None:
    graph, rendered = _render_case()
    image = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    draw = ImageDraw.Draw(image)
    draw.rectangle((140, 475, 215, 507), fill="white")
    draw.line((165, 491, 277, 491), fill="#111827", width=5)
    mutated = BytesIO()
    image.save(mutated, format="PNG")

    reconstruction = reconstruct_straight_serial_png(
        mutated.getvalue(), tuple(component.tag for component in graph.components)
    )

    assert not reconstruction.complete
    assert any(
        "arrow direction is not independently visible" in issue for issue in reconstruction.issues
    )
