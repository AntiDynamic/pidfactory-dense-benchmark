"""Create pixel-checked masked examples from the generalized family gallery."""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from PIL import Image

from pidfactory.answerability import (
    assess_family_answerability,
    edge_pixel_mask,
    mask_png_region,
    visible_pixels_equal,
)
from pidfactory.canonical import canonical_hash
from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
)
from pidfactory.domain.schema import DiagramGraph
from pidfactory.layout.framing import ViewBox
from pidfactory.layout.routing import build_geometry


def _view_box(svg_path: Path) -> ViewBox:
    root = ElementTree.parse(svg_path).getroot()
    values = root.attrib.get("viewBox", "").replace(",", " ").split()
    if len(values) != 4:
        raise ValueError(f"saved SVG has no valid viewBox: {svg_path}")
    return ViewBox(*(float(value) for value in values))


def _edge_id(graph: DiagramGraph, variable: str) -> str:
    contract = graph.metadata.get("composition_contract", {})
    edges = contract.get("intervention_edge_ids", {}) if isinstance(contract, dict) else {}
    edge_id = edges.get(f"gate_{variable}") if isinstance(edges, dict) else None
    if not isinstance(edge_id, str):
        raise ValueError(f"saved graph is missing the declared edge for {variable}")
    return edge_id


