#!/usr/bin/env python3
"""Render matched tag-reassignment interventions on heterogeneous diagrams."""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw

from pidfactory.domain.heterogeneous_interventions import (
    make_control_valve_tag_reassignment_pair,
)
from pidfactory.domain.patterns import build_competing_instrumentation
from pidfactory.domain.schema import QuestionFamily
from pidfactory.oracle import generate_question
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.visual_reconstruction import verify_png_raster_support, verify_svg_process_graph

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/heterogeneous_tag_reassignment_v1"


def _svg_without_visible_labels(svg_text: str) -> bytes:
    root = ET.fromstring(svg_text)
    parent_by_child = {child: parent for parent in root.iter() for child in parent}
    for element in list(root.iter()):
        if element.attrib.get("data-role") == "label":
            parent = parent_by_child.get(element)
            if parent is not None:
                parent.remove(element)
    return ET.tostring(root, encoding="utf-8")


def build(output: Path = OUTPUT) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {output}")
    output.mkdir(parents=True)
    families: list[dict[str, object]] = []

    for index, seed in enumerate((230, 410, 880), start=1):
        graph = build_competing_instrumentation(2000 + index * 100, random.Random(seed))
        question = generate_question(
            graph,
            (QuestionFamily.INSTRUMENT,),
            seed=seed + 1,
            sample_index=index,
            grammar_profile="diagnostic_v3",
            allowed_programs=("route_instrument_control_valve_v2",),
        )
        if question is None:
            raise RuntimeError(f"could not generate instrument question for seed {seed}")
        pair = make_control_valve_tag_reassignment_pair(graph, question)
        if pair.first.question.prompt != pair.second.question.prompt:
            raise RuntimeError("intervention changed question wording")

        family_dir = output / f"family-{index:02d}"
        family_dir.mkdir()
        states = []
        artifacts_by_state = []
        for state in (pair.first, pair.second):
            artifacts = render_graph(
                state.graph,
                svg_width=1700,
                svg_height=1100,
                font_size=18,
                png_width=1700,
                png_height=1100,
            )
            reports = validate_artifacts(
                artifacts,
                state.question,
                png_width=1700,
                png_height=1100,
                font_size=18,
                svg_ref=f"family-{index:02d}/state-{int(state.swapped)}.svg",
            )
            failed = {
                name: report.failed_codes() for name, report in reports.items() if not report.ok
            }
            if failed:
                raise RuntimeError(f"family {index} state {state.swapped} failed: {failed}")
            svg_audit = verify_svg_process_graph(state.graph, artifacts.svg_text)
            png_audit = verify_png_raster_support(artifacts.svg_text, artifacts.png_bytes)
            if not svg_audit.reconstruction.complete or not svg_audit.graph_relationships_match:
                raise RuntimeError(f"process SVG reconstruction failed: {svg_audit.issues}")
            if not png_audit.supported:
                raise RuntimeError(f"PNG corroboration failed: {png_audit.issues}")

            suffix = "swapped" if state.swapped else "base"
            (family_dir / f"{suffix}.png").write_bytes(artifacts.png_bytes)
            (family_dir / f"{suffix}.svg").write_text(artifacts.svg_text, encoding="utf-8")
            (family_dir / f"{suffix}.graph.json").write_text(
                json.dumps(state.graph.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            (family_dir / f"{suffix}.question.json").write_text(
                json.dumps(state.question.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            states.append(
                {
                    "state": suffix,
                    "reference_answer": state.answer,
                    "graph_hash": state.graph_hash,
                    "artifacts_validated": True,
                    "process_svg_reconstruction_matches": True,
                    "png_raster_corroboration_supported": True,
                }
            )
            artifacts_by_state.append((state, artifacts))

        (_, base_artifacts), (_, swap_artifacts) = artifacts_by_state
        if base_artifacts.png_bytes == swap_artifacts.png_bytes:
            raise RuntimeError("answer-changing label intervention produced identical PNGs")
        if _svg_without_visible_labels(base_artifacts.svg_text) != _svg_without_visible_labels(
            swap_artifacts.svg_text
        ):
            raise RuntimeError("non-label SVG content changed during tag reassignment")

        base_image = np.asarray(Image.open(family_dir / "base.png").convert("RGB"))
        swap_image = np.asarray(Image.open(family_dir / "swapped.png").convert("RGB"))
        changed = np.any(base_image != swap_image, axis=2)
        allowed = Image.new("1", (base_image.shape[1], base_image.shape[0]), 0)
        draw = ImageDraw.Draw(allowed)
        frame = base_artifacts.view_box
        if frame is None:
            raise RuntimeError("rendered counterfactual is missing its saved viewBox")
        scale_x = base_image.shape[1] / frame.width
        scale_y = base_image.shape[0] / frame.height
        for component_id in pair.reassigned_component_ids:
            label = next(
                label for label in base_artifacts.geometry.labels if label.owner_id == component_id
            )
            rect = label.rect
            draw.rectangle(
                (
                    int((rect.x - frame.x) * scale_x) - 3,
                    int((rect.y - frame.y) * scale_y) - 3,
                    int((rect.x + rect.width - frame.x) * scale_x) + 3,
                    int((rect.y + rect.height - frame.y) * scale_y) + 3,
                ),
                fill=1,
            )
        allowed_pixels = np.asarray(allowed, dtype=bool)
        unexpected_pixels = int(np.count_nonzero(changed & ~allowed_pixels))
        changed_pixels = int(np.count_nonzero(changed))
        if unexpected_pixels:
            raise RuntimeError(
                f"family {index} changed {unexpected_pixels} pixels outside reassigned tag labels"
            )

        families.append(
            {
                "family_id": f"tag-swap-{index:02d}",
                "seed": seed,
                "states": states,
                "question_identical": pair.first.question.prompt == pair.second.question.prompt,
                "route_topology_identical": pair.first.graph.connections
                == pair.second.graph.connections,
                "reassigned_component_ids": list(pair.reassigned_component_ids),
                "changed_pixels": changed_pixels,
                "unexpected_changed_pixels_outside_tag_labels": unexpected_pixels,
                "answer_changed": pair.first.answer != pair.second.answer,
                "process_svg_reconstruction_supported": True,
                "independent_instrument_pixel_reconstruction": "not_supported",
            }
        )

    manifest = {
        "schema_version": "heterogeneous-tag-reassignment-v1",
        "generator_source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "family_count": len(families),
        "topology_classes": 1,
        "states_per_family": 2,
        "answer_preserving_families": 0,
        "answer_changing_families": len(families),
        "families": families,
        "verification_scope": "Process edges are independently reconstructed from serialized SVG and corroborated against PNG pixels. Current independent parser does not reconstruct measurement/control associations from pixels.",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        "# Heterogeneous instrument tag-reassignment interventions v1\n\n"
        "Each family uses the same two-branch process/instrument graph, question wording, process route, measurement links, signal links and layout. The two control-valve tags are reassigned between their symbols; the executable route/instrument oracle recomputes the resulting tag answer. The rendered SVG comparison requires all non-label primitives to be identical, and changed PNG pixels must lie inside the two reassigned valve-label bounds.\n\n"
        "All six images passed graph, oracle, geometry, image, visual-quality and raster validation. The process-only SVG reconstruction matched for every state. Instrument associations are not yet reconstructed independently from pixels, so the evidence does not claim full visual verification of the signal chain. The three families are seeded instances of one topology class; human review is pending.\n\n"
        "Rebuild with `uv run python scripts/build_heterogeneous_tag_interventions.py`. Existing evidence is never overwritten.\n",
        encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, sort_keys=True))
