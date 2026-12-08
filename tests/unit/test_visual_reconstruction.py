"""Parse-back tests over actual rendered P&ID geometry and deliberate mutations."""

from __future__ import annotations

import random
from io import BytesIO
from itertools import pairwise
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

from pidfactory.domain.interventions import AllOf, VariableGate, make_dependency_intervention_family
from pidfactory.domain.patterns import (
    build_competing_instrumentation,
    build_crossing,
    build_measurement_control,
    build_multi_stage,
    build_transfer,
)
from pidfactory.pipeline import render_graph
from pidfactory.visual_reconstruction import (
    audit_svg_typed_graph,
    reconstruct_process_graph,
    verify_png_raster_support,
    verify_svg_process_graph,
)


def _rendered_case():
    family = make_dependency_intervention_family(
        AllOf((VariableGate("A"), VariableGate("B"))), seed=219
    )
    variant = next(item for item in family.variants if all(item.state))
    rendered = render_graph(
        variant.graph,
        svg_width=1200,
        svg_height=800,
        font_size=16,
        png_width=1400,
        png_height=920,
    )
    return variant.graph, variant.question, rendered.svg_text


def _drop_data_attributes(svg: str) -> str:
    root = ET.fromstring(svg)
    for element in root.iter():
        for name in tuple(element.attrib):
            if name.startswith("data-") or name == "id":
                del element.attrib[name]
    return ET.tostring(root, encoding="unicode")


def _reverse_first_arrow(svg: str) -> str:
    root = ET.fromstring(svg)
    for element in root:
        if element.tag.rsplit("}", 1)[-1] != "polygon":
            continue
        raw = element.attrib.get("points", "")
        fields = [tuple(map(float, pair.split(","))) for pair in raw.split()]
        if (
            len(fields) != 3
            or max(
                max(x for x, _ in fields) - min(x for x, _ in fields),
                max(y for _, y in fields) - min(y for _, y in fields),
            )
            > 16
        ):
            continue
        center = (sum(x for x, _ in fields) / 3, sum(y for _, y in fields) / 3)
        tip = max(
            fields, key=lambda point: (point[0] - center[0]) ** 2 + (point[1] - center[1]) ** 2
        )
        base = [point for point in fields if point != tip]
        midpoint = ((base[0][0] + base[1][0]) / 2, (base[0][1] + base[1][1]) / 2)
        reversed_tip = (2 * midpoint[0] - tip[0], 2 * midpoint[1] - tip[1])
        changed = [reversed_tip, *base]
        element.attrib["points"] = " ".join(f"{x},{y}" for x, y in changed)
        return ET.tostring(root, encoding="unicode")
    raise AssertionError("fixture SVG contains no visible direction arrow")


def test_svg_reconstruction_recovers_graph_without_ids_or_metadata() -> None:
    graph, question, svg = _rendered_case()
    plain_svg = _drop_data_attributes(svg)

    audit = verify_svg_process_graph(graph, plain_svg, question)

    assert audit.reconstruction.complete, audit.issues
    assert audit.graph_relationships_match, audit.issues
    assert audit.recomputed_answer is question.answer is True
    assert audit.answer_matches is True
    assert len(audit.reconstruction.process_edges) == sum(
        edge.kind.value == "process_pipe" for edge in graph.connections
    )


def test_typed_svg_reconstruction_accepts_default_fourteen_unit_labels() -> None:
    graph = build_transfer(900, random.Random(0))
    rendered = render_graph(
        graph,
        svg_width=1600,
        svg_height=1000,
        font_size=14,
        png_width=1280,
        png_height=800,
    )

    recovered, matches = audit_svg_typed_graph(graph, rendered.svg_text)

    assert matches, recovered.issues
    assert recovered.complete


