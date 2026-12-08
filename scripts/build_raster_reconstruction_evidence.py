#!/usr/bin/env python3
"""Save a pixel-only reconstruction example for the supported serial-chain profile."""

from __future__ import annotations

import hashlib
import json
import random
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

from pidfactory.domain.patterns import build_multi_stage
from pidfactory.pipeline import render_graph, validate_graph
from pidfactory.raster_reconstruction import reconstruct_straight_serial_png
from pidfactory.visual_reconstruction import verify_svg_process_graph


def main() -> None:
    output = Path("docs/evidence/png_reconstruction_v1")
    output.mkdir(parents=True, exist_ok=True)
    graph = build_multi_stage(880, random.Random(1))
    rendered = render_graph(
        graph,
        svg_width=1800,
        svg_height=1000,
        font_size=24,
        png_width=1600,
        png_height=1000,
    )
    candidate_tags = tuple(component.tag for component in graph.components)

    # The raster parser receives only the rendered image bytes and the visible
    # tag spellings supplied by the query. Semantic comparison happens after it
    # returns, in this separate evidence-building layer.
    raster = reconstruct_straight_serial_png(rendered.png_bytes, candidate_tags)
    component_tags = {component.id: component.tag for component in graph.components}
    ports = graph.port_map()
    expected_edges = {
        (
            component_tags[ports[connection.source.id].component_id],
            component_tags[ports[connection.target.id].component_id],
        )
        for connection in graph.connections
        if connection.kind.value == "process_pipe"
    }
    raster_edges = {(edge.source_tag, edge.target_tag) for edge in raster.process_edges}
    graph_validation = validate_graph(graph)
    svg_validation = verify_svg_process_graph(graph, rendered.svg_text)
    if not graph_validation.ok:
        raise RuntimeError(f"graph validation failed: {graph_validation.failed_codes()}")
    if not raster.complete or raster_edges != expected_edges:
        raise RuntimeError(
            f"PNG reconstruction mismatch: {raster.issues}; {raster_edges ^ expected_edges}"
        )
    if not svg_validation.reconstruction.complete or not svg_validation.graph_relationships_match:
        raise RuntimeError(f"SVG reconstruction failed: {svg_validation.issues}")

    mutation_dir = output / "mutations"
    mutation_dir.mkdir(exist_ok=True)
    first_arrow = raster.process_edges[0].arrow_tip
    erased_image = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    erased_draw = ImageDraw.Draw(erased_image)
    erased_draw.rectangle(
        (first_arrow[0] - 40, first_arrow[1] - 16, first_arrow[0] + 35, first_arrow[1] + 16),
        fill="white",
    )
    # Restore the pipe stroke after erasing the arrowhead so this mutation
    # isolates direction evidence from line continuity.
    erased_draw.line((165, raster.route_row, 277, raster.route_row), fill="#111827", width=5)
    erased_bytes = BytesIO()
    erased_image.save(erased_bytes, format="PNG")
    erased_path = mutation_dir / "first_arrow_erased_pipe_preserved.png"
    erased_path.write_bytes(erased_bytes.getvalue())
    erased_result = reconstruct_straight_serial_png(erased_bytes.getvalue(), candidate_tags)
    if erased_result.complete:
        raise RuntimeError(
            "PNG mutation with an erased arrow unexpectedly remained fully reconstructable"
        )

    harmless_image = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    ImageDraw.Draw(harmless_image).point((12, 12), fill="#fefefe")
    harmless_bytes = BytesIO()
    harmless_image.save(harmless_bytes, format="PNG")
    harmless_path = mutation_dir / "harmless_background_pixel.png"
    harmless_path.write_bytes(harmless_bytes.getvalue())
    harmless_result = reconstruct_straight_serial_png(harmless_bytes.getvalue(), candidate_tags)
    if not harmless_result.complete:
        raise RuntimeError(
            f"harmless pixel mutation changed reconstruction: {harmless_result.issues}"
        )

    stem = "multi_stage_880"
    png_path = output / f"{stem}.png"
    svg_path = output / f"{stem}.svg"
    graph_path = output / f"{stem}.graph.json"
    report_path = output / f"{stem}.report.json"
    png_path.write_bytes(rendered.png_bytes)
    svg_path.write_text(rendered.svg_text, encoding="utf-8")
    graph_path.write_text(graph.model_dump_json(indent=2) + "\n", encoding="utf-8")
    report = {
        "schema_version": 1,
        "verification_scope": "clean horizontal serial process chains only",
        "parser_inputs": ["PNG bytes", "candidate visible tag spellings"],
        "parser_did_not_receive": ["semantic graph", "SVG", "coordinates", "answer key"],
        "question": "Which equipment tags form the directed process route from IN-880 to OUT-885?",
        "answer": [component_tags[component.id] for component in graph.components],
        "png_sha256": hashlib.sha256(png_path.read_bytes()).hexdigest(),
        "svg_sha256": hashlib.sha256(svg_path.read_bytes()).hexdigest(),
        "graph_sha256": hashlib.sha256(graph_path.read_bytes()).hexdigest(),
        "raster_reconstruction": {
            "status": raster.status,
            "image_size": raster.image_size,
            "recovered_tags": [tag.tag for tag in raster.tags],
            "tag_match_confidence": {tag.tag: tag.confidence for tag in raster.tags},
            "recovered_process_edges": [
                {
                    "source": edge.source_tag,
                    "target": edge.target_tag,
                    "arrow_score": edge.arrow_score,
                }
                for edge in raster.process_edges
            ],
            "route_row": raster.route_row,
            "issues": list(raster.issues),
            "exact_edge_match_to_semantic_graph": raster_edges == expected_edges,
        },
        "independent_svg_check": {
            "complete": svg_validation.reconstruction.complete,
            "relationships_match": svg_validation.graph_relationships_match,
            "issues": list(svg_validation.issues),
        },
        "raster_mutations": [
            {
                "mutation": "remove first arrowhead, restore continuous pipe stroke",
                "png": str(erased_path.relative_to(output)),
                "expected": "abstain because direction is not visible",
                "observed_status": erased_result.status,
                "issues": list(erased_result.issues),
            },
            {
                "mutation": "change one background pixel outside diagram evidence",
                "png": str(harmless_path.relative_to(output)),
                "expected": "preserve reconstruction",
                "observed_status": harmless_result.status,
                "issues": list(harmless_result.issues),
            },
        ],
        "graph_validation": {"ok": graph_validation.ok},
        "limitations": [
            "The raster parser intentionally abstains on branches, crossings, bends, instrument lines, and damaged images.",
            "Tag spellings are supplied as candidate visible text; raster OCR is template matching for the controlled font vocabulary.",
            "This evidence does not establish general P&ID raster parsing.",
        ],
    }
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
