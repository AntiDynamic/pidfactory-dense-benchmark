#!/usr/bin/env python3
"""Build matched first/middle/last control-signal intervention families."""

from __future__ import annotations

import hashlib
import json
import random
import subprocess
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageChops, ImageDraw

from pidfactory.domain.graph import enumerate_process_paths
from pidfactory.domain.heterogeneous_interventions import make_control_signal_position_family
from pidfactory.domain.instrumentation_contract import (
    instrumentation_evidence_contract,
    instrumentation_strategy_predictions,
)
from pidfactory.domain.patterns import build_competing_instrumentation
from pidfactory.domain.schema import ComponentType, QuestionFamily
from pidfactory.oracle import generate_question
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph, validate_oracle
from pidfactory.visual_reconstruction import audit_svg_typed_graph, verify_svg_process_graph

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/evidence/instrument_signal_families_v4"
SEEDS = (0, 1, 5, 8)


def _tag(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _remove_signal_polylines(svg: str) -> str:
    root = ET.fromstring(svg)
    for element in tuple(root):
        is_signal = (
            _tag(element) == "polyline" and element.attrib.get("stroke", "").lower() == "#2563eb"
        )
        if is_signal:
            root.remove(element)
    return ET.tostring(root, encoding="unicode")


def _label_signature(
    svg: str,
) -> tuple[tuple[tuple[tuple[str, str], ...], str], ...]:
    root = ET.fromstring(svg)
    labels = tuple(
        (tuple(sorted(element.attrib.items())), (element.text or "").strip())
        for element in root.iter()
        if _tag(element) == "text" and element.attrib.get("data-role") == "label"
    )
    return tuple(sorted(labels))


def _signal_pixel_mask(svg_texts: tuple[str, ...], image_size: tuple[int, int]) -> Image.Image:
    width, height = image_size
    mask = Image.new("L", image_size, 0)
    draw = ImageDraw.Draw(mask)
    for svg in svg_texts:
        root = ET.fromstring(svg)
        view_box = [float(value) for value in root.attrib["viewBox"].replace(",", " ").split()]
        min_x, min_y, view_width, view_height = view_box
        scale_x, scale_y = width / view_width, height / view_height
        scale = max(scale_x, scale_y)
        for element in root:
            if _tag(element) != "polyline" or element.attrib.get("stroke", "").lower() != "#2563eb":
                continue
            points = [
                tuple(float(coordinate) for coordinate in pair.split(","))
                for pair in element.attrib.get("points", "").split()
            ]
            pixels = [
                (round((x - min_x) * scale_x), round((y - min_y) * scale_y)) for x, y in points
            ]
            if len(pixels) >= 2:
                draw.line(pixels, fill=255, width=max(10, round(8 * scale)), joint="curve")
    return mask


def _pixel_diff_confined(
    first: bytes, second: bytes, svg_pair: tuple[str, str]
) -> tuple[bool, int]:
    image_a = Image.open(BytesIO(first)).convert("RGB")
    image_b = Image.open(BytesIO(second)).convert("RGB")
    if image_a.size != image_b.size:
        return False, -1
    difference = ImageChops.difference(image_a, image_b).convert("L")
    count = sum(1 for value in difference.getdata() if value)
    allowed = _signal_pixel_mask(svg_pair, image_a.size)
    outside = ImageChops.multiply(difference, ImageChops.invert(allowed))
    return outside.getbbox() is None, count


def _constructor_position_distribution(sample_count: int = 256) -> dict[str, dict[str, int]]:
    """Measure controlled valve indices over independent constructor seeds."""
    distribution: dict[str, dict[str, int]] = {}
    for seed in range(sample_count):
        graph = build_competing_instrumentation(100_000 + seed * 100, random.Random(seed))
        components = graph.component_map()
        source = next(item for item in graph.components if item.type is ComponentType.INLET)
        target = next(item for item in graph.components if item.type is ComponentType.OUTLET)
        for route, _ in enumerate_process_paths(graph, source.id, target.id):
            valves = [
                node
                for node in route
                if node in components and components[node].type is ComponentType.CONTROL_VALVE
            ]
            vessel = next(
                node
                for node in route
                if node in components and components[node].type is ComponentType.VESSEL
            )
            transmitter = next(
                graph.endpoint_owner_id(edge.target)
                for edge in graph.connections
                if edge.kind.value == "measurement_link"
                and graph.endpoint_owner_id(edge.source) == vessel
            )
            controller = next(
                graph.endpoint_owner_id(edge.target)
                for edge in graph.connections
                if edge.kind.value == "control_signal"
                and graph.endpoint_owner_id(edge.source) == transmitter
            )
            controlled_valve = next(
                graph.endpoint_owner_id(edge.target)
                for edge in graph.connections
                if edge.kind.value == "control_signal"
                and graph.endpoint_owner_id(edge.source) == controller
            )
            counts = distribution.setdefault(
                f"{len(valves)}_valves", {str(index): 0 for index in range(len(valves))}
            )
            counts[str(valves.index(controlled_valve))] += 1
    return distribution


def build(output: Path = OUTPUT) -> dict[str, object]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite evidence: {output}")
    output.mkdir(parents=True)
    rows: list[dict[str, object]] = []
    topology_classes: set[str] = set()

    for family_index, seed in enumerate(SEEDS, start=1):
        graph = build_competing_instrumentation(8000 + family_index * 100, random.Random(seed))
        question = generate_question(
            graph,
            (QuestionFamily.INSTRUMENT,),
            seed=seed + 900,
            sample_index=family_index,
            grammar_profile="diagnostic_v3",
            allowed_programs=("route_instrument_control_valve_v2",),
        )
        if question is None:
            raise RuntimeError(f"seed {seed} has no route-conditioned instrument question")
        contract = instrumentation_evidence_contract(graph, question.arguments)
        if not contract["accepted"]:
            raise RuntimeError(f"seed {seed} fails reasoning evidence contract: {contract}")
        family = make_control_signal_position_family(graph, question)

        provisional_artifacts = [
            render_graph(
                state.graph,
                svg_width=2800,
                svg_height=2100,
                font_size=18,
                png_width=1800,
                png_height=1350,
            )
            for state in family.states
        ]
        clearance_states = tuple(
            (artifacts.graph, tuple(artifacts.geometry.segments))
            for artifacts in provisional_artifacts
        )
        crossing_by_key = {
            (
                round(crossing.point.x, 6),
                round(crossing.point.y, 6),
                crossing.edge_ids,
            ): crossing
            for artifacts in provisional_artifacts
            for crossing in artifacts.geometry.crossings
        }
        clearance_crossings = tuple(crossing_by_key[key] for key in sorted(crossing_by_key))

        state_rows = []
        artifacts_by_position = {}
        for state in family.states:
            artifacts = render_graph(
                state.graph,
                svg_width=2800,
                svg_height=2100,
                font_size=18,
                png_width=1800,
                png_height=1350,
                label_clearance_states=clearance_states,
                label_clearance_crossings=clearance_crossings,
            )
            reports = validate_artifacts(
                artifacts,
                state.question,
                png_width=1800,
                png_height=1350,
                font_size=18,
                svg_ref=f"family-{family_index:02d}/{state.position}.svg",
            )
            failed = {
                name: report.failed_codes() for name, report in reports.items() if not report.ok
            }
            if (
                failed
                or not validate_graph(state.graph, spec=state.question).ok
                or not validate_oracle(state.graph, state.question).ok
            ):
                raise RuntimeError(
                    f"family {family_index} {state.position} failed validation: {failed}"
                )
            process_audit = verify_svg_process_graph(
                state.graph, artifacts.svg_text, state.question
            )
            typed_audit, typed_matches = audit_svg_typed_graph(state.graph, artifacts.svg_text)
            if (
                not process_audit.reconstruction.complete
                or not process_audit.graph_relationships_match
            ):
                raise RuntimeError(f"process SVG reconstruction failed: {process_audit.issues}")
            if not typed_audit.complete or not typed_matches:
                raise RuntimeError(f"typed SVG reconstruction failed: {typed_audit.issues}")
            artifacts_by_position[state.position] = artifacts
            strategy_predictions = instrumentation_strategy_predictions(
                state.graph, state.question.arguments
            )
            stem = f"family-{family_index:02d}-{state.position}"
            (output / f"{stem}.png").write_bytes(artifacts.png_bytes)
            (output / f"{stem}.svg").write_text(artifacts.svg_text, encoding="utf-8")
            (output / f"{stem}.graph.json").write_text(
                json.dumps(state.graph.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            (output / f"{stem}.question.json").write_text(
                json.dumps(state.question.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            state_rows.append(
                {
                    "position": state.position,
                    "answer": state.answer,
                    "strategy_predictions": strategy_predictions,
                    "question_prompt_unchanged": state.question.prompt == question.prompt,
                    "process_pipe_count": sum(
                        edge.kind.value == "process_pipe" for edge in state.graph.connections
                    ),
                    "measurement_link_count": sum(
                        edge.kind.value == "measurement_link" for edge in state.graph.connections
                    ),
                    "control_signal_count": sum(
                        edge.kind.value == "control_signal" for edge in state.graph.connections
                    ),
                    "validation_gates": {name: report.ok for name, report in reports.items()},
                    "typed_svg_reconstruction_complete": typed_audit.complete,
                    "typed_svg_relationships_match": typed_matches,
                    "independent_png_typed_reconstruction": "not_implemented",
                }
            )

        component_map = graph.component_map()
        label_signatures = {
            position: _label_signature(artifacts.svg_text)
            for position, artifacts in artifacts_by_position.items()
        }
        if len(set(label_signatures.values())) != 1:
            raise RuntimeError(f"family {family_index} changed label geometry: {label_signatures}")
        base_svg = _remove_signal_polylines(artifacts_by_position["first"].svg_text)
        for position in ("middle", "last"):
            if _remove_signal_polylines(artifacts_by_position[position].svg_text) != base_svg:
                raise RuntimeError("matched family changed SVG outside the intended signal path")
        image_diffs = []
        for first_pos, second_pos in (("first", "middle"), ("middle", "last")):
            confined, changed_pixels = _pixel_diff_confined(
                artifacts_by_position[first_pos].png_bytes,
                artifacts_by_position[second_pos].png_bytes,
                (
                    artifacts_by_position[first_pos].svg_text,
                    artifacts_by_position[second_pos].svg_text,
                ),
            )
            if not confined:
                raise RuntimeError(
                    f"pixel changes escaped the signal path with fixed labels: {first_pos}->{second_pos}"
                )
            image_diffs.append(
                {
                    "from": first_pos,
                    "to": second_pos,
                    "changed_pixels": changed_pixels,
                    "confined_to_signal_paths_with_fixed_label_geometry": True,
                }
            )

        branch_count = sum(component.type is ComponentType.VESSEL for component in graph.components)
        valves_per_branch = (
            sum(component.type is ComponentType.CONTROL_VALVE for component in graph.components)
            // branch_count
        )
        topology_classes.add(f"two_routes_{valves_per_branch}_valves_per_route")
        rows.append(
            {
                "seed": seed,
                "topology_class": f"two_routes_{valves_per_branch}_valves_per_route",
                "component_count": len(graph.components),
                "family_question": question.prompt,
                "signal_connection_id": family.changed_signal_id,
                "route_valve_order": [component_map[item].tag for item in family.route_valve_ids],
                "answers_by_position": {state.position: state.answer for state in family.states},
                "base_question_strategy_contract": contract["predictions"],
                "shortcut_accuracy_over_three_variants": {
                    strategy: sum(
                        row["strategy_predictions"].get(strategy) == row["answer"]
                        for row in state_rows
                    )
                    for strategy in (
                        "first_valve_on_route",
                        "middle_valve_on_route",
                        "last_valve_on_route",
                        "nearest_control_valve",
                        "vessel_suffix_plus_one",
                    )
                },
                "process_only_returns_ambiguous_set": all(
                    isinstance(row["strategy_predictions"]["process_only"], tuple)
                    for row in state_rows
                ),
                "states": state_rows,
                "svg_identical_outside_signal_paths": True,
                "label_geometry_identical": True,
                "label_signature_sha256": hashlib.sha256(
                    repr(next(iter(label_signatures.values()))).encode()
                ).hexdigest(),
                "pixel_diff_checks": image_diffs,
            }
        )

    manifest = {
        "schema_version": "instrument-signal-families-v4",
        "generator_source_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
        ).stdout.strip(),
        "status": "matched semantic intervention families; model and human review pending",
        "family_count": len(rows),
        "variant_count": sum(len(row["states"]) for row in rows),
        "topology_classes": sorted(topology_classes),
        "topology_class_count": len(topology_classes),
        "shortcut_baseline_accuracy": {
            strategy: {
                "correct": sum(
                    family["shortcut_accuracy_over_three_variants"][strategy] for family in rows
                ),
                "total": len(rows) * 3,
            }
            for strategy in (
                "first_valve_on_route",
                "middle_valve_on_route",
                "last_valve_on_route",
                "nearest_control_valve",
                "vessel_suffix_plus_one",
            )
        },
        "constructor_assignment_distribution": _constructor_position_distribution(),
        "question_answer_position_distribution": {
            position: sum(
                state["position"] == position for family in rows for state in family["states"]
            )
            for position in ("first", "middle", "last")
        },
        "label_position_baseline": {
            "families_with_identical_label_geometry": sum(
                family["label_geometry_identical"] for family in rows
            ),
            "family_count": len(rows),
            "state_specific_label_cue": False,
        },
        "process_only_ambiguity_count": {
            "ambiguous": 3 * sum(family["process_only_returns_ambiguous_set"] for family in rows),
            "total": 3 * len(rows),
        },
        "intervention": "The controller signal target moves among first, middle and last valves. Tags, process pipes, measurement links, layout hints, all label geometry and question prompts remain identical. Labels are placed against the union of all family-state signal routes, and image differences are permitted only along the changed signal path.",
        "families": rows,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (output / "README.md").write_text(
        "# Instrument signal assignment families v3\n\n"
        "Each family has the same two-branch process drawing, equipment tags, measurement links, all label positions, and exact question text across three states. Only one controller-signal endpoint changes: first, middle, or last valve on the selected route. The v2 oracle derives the selected vessel from visible route constraints; it receives no vessel ID argument. SVG differences outside signal paths and PNG differences outside signal strokes are rejected. The manifest includes controlled-valve position frequencies across 256 constructor seeds and shortcut baselines across the rendered intervention states.\n\n"
        "Every state passed the graph, oracle, geometry, SVG typed-relationship, and raster corroboration gates. The raster corroboration remains SVG-guided; independent PNG typed-edge reconstruction and model evaluation are not claimed.\n"
    )
    return manifest


if __name__ == "__main__":
    result = build()
    print(
        json.dumps(
            {key: result[key] for key in ("family_count", "variant_count", "topology_classes")},
            indent=2,
        )
    )
