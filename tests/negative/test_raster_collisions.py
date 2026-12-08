"""Raster-size and saved-byte detection of label-onto-pipe mutations."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

import pytest

from pidfactory.config import GeneratorConfig
from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.schema import DiagramGraph, EdgeKind, PatternId
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.pipeline import RenderArtifacts, prepare_graph_geometry, render_graph
from pidfactory.raster_audit import RasterAuditReport, audit_raster_text_routes

ET.register_namespace("", "http://www.w3.org/2000/svg")


@dataclass(frozen=True)
class RenderedCase:
    config: GeneratorConfig
    graph: DiagramGraph
    artifacts: RenderArtifacts


@pytest.fixture(scope="module")
def rendered_case() -> RenderedCase:
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    graph = compose_graph_detailed(
        PatternId.MEASUREMENT_CONTROL, seed=42, attempt_index=0, rewrite_steps=1
    ).graph
    graph, _ = prepare_graph_geometry(
        graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
    )
    artifacts = render_graph(
        graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
        png_width=config.image_width,
        png_height=config.image_height,
    )
    return RenderedCase(config=config, graph=graph, artifacts=artifacts)


def _raster_report(case: RenderedCase, svg_text: str) -> RasterAuditReport:
    return audit_raster_text_routes(
        svg_text,
        case.graph,
        case.artifacts.geometry,
        diagram_id=case.graph.id,
        png_width=case.config.image_width,
        png_height=case.config.image_height,
        font_size=case.config.font_size,
    )


def test_clean_artifact_has_no_raster_text_route_collisions(rendered_case: RenderedCase) -> None:
    report = _raster_report(rendered_case, rendered_case.artifacts.svg_text)
    assert report.ok
    assert report.overlap_pixels == 0
    assert report.route_pixels > 0 and report.label_pixels > 0


def test_label_moved_onto_unrelated_process_route_is_detected(
    rendered_case: RenderedCase,
) -> None:
    root = ET.fromstring(rendered_case.artifacts.svg_text)
    labels = [item for item in root.iter() if item.get("data-role") == "label"]
    edges = [item for item in root.iter() if item.get("data-role") == "edge"]
    assert labels and edges
    edge = next(
        item
        for item in edges
        if rendered_case.graph.connection_map()[item.get("data-id", "")].kind
        is EdgeKind.PROCESS_PIPE
    )
    points = [
        tuple(float(value) for value in pair.split(",")) for pair in edge.get("points", "").split()
    ]
    assert len(points) >= 2
    x0, y0 = points[0]
    x1, y1 = points[1]
    if abs(x1 - x0) < 40:
        assert len(points) >= 3
        x0, y0 = points[1]
        x1, y1 = points[2]
    label = labels[-1]
    label.set("x", f"{(x0 + x1) / 2:g}")
    label.set("y", f"{(y0 + y1) / 2 + 3:g}")
    mutated = ET.tostring(root, encoding="unicode")
    raster = _raster_report(rendered_case, mutated)
    assert not raster.ok
    assert raster.overlap_pixels > 0

    quality = audit_svg_geometry(
        mutated,
        rendered_case.graph,
        rendered_case.artifacts.geometry,
        diagram_id=rendered_case.graph.id,
        svg_ref="diagrams/mutated.svg",
        png_width=rendered_case.config.image_width,
        png_height=rendered_case.config.image_height,
        font_size=rendered_case.config.font_size,
        render_profile=rendered_case.config.image_profile,
    )
    assert "label_pipe_occlusion" in {
        item.code for item in quality.violations if item.severity.value == "fatal"
    }


def test_label_moved_onto_direction_arrow_is_detected(rendered_case: RenderedCase) -> None:
    root = ET.fromstring(rendered_case.artifacts.svg_text)
    labels = [item for item in root.iter() if item.get("data-role") == "label"]
    arrows = [item for item in root.iter() if item.get("data-role") == "arrow"]
    assert labels and arrows
    arrow_points = [
        [
            tuple(float(value) for value in pair.split(","))
            for pair in arrow.get("points", "").split()
        ]
        for arrow in arrows
    ]
    horizontal = next(
        points
        for points in arrow_points
        if len(points) == 3
        and abs((points[1][0] + points[2][0]) / 2 - points[0][0])
        > abs((points[1][1] + points[2][1]) / 2 - points[0][1])
    )
    tip = horizontal[0]
    base_x = (horizontal[1][0] + horizontal[2][0]) / 2
    base_y = (horizontal[1][1] + horizontal[2][1]) / 2
    center_x = (tip[0] + base_x) / 2
    center_y = (tip[1] + base_y) / 2
    lateral_y = 1 if horizontal[1][1] >= horizontal[2][1] else -1
    unrelated_label = labels[-1]
    unrelated_label.set("x", f"{center_x:g}")
    unrelated_label.set("y", f"{center_y + lateral_y * 13:g}")
    mutated = ET.tostring(root, encoding="unicode")
    report = _raster_report(rendered_case, mutated)
    assert not report.ok
    assert report.overlap_pixels > 0