def build_gallery(family_dir: Path, output: Path, *, seed: int) -> dict[str, object]:
    """Build one masked PNG per observation context and answer-free review ZIPs."""
    manifest = json.loads((family_dir / "family_manifest.json").read_text(encoding="utf-8"))
    family_record = next(
        item for item in manifest["families"] if item["family_id"] == "shared_and_alternatives"
    )
    expression = AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C")))))
    family = make_dependency_intervention_family(expression, seed=seed)
    saved_by_state = {
        tuple(item["state"][name] for name in family.variable_names): item
        for item in family_record["variants"]
    }
    if len(saved_by_state) != len(family.variants):
        raise ValueError("saved gallery does not contain the complete dependency family")
    for variant in family.variants:
        if saved_by_state[variant.state]["graph_hash"] != variant.graph_hash:
            raise ValueError(
                f"saved graph does not match the deterministic family state {variant.state}"
            )

    questions = output / "review_packages"
    masked_dir = output / "masked_images"
    questions.mkdir(parents=True, exist_ok=True)
    masked_dir.mkdir(parents=True, exist_ok=True)
    prompt = (
        "A grey mask hides part of this synthetic diagram. Treat the hidden connection as unknown, "
        "not as absent. Based only on the visible evidence, can you establish whether a directed "
        f"process-piping route exists from {family.variants[0].question.arguments['source_id']} "
        f"to {family.variants[0].question.arguments['target_id']}? Answer Yes, No, or "
        "CANNOT DETERMINE. Use CANNOT DETERMINE only when valid completions of the hidden "
        "connection support both answers."
    )
    cases = (
        ("critical_hidden", {"A": True, "C": False}, ("B",)),
        ("irrelevant_shared_off", {"A": False, "C": False}, ("B",)),
        ("irrelevant_alternative_on", {"A": True, "C": True}, ("B",)),
    )
    records: list[dict[str, object]] = []
    for case_id, observed, hidden in cases:
        assessment = assess_family_answerability(family, observed=observed, hidden_variables=hidden)
        completions = assessment.completions
        if not completions:
            raise ValueError(f"case {case_id} has no valid graph completions")
        rendered: list[tuple[bytes, object, Path]] = []
        for completion in completions:
            saved = saved_by_state[completion.state]
            stem = str(saved["stem"])
            graph_path = family_dir / "graphs" / f"{stem}.json"
            png_path = family_dir / "diagrams" / f"{stem}.png"
            svg_path = family_dir / "diagrams" / f"{stem}.svg"
            graph = DiagramGraph.model_validate_json(graph_path.read_bytes())
            if canonical_hash(graph.model_dump(mode="json")) != saved["graph_hash"]:
                raise ValueError(f"saved graph hash mismatch for {stem}")
            image_bytes = png_path.read_bytes()
            with Image.open(png_path) as image:
                width, height = image.size
            view_box = _view_box(svg_path)
            geometry = build_geometry(
                graph,
                svg_width=1800,
                svg_height=1100,
                font_size=18,
                layout_key=graph.layout_key,
            )
            edge_id = _edge_id(graph, hidden[0])
            mask = edge_pixel_mask(
                geometry,
                edge_id,
                view_box,
                image_width=width,
                image_height=height,
                padding_px=12,
            )
            rendered.append((mask_png_region(image_bytes, mask), mask, png_path))

        reference_mask = rendered[0][1]
        if any(mask != reference_mask for _, mask, _ in rendered[1:]):
            raise ValueError(f"case {case_id} has state-dependent mask geometry")
        if any(
            not visible_pixels_equal(rendered[0][0], candidate[0], reference_mask, candidate[1])
            for candidate in rendered[1:]
        ):
            raise ValueError(f"case {case_id} has visible pixel differences outside the mask")
        masked_hashes = [hashlib.sha256(item[0]).hexdigest() for item in rendered]
        if len(set(masked_hashes)) != 1:
            raise ValueError(f"case {case_id} masked completions are not pixel-identical")

        image_name = f"{case_id}.png"
        masked_path = masked_dir / image_name
        masked_path.write_bytes(rendered[0][0])
        package_token = hashlib.sha256(
            f"blind-answerability:{case_id}:{seed}".encode()
        ).hexdigest()[:12]
        package_path = questions / f"review-{package_token}.zip"
        with zipfile.ZipFile(package_path, "w", compression=zipfile.ZIP_DEFLATED) as package:
            for member, contents in (
                ("image.png", rendered[0][0]),
                ("question.txt", prompt.encode("utf-8")),
                (
                    "response.txt",
                    b"Answer: Yes / No / CANNOT DETERMINE\nReadable: yes / no\n"
                    b"Unambiguous: yes / no\nVisible evidence:\nConfidence: high / medium / low\n",
                ),
            ):
                info = zipfile.ZipInfo(member, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                package.writestr(info, contents)

        records.append(
            {
                "case_id": case_id,
                "review_package": package_path.name,
                "masked_image": image_name,
                "prompt": prompt,
                "assessment": assessment.to_dict(),
                "edge_id_masked": _edge_id(
                    DiagramGraph.model_validate_json(
                        (
                            family_dir
                            / "graphs"
                            / f"{saved_by_state[completions[0].state]['stem']}.json"
                        ).read_bytes()
                    ),
                    hidden[0],
                ),
                "pixel_mask": reference_mask.to_dict(),
                "hidden_state_png_sha256": [
                    hashlib.sha256(path.read_bytes()).hexdigest() for _, _, path in rendered
                ],
                "masked_completion_png_sha256": masked_hashes,
                "visible_pixels_equal_outside_mask": True,
                "review_package_members": ["image.png", "question.txt", "response.txt"],
            }
        )

    result = {
        "seed": seed,
        "question": prompt,
        "cases": records,
        "limitations": [
            "Completion space is limited to the declared binary direction intervention family.",
            "Pixel equality is certified only outside the explicit edge mask for these cases.",
            "No reviewer responses or model predictions have been collected.",
        ],
    }
    (output / "answerability_gallery.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    (output / "README.md").write_text(
        "# Masked answerability examples\n\n"
        "Each image hides the same B connection. For every context, the unmasked source PNGs "
        "were masked at the computed route bounds and compared pixel-by-pixel outside the mask. "
        "The visible completions are byte-identical for all three cases. The context determines "
        "whether the correct response is Yes, No, or CANNOT DETERMINE. Review packages contain "
        "only a masked image, the shared question, and response fields. The owner report contains "
        "graph completion certificates. No independent review or model evaluation is included.\n",
        encoding="utf-8",
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=225)
    args = parser.parse_args()
    result = build_gallery(args.family_dir, args.out, seed=args.seed)
    print(f"Built {len(result['cases'])} masked answerability cases at {args.out}")


if __name__ == "__main__":
    main()
