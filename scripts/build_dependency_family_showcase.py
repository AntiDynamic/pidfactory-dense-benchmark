"""Build a small gallery of distinct graph-compiled dependency families."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    DependencyExpression,
    VariableGate,
    dependency_expression_text,
    make_dependency_intervention_family,
)
from pidfactory.pipeline import audit_artifact_quality, render_graph, validate_artifacts
from pidfactory.runverifier import validate_saved_svg


def _families() -> tuple[tuple[str, DependencyExpression], ...]:
    a, b, c = (VariableGate(name) for name in "ABC")
    return (
        ("series_two", AllOf((a, b))),
        ("parallel_two", AnyOf((a, b))),
        ("shared_and_alternatives", AllOf((a, AnyOf((b, c))))),
        ("alternative_with_combined_dependencies", AnyOf((a, AllOf((b, c))))),
    )


def build_showcase(output: Path, *, seed: int) -> dict[str, object]:
    """Render complete truth tables and preserve per-variant verification data."""
    diagrams = output / "diagrams"
    graphs = output / "graphs"
    questions = output / "questions"
    for directory in (diagrams, graphs, questions):
        directory.mkdir(parents=True, exist_ok=True)

    family_records: list[dict[str, object]] = []
    tiles: list[Image.Image] = []
    ordinal = 0
    for family_index, (slug, expression) in enumerate(_families()):
        family = make_dependency_intervention_family(expression, seed=seed + family_index * 101)
        prompt = family.variants[0].question.prompt
        variant_records: list[dict[str, object]] = []
        for variant in family.variants:
            ordinal += 1
            state_name = "".join("1" if value else "0" for value in variant.state)
            stem = f"{slug}-state-{state_name}"
            artifacts = render_graph(
                variant.graph,
                svg_width=1800,
                svg_height=1100,
                font_size=18,
                png_width=1800,
                png_height=1100,
            )
            quality = audit_artifact_quality(
                artifacts,
                png_width=1800,
                png_height=1100,
                font_size=18,
                svg_ref=f"diagrams/{stem}.svg",
            )
            reports = validate_artifacts(
                artifacts,
                variant.question,
                png_width=1800,
                png_height=1100,
                font_size=18,
                svg_ref=f"diagrams/{stem}.svg",
                quality=quality,
            )
            failures = {
                name: report.failed_codes() for name, report in reports.items() if not report.ok
            }
            if failures or not quality.ok:
                raise ValueError(
                    f"{stem} failed validation: {failures}; "
                    f"visual fatal count={quality.classified_fatal_count}"
                )

            png_path = diagrams / f"{stem}.png"
            svg_path = diagrams / f"{stem}.svg"
            graph_path = graphs / f"{stem}.json"
            question_path = questions / f"{stem}.json"
            png_path.write_bytes(artifacts.png_bytes)
            svg_path.write_text(artifacts.svg_text, encoding="utf-8")
            graph_path.write_text(variant.graph.model_dump_json(indent=2) + "\n", encoding="utf-8")
            question_path.write_text(
                variant.question.model_dump_json(indent=2) + "\n", encoding="utf-8"
            )
            saved_svg_errors = validate_saved_svg(
                svg_path.read_text(encoding="utf-8"),
                variant.graph,
                artifacts.geometry,
                expected_view_box=artifacts.view_box,
            )
            if saved_svg_errors:
                raise ValueError(f"{stem} saved SVG verification failed: {saved_svg_errors}")
            image_hash = hashlib.sha256(png_path.read_bytes()).hexdigest()
            svg_hash = hashlib.sha256(svg_path.read_bytes()).hexdigest()
            variant_records.append(
                {
                    "stem": stem,
                    "state": dict(
                        zip(
                            (chr(ord("A") + index) for index in range(len(variant.state))),
                            variant.state,
                            strict=True,
                        )
                    ),
                    "answer": variant.expected_answer,
                    "graph_hash": variant.graph_hash,
                    "png_sha256": image_hash,
                    "svg_sha256": svg_hash,
                    "components": len(variant.graph.components),
                    "junctions": len(variant.graph.junctions),
                    "connections": len(variant.graph.connections),
                    "visual_quality_fatal_count": quality.classified_fatal_count,
                    "raw_segment_contacts": quality.raw_segment_pair_intersections,
                    "validation": {
                        name: {"ok": report.ok, "failed_codes": report.failed_codes()}
                        for name, report in reports.items()
                    },
                    "saved_svg_errors": saved_svg_errors,
                }
            )
            with Image.open(png_path) as rendered:
                rendered.thumbnail((480, 270))
                tile = Image.new("RGB", (500, 310), "white")
                tile.paste(rendered, ((500 - rendered.width) // 2, 5))
                ImageDraw.Draw(tile).text(
                    (10, 282), f"{slug} · {state_name} · {variant.expected_answer}", fill="black"
                )
                tiles.append(tile)

        family_records.append(
            {
                "family_id": slug,
                "dependency": dependency_expression_text(expression),
                "variables": list(family.variable_names),
                "question": prompt,
                "operation": "reachable_process",
                "complete_state_count": len(variant_records),
                "answer_vector": [item["answer"] for item in variant_records],
                "dependency_certificate": family.dependency_certificate(),
                "variants": variant_records,
            }
        )

    columns = 4
    rows = (len(tiles) + columns - 1) // columns
    contact = Image.new("RGB", (columns * 500, rows * 310), (235, 238, 242))
    for index, tile in enumerate(tiles):
        contact.paste(tile, ((index % columns) * 500, (index // columns) * 310))
    contact.save(output / "contact_sheet.png")

    manifest = {
        "seed": seed,
        "generator": "make_dependency_intervention_family",
        "family_count": len(family_records),
        "variant_count": ordinal,
        "families": family_records,
        "limitations": [
            "These are synthetic development examples, not independently reviewed benchmark items.",
            "All families currently use direction reversal on junction-to-junction process edges.",
            "Different formulas are graph-compiled, but model behavior has not been evaluated.",
        ],
    }
    (output / "family_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        "# Generalized series/parallel dependency-family showcase\n\n"
        f"Seed: `{seed}`. This gallery contains {len(family_records)} distinct monotone "
        f"series/parallel dependency structures and {ordinal} validated truth-table variants. "
        "Every answer is computed from the compiled typed graph and checked against the declared "
        "dependency expression. The manifest records graph/image hashes and validation outputs.\n\n"
        "These development examples do not establish independent answerability, model performance, "
        "or research novelty. Intervention types are currently limited to direction changes on "
        "junction-to-junction process edges.\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    args = parser.parse_args()
    report = build_showcase(args.out, seed=args.seed)
    print(
        f"Built {report['family_count']} families / {report['variant_count']} variants at {args.out}"
    )


if __name__ == "__main__":
    main()