def test_visual_crossing_does_not_become_a_reconstructed_junction() -> None:
    graph = build_crossing(812, random.Random(0))
    rendered = render_graph(
        graph,
        svg_width=1200,
        svg_height=750,
        font_size=18,
        png_width=1400,
        png_height=875,
    )

    audit = verify_svg_process_graph(graph, _drop_data_attributes(rendered.svg_text))

    assert audit.reconstruction.complete, audit.issues
    assert audit.graph_relationships_match, audit.issues
    assert len(audit.reconstruction.nodes) == 6
    assert len(audit.reconstruction.process_edges) == 4
    recovered = {
        (edge.source_label, edge.target_label) for edge in audit.reconstruction.process_edges
    }
    assert recovered == {
        ("IN-812", "V-813"),
        ("V-813", "OUT-814"),
        ("IN-822", "P-823"),
        ("P-823", "OUT-824"),
    }


def test_open_crossing_annotation_is_not_misread_as_an_equipment_tag() -> None:
    svg = """<svg xmlns="http://www.w3.org/2000/svg">
      <circle cx="100" cy="100" r="6" fill="#ffffff" stroke="#64748b" />
      <text x="300" y="105" font-size="18">X@100,100</text>
    </svg>"""

    recovered = reconstruct_process_graph(svg)

    assert not any("visible labels have no supported symbol" in issue for issue in recovered.issues)
    assert "open crossing-marker annotations" in recovered.evidence


def test_visible_junction_tag_can_be_recovered_at_its_layout_label_distance() -> None:
    svg = """<svg xmlns="http://www.w3.org/2000/svg">
      <circle cx="100" cy="100" r="6" fill="#111827" />
      <text x="300" y="105" font-size="18">J-1234</text>
    </svg>"""

    recovered = reconstruct_process_graph(svg)

    assert recovered.complete, recovered.issues
    assert [node.label for node in recovered.nodes] == ["J-1234"]


def test_svg_parseback_recognizes_visible_instruments_without_treating_signals_as_pipes() -> None:
    graph = build_measurement_control(900, random.Random(0))
    rendered = render_graph(
        graph,
        svg_width=1800,
        svg_height=1200,
        font_size=20,
        png_width=2400,
        png_height=1600,
    )

    audit = verify_svg_process_graph(graph, rendered.svg_text)

    assert audit.reconstruction.complete, audit.issues
    assert audit.graph_relationships_match, audit.issues
    labels = {node.label for node in audit.reconstruction.nodes}
    assert {"PT-904", "PIC-905"}.issubset(labels)
    assert len(audit.reconstruction.process_edges) == 3


def test_png_raster_pixels_support_reconstructed_pipes_and_arrows() -> None:
    graph, _, _ = _rendered_case()
    rendered = render_graph(
        graph,
        svg_width=1200,
        svg_height=800,
        font_size=16,
        png_width=1400,
        png_height=920,
    )

    audit = verify_png_raster_support(rendered.svg_text, rendered.png_bytes)

    assert audit.supported, audit.issues
    assert audit.pipe_sample_count > 100
    assert audit.pipe_sample_support > 0.98
    assert len(audit.pipe_line_support) == sum(
        element.tag.rsplit("}", 1)[-1] == "polyline" and not element.attrib.get("stroke-dasharray")
        for element in ET.fromstring(rendered.svg_text)
    )
    assert all(count >= 3 for count in audit.arrow_ink_counts)


def test_renderer_places_arrows_on_routes_with_a_short_final_segment() -> None:
    graph = build_multi_stage(880, random.Random(1))
    rendered = render_graph(
        graph,
        svg_width=1800,
        svg_height=1000,
        font_size=24,
        png_width=1600,
        png_height=1000,
    )
    root = ET.fromstring(rendered.svg_text)
    arrow_count = sum(element.attrib.get("data-role") == "arrow" for element in root)
    process_edge_count = sum(
        connection.kind.value == "process_pipe" for connection in graph.connections
    )

    assert arrow_count == process_edge_count


