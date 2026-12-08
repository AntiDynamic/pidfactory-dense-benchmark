"""Persisted-SVG tests for visible process-boundary attachment.

The invisible port anchor and data-box are deliberately left untouched in every
mutation: only the visible double-bar strokes or their declared anchor move.
These are the defects the earlier saved-byte gate could not see.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

import pytest

from pidfactory.config import GeneratorConfig
from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.schema import ComponentType, DiagramGraph, PatternId
from pidfactory.layout.quality import audit_svg_geometry
from pidfactory.pipeline import prepare_graph_geometry, render_graph

ET.register_namespace("", "http://www.w3.org/2000/svg")


@dataclass(frozen=True)
class TerminalCase:
    graph: DiagramGraph
    svg_text: str
    config: GeneratorConfig


@pytest.fixture(scope="module")
def terminal_case() -> TerminalCase:
    config = GeneratorConfig(seed=42, count=1, output_dir="")
    graph = compose_graph_detailed(
        PatternId.BYPASS, seed=42, attempt_index=0, rewrite_steps=1
    ).graph
    graph, _ = prepare_graph_geometry(
        graph,
        svg_width=config.svg_width,
        svg_height=config.svg_height,
        font_size=config.font_size,
    )
    terminals = [
        component for component in graph.components if component.type is ComponentType.INLET
    ]
    assert terminals, "fixture must contain an inlet terminal"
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
        svg_ref="diagrams/terminal.svg",
        png_width=config.image_width,
        png_height=config.image_height,
        font_size=config.font_size,
        render_profile=config.image_profile,
    )
    assert report.ok, [item.to_dict() for item in report.violations]
    assert any(item.code == "visible_terminal_contact" for item in report.exemptions)
    return TerminalCase(graph=graph, svg_text=artifacts.svg_text, config=config)


def _root(svg_text: str) -> ET.Element:
    return ET.fromstring(svg_text)


def _fatal_codes(case: TerminalCase, svg_text: str) -> set[str]:
    from pidfactory.layout.routing import build_geometry

    geometry = build_geometry(
        case.graph,
        svg_width=case.config.svg_width,
        svg_height=case.config.svg_height,
        font_size=case.config.font_size,
        layout_key=case.graph.layout_key,
    )
    report = audit_svg_geometry(
        svg_text,
        case.graph,
        geometry,
        diagram_id=case.graph.id,
        svg_ref="diagrams/mutated_terminal.svg",
        png_width=case.config.image_width,
        png_height=case.config.image_height,
        font_size=case.config.font_size,
        render_profile=case.config.image_profile,
    )
    return {item.code for item in report.violations if item.severity.value == "fatal"}


def _bars(root: ET.Element) -> list[ET.Element]:
    return [item for item in root.iter() if item.get("data-role") == "terminal-bar"]


def test_bar_matches_declared_port_in_clean_artifact(terminal_case: TerminalCase) -> None:
    root = _root(terminal_case.svg_text)
    inlet = next(
        item
        for item in root.iter()
        if item.get("data-role") == "glyph" and item.get("data-terminal-side") == "right"
    )
    anchor_x, anchor_y = (
        float(value) for value in inlet.get("data-terminal-anchor", "").split(",")
    )
    bars = [item for item in inlet if item.get("data-role") == "terminal-bar"]
    assert len(bars) == 2
    outer = next(item for item in bars if item.get("data-terminal-kind") == "outer")
    assert abs(float(outer.get("x1", "0")) - anchor_x) < 0.01
    assert float(outer.get("y1", "0")) < anchor_y < float(outer.get("y2", "0"))
    assert not _fatal_codes(terminal_case, terminal_case.svg_text)


def test_inlet_bar_shifted_60px_with_invisible_anchor_preserved_is_fatal(
    terminal_case: TerminalCase,
) -> None:
    root = _root(terminal_case.svg_text)
    bars = _bars(root)
    assert bars
    outer = next(item for item in bars if item.get("data-terminal-kind") == "outer")
    anchor_before = next(
        item.get("data-terminal-anchor")
        for item in root.iter()
        if item.get("data-role") == "glyph" and item.get("data-terminal-side") == "right"
    )
    values = [float(outer.get(attr, "0")) for attr in ("x1", "x2")]
    for attr, value in zip(("x1", "x2"), values, strict=True):
        outer.set(attr, f"{value + 60:g}")
    assert (
        next(
            item.get("data-terminal-anchor")
            for item in root.iter()
            if item.get("data-role") == "glyph" and item.get("data-terminal-side") == "right"
        )
        == anchor_before
    )
    assert "visible_terminal_discontinuity" in _fatal_codes(
        terminal_case, ET.tostring(root, encoding="unicode")
    )


def test_missing_visible_bar_is_fatal(terminal_case: TerminalCase) -> None:
    root = _root(terminal_case.svg_text)
    bars = _bars(root)
    assert bars
    parent = next(parent for parent in root.iter() if bars[0] in list(parent))
    parent.remove(bars[0])
    assert "visible_terminal_missing" in _fatal_codes(
        terminal_case, ET.tostring(root, encoding="unicode")
    )


def test_extra_visible_stub_is_fatal(terminal_case: TerminalCase) -> None:
    root = _root(terminal_case.svg_text)
    bars = _bars(root)
    assert bars
    clone = ET.fromstring(ET.tostring(bars[0], encoding="unicode"))
    parent = next(parent for parent in root.iter() if bars[0] in list(parent))
    parent.append(clone)
    assert "visible_terminal_extra_stub" in _fatal_codes(
        terminal_case, ET.tostring(root, encoding="unicode")
    )
