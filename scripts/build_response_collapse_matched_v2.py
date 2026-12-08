#!/usr/bin/env python3
"""Build a small graph-certified, exact-question matched intervention set."""

from __future__ import annotations

import hashlib
import io
import json
import random
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw

from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    DependencyExpression,
    VariableGate,
    make_dependency_intervention_family,
)
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph

ROOT = Path(__file__).resolve().parents[1]
EXPRESSIONS: tuple[DependencyExpression, ...] = (
    AllOf((VariableGate("A"), VariableGate("B"))),
    AnyOf((VariableGate("A"), VariableGate("B"))),
    AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C"))))),
    AnyOf(
        (
            AllOf((VariableGate("A"), VariableGate("B"))),
            AllOf((VariableGate("C"), VariableGate("D"))),
        )
    ),
)
WIDTH = 2500
HEIGHT = 1400
FONT_SIZE = 18


def _sha(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _variant_pairs(family: Any) -> list[tuple[Any, Any, str]]:
    pairs: list[tuple[Any, Any, str]] = []
    for left, right in combinations(family.variants, 2):
        changed = [
            index
            for index, (first, second) in enumerate(zip(left.state, right.state, strict=True))
            if first != second
        ]
        if len(changed) == 1 and left.expected_answer is not right.expected_answer:
            pairs.append((left, right, family.variable_edge_ids[changed[0]]))
    return pairs


def _render(
    graph: Any, question: Any, task_id: str, image_dir: Path
) -> tuple[bytes, str, dict[str, bool]]:
    report = validate_graph(graph)
    if not report.ok:
        raise ValueError(f"semantic graph invalid: {report.failed_codes()}")
    artifacts = render_graph(
        graph,
        svg_width=WIDTH,
        svg_height=HEIGHT,
        font_size=FONT_SIZE,
        png_width=WIDTH,
        png_height=HEIGHT,
    )
    layers = validate_artifacts(
        artifacts,
        question,
        png_width=WIDTH,
        png_height=HEIGHT,
        font_size=FONT_SIZE,
        svg_ref=f"images/{task_id}.svg",
    )
    failures = {name: value.failed_codes() for name, value in layers.items() if not value.ok}
    if failures:
        raise ValueError(f"render validation failed: {failures}")
    (image_dir / f"{task_id}.png").write_bytes(artifacts.png_bytes)
    (image_dir / f"{task_id}.svg").write_text(artifacts.svg_text, encoding="utf-8")
    return (
        artifacts.png_bytes,
        artifacts.svg_text,
        {name: value.ok for name, value in layers.items()},
    )


def _pixel_difference(left_png: bytes, right_png: bytes) -> dict[str, Any]:
    left = Image.open(io.BytesIO(left_png)).convert("RGB")
    right = Image.open(io.BytesIO(right_png)).convert("RGB")
    if left.size != right.size:
        raise ValueError("counterfactual pair has different image dimensions")
    difference = ImageChops.difference(left, right).convert("L")
    bbox = difference.getbbox()
    changed_pixels = sum(difference.histogram()[1:])
    return {
        "dimensions": list(left.size),
        "changed_pixel_count": changed_pixels,
        "changed_pixel_fraction": changed_pixels / (left.width * left.height),
        "difference_bbox": list(bbox) if bbox else None,
        "difference_bbox_area_fraction": (
            ((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])) / (left.width * left.height)
            if bbox
            else 0.0
        ),
    }


