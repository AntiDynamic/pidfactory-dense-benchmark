"""Twelve genuine mutations of real rendered artifacts and saved graph metadata.

Each case starts from a clean, rewritten graph that has at least one declared
non-junction crossing, applies one targeted mutation, and asserts that the
saved-byte visual classifier emits the exact typed fatal code. No mocks are
used and no test merely checks that a validator was called.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import pytest

from pidfactory.config import GeneratorConfig
from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.schema import DiagramGraph, PatternId
from pidfactory.layout.geometry import GeometryIR
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.layout.routing import build_geometry
from pidfactory.pipeline import (
    RenderArtifacts,
    prepare_graph_geometry,
    render_graph,
)

ET.register_namespace("", "http://www.w3.org/2000/svg")


@dataclass(frozen=True)
class QualityCase:
    """A clean rendered case with at least one declared crossing."""

    graph: DiagramGraph
    artifacts: RenderArtifacts
    config: GeneratorConfig


@pytest.fixture(scope="module")
def quality_case() -> QualityCase:
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    graph = compose_graph_detailed(
        PatternId.TRANSFER,
        seed=42,
        attempt_index=6,
        rewrite_steps=3,
    )
    graph = graph.graph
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
    report = audit_svg_geometry(
        artifacts.svg_text,
        graph,
        artifacts.geometry,
        diagram_id=graph.id,
        svg_ref="diagrams/case.svg",
        png_width=config.image_width,
        png_height=config.image_height,
        font_size=config.font_size,
        render_profile=config.image_profile,
    )
    assert report.ok, [violation.to_dict() for violation in report.violations]
    assert graph.junctions
    return QualityCase(graph=graph, artifacts=artifacts, config=config)


@pytest.fixture(scope="module")
def crossing_case() -> QualityCase:
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    graph_path = (
        Path(__file__).parents[2]
        / "docs/evidence/diagnostic_v3_2026-12-01/generated_examples/capability_showcase/graphs/crossing-2069.json"
    )
    graph = DiagramGraph.model_validate_json(graph_path.read_bytes())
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
    report = audit_svg_geometry(
        artifacts.svg_text,
        graph,
        artifacts.geometry,
        diagram_id=graph.id,
        svg_ref="diagrams/crossing-case.svg",
        png_width=config.image_width,
        png_height=config.image_height,
        font_size=config.font_size,
        render_profile=config.image_profile,
    )
    assert report.ok and report.declared_crossings >= 1
    return QualityCase(graph=graph, artifacts=artifacts, config=config)


def _root(svg_text: str) -> ET.Element:
    return ET.fromstring(svg_text)


def _serialize(root: ET.Element) -> str:
    return ET.tostring(root, encoding="unicode")


def _tagged(root: ET.Element, role: str, *, name: str | None = None) -> list[ET.Element]:
    return [
        element
        for element in root.iter()
        if element.get("data-role") == role and (name is None or element.tag.endswith(name))
    ]


def _remove(root: ET.Element, element: ET.Element) -> None:
    for parent in root.iter():
        for child in list(parent):
            if child is element:
                parent.remove(child)
                return
    raise AssertionError("element has no parent")


def _audit(
    case: QualityCase,
    svg_text: str,
    *,
    graph: DiagramGraph | None = None,
    geometry: GeometryIR | None = None,
) -> set[str]:
    selected_graph = graph or case.graph
    selected_geometry = geometry or case.artifacts.geometry
    report = audit_svg_geometry(
        svg_text,
        selected_graph,
        selected_geometry,
        diagram_id=selected_graph.id,
        svg_ref="diagrams/mutated.svg",
        png_width=case.config.image_width,
        png_height=case.config.image_height,
        font_size=case.config.font_size,
        render_profile=case.config.image_profile,
    )
    return {item.code for item in report.violations if item.severity.value == "fatal"}


def _assert_fatal(case: QualityCase, root: ET.Element, code: str) -> None:
    assert code in _audit(case, _serialize(root))


def test_deleted_saved_route_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    edges = _tagged(root, "edge", name="polyline")
    assert edges
    _remove(root, edges[0])
    _assert_fatal(quality_case, root, "svg_route_mismatch")


def test_shifted_saved_route_endpoint_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    edges = _tagged(root, "edge", name="polyline")
    assert edges
    points = edges[0].get("points", "").split()
    assert len(points) >= 2
    x_text, _, y_text = points[0].partition(",")
    points[0] = f"{float(x_text) + 20:g},{float(y_text) + 15:g}"
    edges[0].set("points", " ".join(points))
    _assert_fatal(quality_case, root, "wrong_attachment_or_port_side")


def test_deleted_component_glyph_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    glyphs = _tagged(root, "glyph", name="g")
    assert glyphs
    _remove(root, glyphs[0])
    _assert_fatal(quality_case, root, "component_glyph_missing")


def test_shifted_glyph_box_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    glyphs = _tagged(root, "glyph", name="g")
    assert glyphs
    values = [float(value) for value in glyphs[0].get("data-box", "").split(",")]
    assert len(values) == 4
    values[0] += 30
    glyphs[0].set("data-box", ",".join(f"{value:g}" for value in values))
    _assert_fatal(quality_case, root, "component_box_mismatch")


def test_deleted_port_anchor_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    ports = _tagged(root, "port", name="circle")
    assert ports
    _remove(root, ports[0])
    _assert_fatal(quality_case, root, "port_anchor_mismatch")


def test_deleted_junction_marker_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    junctions = _tagged(root, "junction", name="circle")
    assert junctions
    _remove(root, junctions[0])
    _assert_fatal(quality_case, root, "svg_marker_missing")


def test_shifted_junction_marker_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    junctions = _tagged(root, "junction", name="circle")
    assert junctions
    junctions[0].set("cx", f"{float(junctions[0].get('cx', '0')) + 20:g}")
    _assert_fatal(quality_case, root, "svg_marker_position_mismatch")


def test_forged_saved_label_text_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    labels = _tagged(root, "label", name="text")
    assert labels
    labels[0].text = "FORGED-TAG"
    _assert_fatal(quality_case, root, "svg_label_text_mismatch")


def test_label_moved_onto_unrelated_glyph_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    labels = _tagged(root, "label", name="text")
    glyphs = _tagged(root, "glyph", name="g")
    assert labels and glyphs
    label = labels[0]
    glyph = next(item for item in glyphs if item.get("data-id") != label.get("data-id"))
    values = [float(value) for value in glyph.get("data-box", "").split(",")]
    assert len(values) == 4
    label.set("x", f"{values[0] + values[2] / 2:g}")
    label.set("y", f"{values[1] + values[3] - 3:g}")
    assert "label_glyph_collision" in _audit(quality_case, _serialize(root))


def test_changed_saved_edge_style_is_fatal(quality_case: QualityCase) -> None:
    root = _root(quality_case.artifacts.svg_text)
    edges = _tagged(root, "edge", name="polyline")
    assert edges
    edges[0].set("stroke", "#ff0000")
    edges[0].set("stroke-dasharray", "1 1")
    _assert_fatal(quality_case, root, "signal_process_ambiguity")


def test_removed_crossing_declaration_is_fatal(crossing_case: QualityCase) -> None:
    graph = crossing_case.graph.model_copy(
        update={"metadata": {**crossing_case.graph.metadata, "crossing_ids": []}}
    )
    codes = _audit(crossing_case, crossing_case.artifacts.svg_text, graph=graph)
    assert "undeclared_crossing" in codes


def test_mismatched_saved_layout_key_is_fatal(quality_case: QualityCase) -> None:
    graph = quality_case.graph.model_copy(update={"layout_key": "mirror"})
    geometry = build_geometry(
        graph,
        svg_width=quality_case.config.svg_width,
        svg_height=quality_case.config.svg_height,
        font_size=quality_case.config.font_size,
        layout_key=graph.layout_key,
    )
    codes = _audit(
        quality_case,
        quality_case.artifacts.svg_text,
        graph=graph,
        geometry=geometry,
    )
    assert "component_box_mismatch" in codes
    assert "svg_route_mismatch" in codes
