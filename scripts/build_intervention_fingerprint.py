"""Render a validated eight-member directed-reachability intervention family."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from pidfactory.domain.interventions import make_reachability_intervention_family
from pidfactory.pipeline import audit_artifact_quality, render_graph, validate_artifacts
from pidfactory.runverifier import validate_saved_svg


def _write_blind_package(path: Path, image_bytes: bytes, question: str) -> None:
    """Write a stable ZIP with no answer-bearing member names or timestamps."""
    members = {
        "image.png": image_bytes,
        "question.txt": question + "\n\nAnswer Yes or No. If unclear, state that.\n",
        "response.txt": (
            "Answer:\nReadable: yes / no\nUnambiguous: yes / no\n"
            "Visible evidence:\nConfidence: high / medium / low\n"
        ),
    }
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for name, content in members.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            package.writestr(info, content)


def build_gallery(output: Path, *, seed: int) -> dict[str, object]:
    """Build full-resolution images, private certificates and blind review zips."""
    for directory in ("graphs", "diagrams", "review_packages"):
        (output / directory).mkdir(parents=True, exist_ok=True)
    family = make_reachability_intervention_family(seed)
    prompt = family.variants[0].question.prompt
    records: list[dict[str, object]] = []
    thumbnails: list[Image.Image] = []

    for index, variant in enumerate(family.variants, start=1):
        name = f"network-{index:02d}"
        artifacts = render_graph(
            variant.graph,
            svg_width=2500,
            svg_height=1400,
            font_size=18,
            png_width=2500,
            png_height=1400,
        )
        reports = validate_artifacts(
            artifacts,
            variant.question,
            png_width=2500,
            png_height=1400,
            font_size=18,
            svg_ref=f"diagrams/{name}.svg",
        )
        failed = {
            layer: report.failed_codes() for layer, report in reports.items() if not report.ok
        }
        quality = audit_artifact_quality(
            artifacts,
            png_width=2500,
            png_height=1400,
            font_size=18,
            svg_ref=f"diagrams/{name}.svg",
        )
        if failed or not quality.ok:
            raise ValueError(
                f"{name} failed pre-save visual validation: {failed}, "
                f"fatal={quality.classified_fatal_count}"
            )

        png_path = output / "diagrams" / f"{name}.png"
        svg_path = output / "diagrams" / f"{name}.svg"
        graph_path = output / "graphs" / f"{name}.json"
        question_path = output / "diagrams" / f"{name}.question.json"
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
            raise ValueError(f"{name} saved SVG failed verification: {saved_svg_errors}")

        png_hash = hashlib.sha256(png_path.read_bytes()).hexdigest()
        svg_hash = hashlib.sha256(svg_path.read_bytes()).hexdigest()
        graph_file_hash = hashlib.sha256(graph_path.read_bytes()).hexdigest()
        token = hashlib.sha256(f"blind:{variant.graph_hash}:review-v1".encode()).hexdigest()[:12]
        package_path = output / "review_packages" / f"review-{token}.zip"
        _write_blind_package(package_path, png_path.read_bytes(), prompt)

        records.append(
            {
                "neutral_case_id": name,
                "review_package": package_path.name,
                "state": variant.state,
                "expected_answer": variant.expected_answer,
                "question": prompt,
                "program": variant.question.program,
                "arguments": variant.question.arguments,
                "graph_hash": variant.graph_hash,
                "saved_graph_sha256": graph_file_hash,
                "png_sha256": png_hash,
                "svg_sha256": svg_hash,
                "view_box": [
                    artifacts.view_box.x,
                    artifacts.view_box.y,
                    artifacts.view_box.width,
                    artifacts.view_box.height,
                ],
                "validation": {
                    layer: {"ok": report.ok, "failed_codes": report.failed_codes()}
                    for layer, report in reports.items()
                },
                "visual_quality_fatal_count": quality.classified_fatal_count,
                "raw_segment_contacts": quality.raw_segment_pair_intersections,
                "saved_svg_contact_errors": saved_svg_errors,
            }
        )
        with Image.open(png_path) as image:
            image.thumbnail((520, 292))
            tile = Image.new("RGB", (540, 330), "white")
            tile.paste(image, ((540 - image.width) // 2, 8))
            ImageDraw.Draw(tile).text((12, 305), name, fill="black")
            thumbnails.append(tile)

    contact = Image.new("RGB", (2160, 660), (235, 238, 242))
    for index, thumbnail in enumerate(thumbnails):
        contact.paste(thumbnail, ((index % 4) * 540, (index // 4) * 330))
    contact.save(output / "contact_sheet.png")

    certificate = {
        "seed": seed,
        "expression": family.expression,
        "dependency_analysis": family.dependency_certificate(),
        "variables": {
            "A": "directed connection L002",
            "B": "directed connection L004",
            "C": "directed connection L008",
        },
        "answer_vector": [
            {
                "A": item["state"][0],
                "B": item["state"][1],
                "C": item["state"][2],
                "answer": item["expected_answer"],
            }
            for item in records
        ],
        "question": prompt,
        "variants": records,
        "all_eight_states_validated": True,
        "independent_oracle": "reachable_process with graph reachability and bounded enumeration checks",
    }
    (output / "family_certificate.json").write_text(
        json.dumps(certificate, indent=2) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        f"""# Three-variable directed reachability intervention family

This prototype constructs eight valid diagrams from one connected network. The same question is asked in every image: “{prompt}”

The interventions reverse three junction-to-junction process connections. `A` is the shared upstream connection; `B` and `C` are alternative downstream branch connections. Component identities, positions, undirected connectivity and question wording are preserved. Only the three directed edge orientations change. No valve states or physical process assumptions are modeled.

The answer vector is derived from the compiled graph and checked against `A AND (B OR C)`. The certificate also reports context-specific pivotal variables and minimal changes between all-false/all-true states, derived from the eight graph-evaluated answers. Every graph passed graph/oracle validation, every saved SVG passed geometry verification, and all images passed automated visual checks with zero fatal contacts. `review_packages/` contains an image, the shared question and response fields only; answer/state mapping is in the separate owner certificate.

The contact sheet is a navigation view. Inspect full-resolution files in `diagrams/`. This is one small synthetic intervention family, not independent human review or a model result.
""",
        encoding="utf-8",
    )
    return certificate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    args = parser.parse_args()
    certificate = build_gallery(args.out, seed=args.seed)
    print(f"Rendered {len(certificate['variants'])} certified variants -> {args.out}")
    print(f"Answer vector: {[row['answer'] for row in certificate['answer_vector']]}")


if __name__ == "__main__":
    main()
