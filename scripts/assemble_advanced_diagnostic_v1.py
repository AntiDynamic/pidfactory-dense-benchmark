#!/usr/bin/env python3
"""Assemble a revalidated, answer-free advanced diagnostic candidate package."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from pidfactory.diversity import topology_classes
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.schema import DiagramGraph
from pidfactory.oracle import AnswerType, QuestionSpec
from pidfactory.oracle_registry import evaluate_oracle, oracle_family
from pidfactory.validate import validate_graph
from pidfactory.visual_reconstruction import audit_svg_typed_graph

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs/evidence/advanced_diagnostic_v1"
DEFAULT_OWNER = ROOT / "runs/advanced_diagnostic_v1_owner_key.private.json"

MATCHED_ROOT = ROOT / "docs/evidence/response_collapse_matched_v2"
MATCHED_KEY = ROOT / "runs/response_collapse_matched_v2_owner_key.private.json"
SIGNAL_ROOT = ROOT / "docs/evidence/instrument_signal_families_v4"
PILOT_ROOT = ROOT / "docs/evidence/research_v4_capability_pilot_20261203"
WITNESS_ROOT = ROOT / "docs/evidence/witness_first_rendered_replay_v4"
MASKED_ROOT = ROOT / "docs/evidence/diagnostic_v3_2026-12-01/masked_answerability_v1"


@dataclass
class Candidate:
    source_id: str
    source_group: str
    capability: str
    prompt: str
    answer: bool | int | str | None
    answer_type: str
    image_path: Path
    graph: DiagramGraph | None
    graph_valid: bool | None
    oracle_valid: bool | None
    source_validation: dict[str, Any]
    source_refs: dict[str, str]
    pair_id: str | None = None
    topology_key: str | None = None
    masked_proof: dict[str, Any] | None = None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _check_graph_oracle(
    graph: DiagramGraph,
    *,
    program: str,
    arguments: dict[str, Any],
    expected: bool | int | str,
) -> tuple[bool, bool]:
    graph_report = validate_graph(graph)
    family = oracle_family(program)
    _require(family is not None, f"unregistered oracle program: {program}")
    assert family is not None
    result = evaluate_oracle(graph, program, arguments)
    return graph_report.ok, result.answer == expected


def _make_question(
    graph: DiagramGraph,
    prompt: str,
    answer: bool | int | str,
    program: str,
    arguments: dict[str, Any],
) -> QuestionSpec:
    family = oracle_family(program)
    _require(family is not None, f"unregistered oracle program: {program}")
    assert family is not None
    result = evaluate_oracle(graph, program, arguments)
    _require(result.answer == answer, f"oracle answer mismatch for {graph.id}: {program}")
    answer_type = (
        AnswerType.BOOLEAN
        if isinstance(answer, bool)
        else AnswerType.INTEGER
        if isinstance(answer, int)
        else AnswerType.TAG
    )
    ids = tuple(
        sorted(
            {
                value
                for value in arguments.values()
                if isinstance(value, str) and value in graph.component_map()
            }
            | {
                value
                for key, values in arguments.items()
                if key in {"required_ids", "excluded_ids"} and isinstance(values, list)
                for value in values
                if isinstance(value, str) and value in graph.component_map()
            }
        )
    )
    return QuestionSpec(
        family=family,
        prompt=prompt,
        answer=answer,
        answer_type=answer_type,
        accepted_answers=(answer,),
        solution="Recomputed from the saved semantic graph during suite assembly.",
        program=program,
        arguments=arguments,
        component_ids=ids,
    )


def _add_candidate(
    candidates: list[Candidate],
    *,
    source_id: str,
    source_group: str,
    capability: str,
    prompt: str,
    answer: bool | int | str | None,
    answer_type: str,
    image_path: Path,
    graph: DiagramGraph | None,
    graph_valid: bool | None,
    oracle_valid: bool | None,
    source_validation: dict[str, Any],
    source_refs: dict[str, str],
    pair_id: str | None = None,
    masked_proof: dict[str, Any] | None = None,
) -> None:
    _require(image_path.is_file(), f"missing source PNG: {image_path}")
    image_data = image_path.read_bytes()
    with Image.open(image_path) as image:
        image.verify()
        width, height = image.size
    _require(width > 0 and height > 0, f"invalid PNG dimensions: {image_path}")
    refs = dict(source_refs)
    refs["source_png_sha256"] = _sha(image_data)
    refs["source_dimensions"] = f"{width}x{height}"
    candidates.append(
        Candidate(
            source_id=source_id,
            source_group=source_group,
            capability=capability,
            prompt=prompt,
            answer=answer,
            answer_type=answer_type,
            image_path=image_path,
            graph=graph,
            graph_valid=graph_valid,
            oracle_valid=oracle_valid,
            source_validation=source_validation,
            source_refs=refs,
            pair_id=pair_id,
            topology_key=semantic_graph_hash(graph) if graph is not None else None,
            masked_proof=masked_proof,
        )
    )


def _load_direction_pairs(candidates: list[Candidate]) -> None:
    rows = [json.loads(line) for line in (MATCHED_ROOT / "tasks.jsonl").read_text().splitlines()]
    key = _json(MATCHED_KEY)
    owner_tasks = {item["task_id"]: item for item in key["tasks"]}
    prompt_by_pair: dict[str, set[str]] = defaultdict(set)
    answers_by_pair: dict[str, set[bool]] = defaultdict(set)
    for row in rows:
        owner = owner_tasks[row["task_id"]]
        graph = DiagramGraph.model_validate(owner["graph"])
        image_path = MATCHED_ROOT / row["image"]
        svg_path = image_path.with_suffix(".svg")
        image_sha = _sha(image_path.read_bytes())
        svg_sha = _sha(svg_path.read_bytes())
        _require(image_sha == row["image_sha256"], f"matched image hash changed: {row['task_id']}")
        _require(svg_sha == row["svg_sha256"], f"matched SVG hash changed: {row['task_id']}")
        graph_ok, oracle_ok = _check_graph_oracle(
            graph,
            program=owner["oracle_program"],
            arguments=owner["oracle_arguments"],
            expected=owner["answer"],
        )
        _require(
            graph_ok and oracle_ok, f"matched graph/oracle validation failed: {row['task_id']}"
        )
        family = oracle_family(owner["oracle_program"])
        _require(family is not None, "missing reachable_process family")
        question = _make_question(
            graph,
            row["question"],
            owner["answer"],
            owner["oracle_program"],
            owner["oracle_arguments"],
        )
        _require(question.answer_type is AnswerType.BOOLEAN, "direction pair must be Boolean")
        pair_id = str(owner["pair_id"])
        prompt = f"{question.prompt}\nAnswer exactly YES or NO."
        prompt_by_pair[pair_id].add(prompt)
        answers_by_pair[pair_id].add(bool(owner["answer"]))
        _add_candidate(
            candidates,
            source_id=row["task_id"],
            source_group=f"direction:{pair_id}",
            capability="direction_intervention",
            prompt=prompt,
            answer=bool(owner["answer"]),
            answer_type="boolean",
            image_path=image_path,
            graph=graph,
            graph_valid=graph_ok,
            oracle_valid=oracle_ok,
            source_validation={
                "historical_saved_artifact_gates": row["validation"],
                "current_graph_validation": graph_ok,
                "current_oracle_recomputed": oracle_ok,
                "source_image_and_svg_hashes_match": True,
            },
            source_refs={
                "source_package": "response_collapse_matched_v2",
                "source_task_id": row["task_id"],
                "source_graph_sha256": row["graph_sha256"],
                "source_svg_sha256": svg_sha,
            },
            pair_id=pair_id,
        )
    for pair_id in sorted(prompt_by_pair):
        _require(len(prompt_by_pair[pair_id]) == 1, f"direction pair wording differs: {pair_id}")
        _require(
            answers_by_pair[pair_id] == {False, True}, f"direction pair is not pivotal: {pair_id}"
        )


def _load_signal_families(candidates: list[Candidate]) -> None:
    manifest = _json(SIGNAL_ROOT / "manifest.json")
    for family_index, family in enumerate(manifest["families"], start=1):
        family_id = str(family_index)
        prompt = str(family["family_question"])
        answers: set[str] = set()
        for state in family["states"]:
            position = str(state["position"])
            stem = f"family-{family_index:02d}-{position}"
            graph = DiagramGraph.model_validate_json(
                (SIGNAL_ROOT / f"{stem}.graph.json").read_bytes()
            )
            question_data = _json(SIGNAL_ROOT / f"{stem}.question.json")
            question = QuestionSpec.model_validate(question_data)
            graph_ok, oracle_ok = _check_graph_oracle(
                graph,
                program=question.program,
                arguments=question.arguments,
                expected=question.answer,
            )
            _require(graph_ok and oracle_ok, f"signal family graph/oracle failed: {stem}")
            _require(str(question.prompt) == prompt, f"signal family wording differs: {stem}")
            svg_path = SIGNAL_ROOT / f"{stem}.svg"
            typed_reconstruction, typed_match = audit_svg_typed_graph(
                graph, svg_path.read_text(encoding="utf-8")
            )
            _require(typed_reconstruction.complete and typed_match, f"signal SVG invalid: {stem}")
            png_path = SIGNAL_ROOT / f"{stem}.png"
            answers.add(str(question.answer))
            _add_candidate(
                candidates,
                source_id=stem,
                source_group=f"signal:{family_id}",
                capability="route_selected_instrumentation",
                prompt=f"{prompt}\nReturn exactly the control-valve tag.",
                answer=str(question.answer),
                answer_type="tag",
                image_path=png_path,
                graph=graph,
                graph_valid=graph_ok,
                oracle_valid=oracle_ok,
                source_validation={
                    "historical_saved_artifact_gates": state["validation_gates"],
                    "current_graph_validation": graph_ok,
                    "current_oracle_recomputed": oracle_ok,
                    "typed_svg_relationships_reconstructed": typed_match,
                },
                source_refs={
                    "source_package": "instrument_signal_families_v4",
                    "source_family_id": family_id,
                    "source_state": position,
                    "source_svg_sha256": _sha(svg_path.read_bytes()),
                },
                pair_id=f"signal-{family_id}",
            )
        _require(len(answers) >= 2, f"signal family has no answer-changing state: {family_id}")


def _load_capability_pilot(candidates: list[Candidate]) -> None:
    for row in map(
        json.loads,
        (PILOT_ROOT / "tasks.jsonl").read_text(encoding="utf-8").splitlines(),
    ):
        diagram_id = str(row["diagram_id"])
        graph = DiagramGraph.model_validate_json(
            (PILOT_ROOT / "graphs" / f"{diagram_id}.json").read_bytes()
        )
        spec_data = row["oracle"]
        program = str(spec_data["program"])
        answer = row["answer"]
        graph_ok, oracle_ok = _check_graph_oracle(
            graph,
            program=program,
            arguments=spec_data["arguments"],
            expected=answer,
        )
        _require(graph_ok and oracle_ok, f"capability pilot graph/oracle failed: {row['task_id']}")
        image_path = PILOT_ROOT / row["image_ref"]
        svg_path = image_path.with_suffix(".svg")
        svg_audit, svg_match = audit_svg_typed_graph(graph, svg_path.read_text(encoding="utf-8"))
        family = oracle_family(program)
        _require(family is not None, f"unregistered pilot program: {program}")
        answer_type = str(row["answer_type"])
        instruction = {
            "boolean": "Answer exactly YES or NO.",
            "integer": "Return one integer only.",
            "tag": "Return exactly the equipment tag.",
            "tag_sequence": "Return the ordered equipment tags separated by ' > '.",
        }.get(answer_type, "Return the answer in the requested form.")
        _add_candidate(
            candidates,
            source_id=str(row["task_id"]),
            source_group=f"pilot:{diagram_id}",
            capability=str(row["primary_capability_id"]),
            prompt=f"{row['question']}\n{instruction}",
            answer=answer,
            answer_type=answer_type,
            image_path=image_path,
            graph=graph,
            graph_valid=graph_ok,
            oracle_valid=oracle_ok,
            source_validation={
                "historical_saved_artifact_gates": row["validation"],
                "current_graph_validation": graph_ok,
                "current_oracle_recomputed": oracle_ok,
                "typed_svg_complete": svg_audit.complete,
                "typed_svg_exact_match": svg_match,
            },
            source_refs={
                "source_package": "research_v4_capability_pilot_20261203",
                "source_task_id": row["task_id"],
                "source_svg_sha256": _sha(svg_path.read_bytes()),
            },
            pair_id=(
                str(row["pair_id"])
                if row.get("pair_id") and row.get("pair_type") == "layout_invariant"
                else None
            ),
        )


def _load_witness_questions(candidates: list[Candidate]) -> None:
    graph = DiagramGraph.model_validate_json((WITNESS_ROOT / "graphs/network-01.json").read_bytes())
    image_path = WITNESS_ROOT / "diagrams/network-01.png"
    svg_path = WITNESS_ROOT / "diagrams/network-01.svg"
    for question_path in sorted((WITNESS_ROOT / "questions").glob("*.json")):
        data = _json(question_path)
        question = QuestionSpec.model_validate(data)
        graph_ok, oracle_ok = _check_graph_oracle(
            graph,
            program=question.program,
            arguments=question.arguments,
            expected=question.answer,
        )
        _require(graph_ok and oracle_ok, f"witness graph/oracle failed: {question_path.name}")
        svg_audit, svg_match = audit_svg_typed_graph(graph, svg_path.read_text(encoding="utf-8"))
        instruction = (
            "Answer exactly YES or NO."
            if question.answer_type is AnswerType.BOOLEAN
            else "Return one integer only."
            if question.answer_type is AnswerType.INTEGER
            else "Return the answer in the requested form."
        )
        _add_candidate(
            candidates,
            source_id=question_path.stem,
            source_group="witness-network-01",
            capability="multi_constraint_route_reasoning",
            prompt=f"{question.prompt}\n{instruction}",
            answer=question.answer,
            answer_type=question.answer_type.value,
            image_path=image_path,
            graph=graph,
            graph_valid=graph_ok,
            oracle_valid=oracle_ok,
            source_validation={
                "current_graph_validation": graph_ok,
                "current_oracle_recomputed": oracle_ok,
                "typed_svg_complete": svg_audit.complete,
                "typed_svg_exact_match": svg_match,
            },
            source_refs={
                "source_package": "witness_first_rendered_replay_v4",
                "source_question": question_path.name,
                "source_svg_sha256": _sha(svg_path.read_bytes()),
            },
        )


def _load_masked_answerability(candidates: list[Candidate]) -> None:
    gallery = _json(MASKED_ROOT / "answerability_gallery.json")
    for case in gallery["cases"]:
        image_path = MASKED_ROOT / "masked_images" / case["masked_image"]
        assessment = case["assessment"]
        completion_answers = {item["answer"] for item in assessment["completions"]}
        expected = assessment["answer"]
        _require(
            (expected is None and len(completion_answers) > 1)
            or (expected is not None and completion_answers == {expected}),
            f"answerability certificate is inconsistent: {case['case_id']}",
        )
        completion_hashes = case["masked_completion_png_sha256"]
        image_sha = _sha(image_path.read_bytes())
        _require(
            len(set(completion_hashes)) == 1 and image_sha == completion_hashes[0],
            f"masked state pixels disagree with the certified visible image: {case['case_id']}",
        )
        _add_candidate(
            candidates,
            source_id=case["case_id"],
            source_group="masked-answerability-seed-225",
            capability="certified_evidence_sufficiency",
            prompt=gallery["question"],
            answer=("CANNOT DETERMINE" if expected is None else expected),
            answer_type="determination",
            image_path=image_path,
            graph=None,
            graph_valid=None,
            oracle_valid=None,
            source_validation={
                "completion_certificate_consistent": True,
                "visible_pixels_equal_across_completions": case[
                    "visible_pixels_equal_outside_mask"
                ],
                "masked_image_hash_matches_completion": True,
            },
            source_refs={
                "source_package": "masked_answerability_v1",
                "source_case_id": case["case_id"],
                "source_masked_image_sha256": image_sha,
            },
            pair_id="masked-answerability-seed-225",
            masked_proof={
                "status": assessment["status"],
                "completion_count": assessment["completion_count"],
                "completion_answers": sorted(completion_answers),
                "proof_method": assessment["proof_method"],
            },
        )


def _assign_groups_and_splits(
    candidates: list[Candidate], seed: int
) -> tuple[dict[int, str], dict[int, str]]:
    graph_indices = [index for index, item in enumerate(candidates) if item.graph is not None]
    graph_list = [candidates[index].graph for index in graph_indices]
    classes = topology_classes([graph for graph in graph_list if graph is not None])
    topology_by_index: dict[int, str] = {}
    for class_index, members in enumerate(classes, start=1):
        for graph_position in members:
            topology_by_index[graph_indices[graph_position]] = f"typed-topology-{class_index:03d}"
    parent = list(range(len(candidates)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    by_source_group: dict[str, int] = {}
    for index, item in enumerate(candidates):
        if item.source_group in by_source_group:
            union(index, by_source_group[item.source_group])
        else:
            by_source_group[item.source_group] = index
        if item.pair_id:
            pair_key = f"pair:{item.pair_id}"
            if pair_key in by_source_group:
                union(index, by_source_group[pair_key])
            else:
                by_source_group[pair_key] = index
    for members in classes:
        member_indices = [graph_indices[position] for position in members]
        for index in member_indices[1:]:
            union(member_indices[0], index)

    clusters: dict[int, list[int]] = defaultdict(list)
    for index in range(len(candidates)):
        clusters[find(index)].append(index)

    def cluster_key(members: list[int]) -> str:
        return hashlib.sha256(
            f"advanced-diagnostic-v1:{seed}:".encode()
            + "|".join(sorted(candidates[index].source_id for index in members)).encode()
        ).hexdigest()

    ranked = sorted(clusters.values(), key=cluster_key)
    capability_clusters: dict[str, list[list[int]]] = defaultdict(list)
    capability_counts: Counter[str] = Counter()
    for members in ranked:
        present = {candidates[index].capability for index in members}
        for capability in present:
            capability_clusters[capability].append(members)
        for index in members:
            capability_counts[candidates[index].capability] += 1

    # Stratify by capability while keeping each connected group intact. A
    # capability represented by one indivisible group stays development-only
    # and is reported as such rather than split across related variants.
    selected_holdout_roots: set[int] = set()
    for capability in sorted(capability_clusters):
        options = capability_clusters[capability]
        if len(options) < 2:
            continue
        target = max(1, round(capability_counts[capability] * 0.2))
        selected_count = sum(
            1
            for members in ranked
            if find(members[0]) in selected_holdout_roots
            for index in members
            if candidates[index].capability == capability
        )
        options = sorted(options, key=lambda members: (len(members), cluster_key(members)))
        for members in options:
            root = find(members[0])
            if root in selected_holdout_roots or selected_count >= target:
                continue
            selected_holdout_roots.add(root)
            selected_count += sum(candidates[index].capability == capability for index in members)
    splits: dict[int, str] = {}
    for members in ranked:
        split = "holdout" if find(members[0]) in selected_holdout_roots else "development"
        for index in members:
            splits[index] = split
    return splits, topology_by_index


def _response_contract(answer_type: str) -> tuple[str, str]:
    if answer_type == "boolean":
        return "plain_yes_no", "Answer exactly YES or NO."
    if answer_type == "integer":
        return "integer", "Return one integer only."
    if answer_type == "tag":
        return "exact_tag", "Return exactly the equipment tag."
    if answer_type == "tag_sequence":
        return "ordered_tag_sequence", "Return the ordered equipment tags separated by ' > '."
    if answer_type == "determination":
        return "yes_no_cannot_determine", "Answer exactly YES, NO, or CANNOT DETERMINE."
    raise ValueError(f"unsupported suite answer type: {answer_type}")


def assemble(
    output: Path = DEFAULT_OUT, owner_key_out: Path = DEFAULT_OWNER, seed: int = 34019
) -> dict[str, Any]:
    if output.exists():
        raise FileExistsError(f"refusing to overwrite advanced-suite evidence: {output}")
    if owner_key_out.exists():
        raise FileExistsError(f"refusing to overwrite private key: {owner_key_out}")
    candidates: list[Candidate] = []
    _load_direction_pairs(candidates)
    _load_signal_families(candidates)
    _load_capability_pilot(candidates)
    _load_witness_questions(candidates)
    _load_masked_answerability(candidates)
    _require(len(candidates) == 63, f"expected 63 curated records, got {len(candidates)}")

    split_by_index, topology_by_index = _assign_groups_and_splits(candidates, seed)
    output.mkdir(parents=True, exist_ok=False)
    image_dir = output / "images"
    image_dir.mkdir()
    requests: list[dict[str, Any]] = []
    owner_records: list[dict[str, Any]] = []
    public_groups: dict[str, Counter[str]] = defaultdict(Counter)
    order = list(range(len(candidates)))
    random.Random(seed).shuffle(order)
    for index in order:
        item = candidates[index]
        request_token = hashlib.sha256(
            f"advanced-diagnostic-request-v1:{seed}:{item.source_group}:{item.source_id}".encode()
        ).hexdigest()[:20]
        request_id = f"r-{request_token}"
        task_id = f"t-{request_token}"
        image_name = f"{task_id}.png"
        image_data = item.image_path.read_bytes()
        (image_dir / image_name).write_bytes(image_data)
        response_format, instruction = _response_contract(item.answer_type)
        prompt = item.prompt
        if instruction not in prompt:
            prompt = f"{prompt}\n{instruction}"
        split = split_by_index[index]
        request = {
            "request_id": request_id,
            "task_id": task_id,
            "condition": "image_question",
            "prompt": prompt,
            "response_format": response_format,
            "image": f"images/{image_name}",
            "image_sha256": _sha(image_data),
            "split": split,
        }
        request["request_sha256"] = _sha(
            json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
        )
        requests.append(request)
        group_token = hashlib.sha256(item.source_group.encode()).hexdigest()[:16]
        owner_records.append(
            {
                "request_id": request_id,
                "task_id": task_id,
                "answer": item.answer,
                "answer_type": item.answer_type,
                "capability": item.capability,
                "split": split,
                "family_group": group_token,
                "source_group": item.source_group,
                "source_id": item.source_id,
                "source_refs": item.source_refs,
                "source_validation": item.source_validation,
                "graph_valid": item.graph_valid,
                "oracle_valid": item.oracle_valid,
                "graph_hash": semantic_graph_hash(item.graph) if item.graph is not None else None,
                "topology_key": item.topology_key,
                "typed_topology_class": topology_by_index.get(index),
                "masked_proof": item.masked_proof,
            }
        )
        public_groups[item.capability][split] += 1

    request_path = output / "requests.jsonl"
    request_path.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in requests),
        encoding="utf-8",
    )
    source_commits = {
        "foundational_dataset": "e9c6c8f7616a4e9d6d5a4243b9d0a3613acf9a20",
        "signal_family_v4_source": "cfe2b085bb9ce1487e773fe9a76b4113687846fe",
        "other_archives": "source commits recorded in their manifests and historical Git",
    }
    topology_splits: dict[str, set[str]] = defaultdict(set)
    for index, topology_class in topology_by_index.items():
        topology_splits[topology_class].add(split_by_index[index])
    _require(
        all(len(splits) == 1 for splits in topology_splits.values()),
        "typed-isomorphic records leaked across the advanced-suite split",
    )
    validation_counts = {
        "graph_backed_records": sum(item.graph is not None for item in candidates),
        "current_graph_valid_records": sum(item.graph_valid is True for item in candidates),
        "current_oracle_recomputed_records": sum(item.oracle_valid is True for item in candidates),
        "masked_certificate_records": sum(item.masked_proof is not None for item in candidates),
        "typed_svg_checked_records": sum(
            "typed_svg_exact_match" in item.source_validation
            or "typed_svg_relationships_reconstructed" in item.source_validation
            for item in candidates
        ),
        "typed_svg_exact_match_records": sum(
            item.source_validation.get("typed_svg_exact_match") is True
            or item.source_validation.get("typed_svg_relationships_reconstructed") is True
            for item in candidates
        ),
        "typed_topology_classes_graph_backed": len(topology_splits),
        "typed_topology_classes_shared_across_splits": sum(
            len(splits) > 1 for splits in topology_splits.values()
        ),
    }
    manifest = {
        "schema_version": "advanced-diagnostic-candidate-v1",
        "status": "assembled development candidate; not model-evaluated or human-reviewed",
        "seed": seed,
        "task_count": len(requests),
        "image_condition_requests": len(requests),
        "response_formats": dict(Counter(row["response_format"] for row in requests)),
        "split_counts": dict(Counter(row["split"] for row in requests)),
        "typed_topology_classes_by_split": {
            split: sum(split in splits for splits in topology_splits.values())
            for split in ("development", "holdout")
        },
        "validation_counts": validation_counts,
        "capability_counts_by_split": {
            capability: dict(counts) for capability, counts in sorted(public_groups.items())
        },
        "source_packages": [
            "response_collapse_matched_v2",
            "instrument_signal_families_v4",
            "research_v4_capability_pilot_20261203",
            "witness_first_rendered_replay_v4",
            "masked_answerability_v1",
        ],
        "source_commits": source_commits,
        "assembler_script_sha256": _sha(Path(__file__).read_bytes()),
        "source_manifest_sha256": {
            "response_collapse_matched_v2": _sha((MATCHED_ROOT / "manifest.json").read_bytes()),
            "instrument_signal_families_v4": _sha((SIGNAL_ROOT / "manifest.json").read_bytes()),
            "research_v4_capability_pilot_20261203": _sha(
                (PILOT_ROOT / "manifest.json").read_bytes()
            ),
            "witness_first_rendered_replay_v4": _sha((WITNESS_ROOT / "manifest.json").read_bytes()),
            "masked_answerability_v1": _sha(
                (MASKED_ROOT / "answerability_gallery.json").read_bytes()
            ),
        },
        "validation_policy": {
            "graphs": "current graph validator and oracle recomputation for graph-backed sources",
            "saved_assets": "source-declared PNG/SVG hashes checked where supplied; PNG decode checked for all copied images",
            "typed_svg": "exact reconstruction is recorded per task; incomplete cases remain explicitly unsupported",
            "answerability": "finite completion certificate and identical masked-image hashes checked",
            "split": "related source intervention groups and typed-isomorphic graph classes are kept in one split",
        },
        "limitations": [
            "Suite is assembled from distinct archived experiments with different original protocols.",
            "Matched direction source graphs were available only in the private owner key; this candidate keeps that key private.",
            "Masked answerability records have no graph object in the public archive; their finite completion and pixel certificates are retained privately.",
            "No model predictions or independent reviewer responses are included.",
            "The suite is a development candidate, not a final benchmark or evidence of unseen-topology generalization.",
        ],
        "request_sha256": _sha(request_path.read_bytes()),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (output / "README.md").write_text(
        "# Advanced diagnostic candidate v1\n\n"
        "This 63-record package assembles existing controlled experiments under one shuffled, answer-free image-question request schema. It is a development candidate, not a final benchmark or evaluation result.\n\n"
        "Coverage is 32 direction-counterfactual states (16 matched pairs), 12 route-selected signal assignments (four families), 12 validated diagnostic-pilot tasks, four questions on one 24-equipment witness network, and three certified masked-evidence cases. The witness questions share one graph; the masked cases share one completion family. These counts are not 63 independent graph structures.\n\n"
        "Graph-backed sources were rechecked with the current graph validator and executable oracle. All copied PNGs were decoded and fingerprinted. SVG reconstruction status and answerability certificates are recorded in the private owner key. The package contains no reference answers, family labels, source task IDs or hidden intervention states. Keep the owner key in the local ignored `runs/` directory.\n\n"
        "The split groups related interventions and typed-isomorphic graphs together. It has 47 development and 16 holdout records across 38 development and 15 holdout graph-backed typed topology classes, with zero topology overlap. The three masked cases lack graph objects in the source archive and are kept together in development; evidence sufficiency therefore has no holdout case. The single large witness graph is also development-only. Inspect `manifest.json` and the private mapping before using the split for predictive analysis. IDs are deterministic and opaque labels, not a confidentiality guarantee. The suite has not been model-evaluated or independently reviewed.\n\n"
        "Rebuild with `uv run python scripts/assemble_advanced_diagnostic_v1.py`. The builder refuses to overwrite either output.\n",
        encoding="utf-8",
    )
    owner_key_out.parent.mkdir(parents=True, exist_ok=True)
    owner_key_out.write_text(
        json.dumps(
            {
                "schema_version": "advanced-diagnostic-private-key-v1",
                "private": True,
                "suite_manifest_sha256": _sha((output / "manifest.json").read_bytes()),
                "requests_sha256": manifest["request_sha256"],
                "records": owner_records,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    sums = []
    for path in sorted(item for item in output.rglob("*") if item.is_file()):
        sums.append(f"{_sha(path.read_bytes())}  {path.relative_to(output).as_posix()}")
    (output / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--owner-key-out", type=Path, default=DEFAULT_OWNER)
    parser.add_argument("--seed", type=int, default=34019)
    args = parser.parse_args()
    manifest = assemble(args.out, args.owner_key_out, args.seed)
    print(
        f"Assembled {manifest['task_count']} requests; splits={manifest['split_counts']}; "
        f"formats={manifest['response_formats']}"
    )


if __name__ == "__main__":
    main()