def test_compact_instrumentation_routes_keep_direction_arrows() -> None:
    graph = build_competing_instrumentation(900, random.Random(0))
    rendered = render_graph(
        graph,
        svg_width=1800,
        svg_height=1000,
        font_size=24,
        png_width=1600,
        png_height=1000,
    )
    root = ET.fromstring(rendered.svg_text)
    arrow_count = sum(element.attrib.get("data-role") == "arrow" for element in root)
    process_edge_count = sum(
        connection.kind.value == "process_pipe" for connection in graph.connections
    )

    assert arrow_count == process_edge_count
    reconstruction, _ = audit_svg_typed_graph(graph, rendered.svg_text)
    assert not any("arrowhead" in issue for issue in reconstruction.issues)


def test_erased_png_process_line_fails_raster_corroboration() -> None:
    graph, _, _ = _rendered_case()
    rendered = render_graph(
        graph,
        svg_width=1200,
        svg_height=800,
        font_size=16,
        png_width=1400,
        png_height=920,
    )
    root = ET.fromstring(rendered.svg_text)
    line = next(
        element
        for element in root
        if element.tag.rsplit("}", 1)[-1] == "polyline"
        and not element.attrib.get("stroke-dasharray")
    )
    points = [tuple(map(float, pair.split(","))) for pair in line.attrib["points"].split()]
    view_x, view_y, view_width, view_height = map(
        float, root.attrib["viewBox"].replace(",", " ").split()
    )
    image = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    raster_points = [
        (
            round((x - view_x) * image.width / view_width),
            round((y - view_y) * image.height / view_height),
        )
        for x, y in points
    ]
    draw = ImageDraw.Draw(image)
    for start, end in pairwise(raster_points):
        draw.line((start, end), fill="white", width=12)
    mutated = BytesIO()
    image.save(mutated, format="PNG")

    audit = verify_png_raster_support(rendered.svg_text, mutated.getvalue())

    assert not audit.supported
    assert any("process-line" in issue for issue in audit.issues)


def test_reversed_visible_arrow_is_rejected_by_relationship_and_answer_check() -> None:
    graph, question, svg = _rendered_case()

    audit = verify_svg_process_graph(graph, _reverse_first_arrow(svg), question)

    assert audit.reconstruction.complete
    assert not audit.graph_relationships_match
    assert audit.answer_matches is None
    assert any("directed process edges differ" in issue for issue in audit.issues)


def test_missing_arrowhead_causes_validation_abstention() -> None:
    graph, question, svg = _rendered_case()
    root = ET.fromstring(svg)
    removed = False
    for element in list(root):
        if element.tag.rsplit("}", 1)[-1] == "polygon":
            raw = element.attrib.get("points", "")
            points = [tuple(map(float, pair.split(","))) for pair in raw.split()]
            if (
                len(points) == 3
                and max(
                    max(x for x, _ in points) - min(x for x, _ in points),
                    max(y for _, y in points) - min(y for _, y in points),
                )
                <= 16
            ):
                root.remove(element)
                removed = True
                break
    assert removed

    audit = verify_svg_process_graph(graph, ET.tostring(root, encoding="unicode"), question)

    assert not audit.reconstruction.complete
    assert audit.answer_matches is None
    assert any("arrowhead" in issue for issue in audit.issues)


def test_tag_removal_is_reported_as_incomplete_visual_evidence() -> None:
    graph, question, svg = _rendered_case()
    root = ET.fromstring(svg)
    for element in root:
        if element.tag.rsplit("}", 1)[-1] == "text" and element.text == "IN-1219":
            root.remove(element)
            break
    else:
        raise AssertionError("expected inlet label was not rendered")

    audit = verify_svg_process_graph(graph, ET.tostring(root, encoding="unicode"), question)

    assert not audit.reconstruction.complete
    assert audit.answer_matches is None
    assert any("unlabeled" in issue or "labels" in issue for issue in audit.issues)