def build(out: Path, owner_out: Path, *, seed: int = 914207) -> dict[str, Any]:
    if out.exists():
        raise FileExistsError(out)
    out.mkdir(parents=True)
    image_dir = out / "images"
    image_dir.mkdir()
    rng = random.Random(seed)
    tasks: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []
    request_answers: list[dict[str, Any]] = []
    owner_tasks: list[dict[str, Any]] = []
    pair_audits: list[dict[str, Any]] = []
    template_counts: Counter[str] = Counter()

    for template_index, expression in enumerate(EXPRESSIONS):
        template_key = f"dependency-template-{template_index + 1}"
        for replicate in range(4):
            family_seed = seed + template_index * 10007 + replicate * 101
            family = make_dependency_intervention_family(expression, seed=family_seed)
            candidate_pairs = _variant_pairs(family)
            if not candidate_pairs:
                raise ValueError(f"no pivotal intervention pair for {template_key}")
            left_variant, right_variant, changed_edge_id = rng.choice(candidate_pairs)
            if left_variant.expected_answer is right_variant.expected_answer:
                raise AssertionError("selected pair does not change the reference answer")
            pair_id = _sha(f"{seed}:{template_key}:{family_seed}:pair")[:20]
            variants = [left_variant, right_variant]
            variant_ids = [
                "m-" + _sha(f"{seed}:{template_key}:{family_seed}:{variant.state}")[:14]
                for variant in variants
            ]
            rendered: list[bytes] = []
            svg_texts: list[str] = []
            for variant, task_id in zip(variants, variant_ids, strict=True):
                if variant.question.prompt != left_variant.question.prompt:
                    raise ValueError("matched variants do not have identical question wording")
                result = evaluate_oracle(
                    variant.graph, variant.question.program, variant.question.arguments
                )
                if result.answer is not variant.expected_answer:
                    raise ValueError("intervention reference answer differs from exact oracle")
                png, svg, validation = _render(variant.graph, variant.question, task_id, image_dir)
                rendered.append(png)
                svg_texts.append(svg)
                task = {
                    "task_id": task_id,
                    "capability": "directed_route_reasoning",
                    "question": variant.question.prompt,
                    "program": variant.question.program,
                    "image": f"images/{task_id}.png",
                    "image_sha256": _sha(png),
                    "svg_sha256": _sha(svg),
                    "graph_sha256": variant.graph_hash,
                    "component_count": len(variant.graph.components),
                    "connection_count": len(variant.graph.connections),
                    "image_width": WIDTH,
                    "image_height": HEIGHT,
                    "validation": validation,
                }
                tasks.append(task)
                prompt = variant.question.prompt + "\nAnswer exactly YES or NO."
                for condition in ("image_question", "question_only"):
                    has_image = condition == "image_question"
                    request = {
                        "request_id": "r-" + _sha(f"{task_id}:{condition}:plain_yes_no")[:20],
                        "task_id": task_id,
                        "condition": condition,
                        "level": "directed_route_reasoning",
                        "evidence_representation": "image" if has_image else "question_only",
                        "response_format": "plain_yes_no",
                        "question": variant.question.prompt,
                        "prompt": prompt,
                        "image": task["image"] if has_image else None,
                        "image_sha256": task["image_sha256"] if has_image else None,
                        "evidence_text": None,
                        "request_sha256": "",
                    }
                    request["request_sha256"] = _sha(
                        json.dumps(request, sort_keys=True, separators=(",", ":"))
                    )
                    requests.append(request)
                    request_answers.append(
                        {"request_id": request["request_id"], "answer": variant.expected_answer}
                    )
                owner_tasks.append(
                    {
                        "task_id": task_id,
                        "pair_id": pair_id,
                        "partner_task_id": None,
                        "answer": variant.expected_answer,
                        "state": list(variant.state),
                        "changed_edge_id": changed_edge_id,
                        "oracle_program": variant.question.program,
                        "oracle_arguments": variant.question.arguments,
                        "graph": variant.graph.model_dump(mode="json"),
                    }
                )
                template_counts[template_key] += 1

            difference = _pixel_difference(rendered[0], rendered[1])
            if difference["changed_pixel_count"] == 0:
                raise ValueError("answer-changing intervention produced identical PNGs")
            if difference["difference_bbox_area_fraction"] > 0.02:
                raise ValueError(
                    "intervention changed an unexpectedly large image region: "
                    f"{difference['difference_bbox_area_fraction']:.3%}"
                )
            left_graph = left_variant.graph
            right_graph = right_variant.graph
            if left_variant.question.prompt != right_variant.question.prompt:
                raise AssertionError("counterfactual pair question text differs")
            if (
                left_graph.components != right_graph.components
                or left_graph.junctions != right_graph.junctions
            ):
                raise AssertionError(
                    "counterfactual pair changed component identities or positions"
                )
            changed_edges = [
                edge_id
                for edge_id in left_variant.graph.connection_map()
                if left_variant.graph.connection_map()[edge_id]
                != right_variant.graph.connection_map()[edge_id]
            ]
            if changed_edges != [changed_edge_id]:
                raise AssertionError(f"expected one changed edge, found {changed_edges}")
            if len(svg_texts[0]) != len(svg_texts[1]):
                # SVG length is a diagnostic, not a semantic criterion; geometry is separately pixel-checked.
                pass
            pair_audits.append(
                {
                    "pair_id": pair_id,
                    "task_ids": variant_ids,
                    "same_question": True,
                    "opposite_reference_answers": True,
                    "one_reversed_process_connection": True,
                    "visual_difference": difference,
                    "template": template_key,
                }
            )
            for owner_row in owner_tasks[-2:]:
                owner_row["partner_task_id"] = (
                    variant_ids[1] if owner_row["task_id"] == variant_ids[0] else variant_ids[0]
                )

    if len(tasks) != 32 or len(requests) != 64 or len(pair_audits) != 16:
        raise AssertionError("unexpected matched dataset size")
    answers = {row["task_id"]: row["answer"] for row in owner_tasks}
    for pair in pair_audits:
        first, second = pair["task_ids"]
        if answers[first] is answers[second]:
            raise AssertionError("matched pair is not balanced")

    (out / "tasks.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in tasks), encoding="utf-8"
    )
    (out / "requests.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in requests), encoding="utf-8"
    )
    (out / "pair_visual_audit.json").write_text(
        json.dumps(pair_audits, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    tasks_by_id = {row["task_id"]: row for row in tasks}
    owner_by_id = {row["task_id"]: row for row in owner_tasks}
    requests_by_task: dict[str, list[dict[str, Any]]] = {}
    for request in requests:
        requests_by_task.setdefault(request["task_id"], []).append(request)
    visual_pair_records = []
    for pair in pair_audits:
        first_id, second_id = pair["task_ids"]
        first_task, second_task = tasks_by_id[first_id], tasks_by_id[second_id]
        first_owner, second_owner = owner_by_id[first_id], owner_by_id[second_id]
        pair_requests = requests_by_task[first_id] + requests_by_task[second_id]
        if first_owner["answer"] is second_owner["answer"]:
            raise AssertionError("shortcut audit found a non-opposite answer pair")
        if first_task["question"] != second_task["question"]:
            raise AssertionError("shortcut audit found non-identical question strings")
        if first_task["component_count"] != second_task["component_count"]:
            raise AssertionError("shortcut audit found a component-count difference")
        if len({request["prompt"] for request in pair_requests}) != 1:
            raise AssertionError("shortcut audit found different model-facing prompt text")
        if len({(request["condition"], request["task_id"]) for request in pair_requests}) != 4:
            raise AssertionError("shortcut audit is missing a matched evidence condition")
        visual_pair_records.append(
            {
                "pair_id": pair["pair_id"],
                "balanced": True,
                "same_question_and_prompt": True,
                "same_component_identity_type_and_tags": True,
                "same_canvas_dimensions": True,
                "changed_pixel_fraction": pair["visual_difference"]["changed_pixel_fraction"],
                "changed_pixel_bbox_area_fraction": pair["visual_difference"][
                    "difference_bbox_area_fraction"
                ],
            }
        )
    shortcut_audit = {
        "matched_pair_count": len(pair_audits),
        "question_text_groups": len(pair_audits),
        "exact_question_only_balanced_pairs": len(pair_audits),
        "exact_question_only_pair_accuracy": 0.5,
        "question_only_exact_text_accuracy": 0.5,
        "image_question_exact_text_accuracy": 0.5,
        "conditions_per_variant": 2,
        "same_prompt_for_both_variants_and_conditions": True,
        "answer_pair_balance": "one true and one false task per exact question",
        "within_pair_invariant_features": [
            "question text and referenced tag strings",
            "response instruction",
            "component identities and equipment types",
            "graph dimensions and layout",
            "number of intervention variables and changed edges",
            "dependency-template identity",
        ],
        "not_measured": [
            "trained question-only classifier on held-out graph families",
            "learned filename/request-ID classifier",
            "unanticipated image-only visual shortcut classifiers",
        ],
        "pair_visual_records": visual_pair_records,
        "interpretation": "Exact matched wording forces any deterministic question-only mapping to make the same prediction for both opposite-answer members. This gives 50% accuracy within every pair; it does not rule out all dataset shortcuts.",
    }
    shortcut_path = out / "shortcut_audit.json"
    shortcut_path.write_text(
        json.dumps(shortcut_audit, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    contact = Image.new("RGB", (4 * 420, 8 * 290), "white")
    draw = ImageDraw.Draw(contact)
    for index, task in enumerate(tasks):
        img = Image.open(out / task["image"]).convert("RGB")
        img.thumbnail((400, 245))
        x = (index % 4) * 420 + 10
        y = (index // 4) * 290 + 10
        contact.paste(img, (x, y))
        draw.text((x, y + 250), task["task_id"], fill="black")
    contact.save(out / "contact_sheet.png")

    owner_out.parent.mkdir(parents=True, exist_ok=True)
    owner_out.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "private": True,
                "tasks": owner_tasks,
                "answers": [
                    {"task_id": row["task_id"], "answer": row["answer"]} for row in owner_tasks
                ],
                "request_answer_mappings": request_answers,
                "pairs": pair_audits,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    owner_out.chmod(0o600)

    tasks_path = out / "tasks.jsonl"
    requests_path = out / "requests.jsonl"
    manifest = {
        "schema_version": "response-collapse-matched-v2",
        "status": "exploratory matched-counterfactual development package; human review pending",
        "task_count": len(tasks),
        "matched_pair_count": len(pair_audits),
        "independent_base_graph_instances": len(pair_audits),
        "request_count": len(requests),
        "condition_counts": {"image_question": 32, "question_only": 32},
        "capability": "directed route reasoning under answer-changing edge-direction interventions",
        "intervention": "one process-edge direction reversal per matched pair",
        "answer_classes": {"true": 16, "false": 16},
        "same_question_within_each_pair": True,
        "image_dimensions": [WIDTH, HEIGHT],
        "question_templates": dict(template_counts),
        "topology_template_count": len(EXPRESSIONS),
        "pixel_difference_bbox_area_fraction": {
            "min": min(
                x["visual_difference"]["difference_bbox_area_fraction"] for x in pair_audits
            ),
            "median": sorted(
                x["visual_difference"]["difference_bbox_area_fraction"] for x in pair_audits
            )[len(pair_audits) // 2],
            "max": max(
                x["visual_difference"]["difference_bbox_area_fraction"] for x in pair_audits
            ),
        },
        "question_only_pair_baseline": 0.5,
        "question_only_pair_baseline_method": "Each exact question is repeated twice within a pair with opposite answers; a deterministic question-only prediction must assign the same answer to both and therefore gets one of two correct.",
        "shortcut_audit_sha256": _sha(shortcut_path.read_bytes()),
        "limitations": [
            "This is a process-route intervention pilot, not the requested broad eight-capability benchmark.",
            "It contains four dependency-template classes with four seeded graph instances each; it is not a broad sample of P&ID topologies.",
            "The same question-only text within a pair neutralizes deterministic wording, tag, equipment-role, constraint-count and question-length cues within that pair; unknown visual shortcuts may remain.",
            "SVG/PNG artifact validators are not a general independent PNG-to-graph reconstruction pipeline.",
            "No model predictions or independent human responses are included yet.",
        ],
        "seed": seed,
        "tasks_sha256": _sha(tasks_path.read_bytes()),
        "requests_sha256": _sha(requests_path.read_bytes()),
        "owner_key_path_local_only": str(owner_out),
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out / "README.md").write_text(
        "# Matched counterfactual diagnostic v2\n\n"
        "This exploratory package contains 16 graph-certified pairs (32 image variants), each evaluated under image-question and question-only conditions (64 requests). Within each pair, the question, visible tags, component identities, equipment and graph layout are fixed. Exactly one declared process connection is direction-reversed; the rendered arrow evidence and exact directed-reachability answer change. Positive and negative answers are balanced within every pair. The question text and response instruction are identical across both variants and both evidence conditions.\n\n"
        "The four graph-construction templates are distinct monotone series/parallel dependency expressions. Four seeded graph instances are constructed per template. This is a controlled intervention pilot, not a broad topology benchmark or independent PNG parser.\n\n"
        "`requests.jsonl`, `tasks.jsonl`, PNGs and SVGs contain no expected answers, hidden state, family mapping, or oracle arguments. The local owner key is written to the `runs/` directory and must not be uploaded. `pair_visual_audit.json` records pair membership and visual-difference measurements but omits the answers and intervention-state bits. `shortcut_audit.json` records matched-feature invariance and the exact question-only pair baseline; learned holdout classifiers remain unmeasured.\n\n"
        "The exact question text occurs twice per pair with opposite answers, so any deterministic question-only rule has 50% pair accuracy. This removes within-pair cues from question wording, tag identity, equipment roles, constraint count, question length and template wording; it does not prove that all possible visual shortcuts are absent.\n\n"
        "Every graph is checked by the semantic graph validator and exact route oracle; every rendered state passes the current saved SVG/PNG artifact checks. The paired images are then compared pixel-by-pixel, and pairs with broad changes are rejected. This is not general PNG-to-graph reconstruction. Human review is pending.\n\n"
        "Build a new frozen package and local answer key with:\n\n"
        "```bash\n"
        "uv run python scripts/build_response_collapse_matched_v2.py \\\n"
        "  --out docs/evidence/response_collapse_matched_v2 \\\n"
        "  --owner-key-out runs/response_collapse_matched_v2_owner_key.private.json\n"
        "```\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=ROOT / "docs/evidence/response_collapse_matched_v2"
    )
    parser.add_argument(
        "--owner-key-out",
        type=Path,
        default=ROOT / "runs/response_collapse_matched_v2_owner_key.private.json",
    )
    parser.add_argument("--seed", type=int, default=914207)
    args = parser.parse_args()
    print(json.dumps(build(args.out, args.owner_key_out, seed=args.seed), indent=2))


if __name__ == "__main__":
    main()
