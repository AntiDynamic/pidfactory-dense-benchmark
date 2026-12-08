#!/usr/bin/env python3
"""Build a balanced image/graph-format diagnostic with a private answer key."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from pidfactory.config import GeneratorConfig
from pidfactory.domain.composition import WitnessFirstSpec, synthesize_witness_first_process_network
from pidfactory.domain.graph import process_projection
from pidfactory.domain.patterns import build_serial_chain, build_shared_parallel
from pidfactory.domain.schema import ComponentType, DiagramGraph
from pidfactory.oracle import QuestionSpec
from pidfactory.oracle_registry import evaluate_oracle
from pidfactory.pipeline import render_graph, validate_artifacts
from pidfactory.validate import validate_graph

ROOT = Path(__file__).resolve().parents[1]
LEVELS = (
    "isolated_arrow_direction",
    "direct_connectivity",
    "two_hop_connectivity",
    "four_hop_connectivity",
    "alternative_route_connectivity",
    "interacting_route_constraints",
)
FORMATS = ("boolean_json", "plain_yes_no", "randomized_multiple_choice")
REPRESENTATIONS = ("image", "directed_edge_list", "adjacency_list", "typed_graph_json")


def _hash(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _randomize_tags(graph: DiagramGraph, rng: random.Random) -> DiagramGraph:
    """Keep type prefixes but decouple visible suffixes from node/traversal order."""
    all_tags = [item.tag for item in graph.components] + [item.tag for item in graph.junctions]
    prefixes = [tag.partition("-")[0] for tag in all_tags]
    values = rng.sample(range(1100, 9900), len(all_tags))
    tag_map = {
        old: f"{prefix}-{value}"
        for old, prefix, value in zip(all_tags, prefixes, values, strict=True)
    }
    components = tuple(
        item.model_copy(update={"tag": tag_map[item.tag]}) for item in graph.components
    )
    junctions = tuple(
        item.model_copy(update={"tag": tag_map[item.tag]}) for item in graph.junctions
    )
    return graph.model_copy(update={"components": components, "junctions": junctions})


def _component(graph: DiagramGraph, node_id: str):
    return graph.component_map()[node_id]


def _ends(graph: DiagramGraph) -> tuple[Any, Any]:
    sources = [item for item in graph.components if item.type is ComponentType.INLET]
    targets = [item for item in graph.components if item.type is ComponentType.OUTLET]
    if len(sources) != 1 or len(targets) != 1:
        raise ValueError("diagnostic requires one inlet and one outlet")
    return sources[0], targets[0]


def _spec(
    graph: DiagramGraph, program: str, arguments: dict[str, Any], prompt: str
) -> QuestionSpec:
    result = evaluate_oracle(graph, program, arguments)
    from pidfactory.oracle_registry import oracle_family

    family = oracle_family(program)
    if family is None:
        raise ValueError(f"unregistered oracle program {program}")
    return QuestionSpec(
        family=family,
        prompt=prompt,
        answer=result.answer,
        answer_type=result.answer_type,
        accepted_answers=(result.answer,),
        solution="Derived by the registered exact process-graph operation.",
        program=program,
        arguments=arguments,
        component_ids=result.component_ids,
        edge_ids=result.edge_ids,
    )


def _make_task(level: str, index: int, seed: int) -> tuple[DiagramGraph, QuestionSpec]:
    rng = random.Random(seed)
    base = rng.randrange(1000, 9000)
    is_positive = index % 2 == 0
    if level == LEVELS[0]:
        graph = build_serial_chain(base, rng, route_length_edges=2)
        pipe = rng.choice([e for e in graph.connections if e.kind.value == "process_pipe"])
        source_id = graph.endpoint_owner_id(pipe.source)
        target_id = graph.endpoint_owner_id(pipe.target)
        if not is_positive:
            source_id, target_id = target_id, source_id
        source, target = _component(graph, source_id), _component(graph, target_id)
        spec = _spec(
            graph,
            "process_arrow_points_from_to",
            {"source_id": source_id, "target_id": target_id},
            f"Does the drawn process-pipe arrow point from {source.tag} toward {target.tag}?",
        )
    elif level == LEVELS[1]:
        graph = build_serial_chain(base, rng, route_length_edges=2)
        components = list(graph.components)
        projection = process_projection(graph)
        if is_positive:
            pair = next(
                (a, b)
                for a in components
                for b in components
                if a.id != b.id and projection.has_edge(a.id, b.id)
            )
        else:
            pair = next(
                (a, b)
                for a in components
                for b in components
                if a.id != b.id
                and not projection.has_edge(a.id, b.id)
                and not projection.has_edge(b.id, a.id)
            )
        spec = _spec(
            graph,
            "direct_process_connection",
            {"node_a": pair[0].id, "node_b": pair[1].id},
            f"Are {pair[0].tag} and {pair[1].tag} joined directly by a process pipe?",
        )
    elif level in {LEVELS[2], LEVELS[3]}:
        hops = 2 if level == LEVELS[2] else 4
        graph = build_serial_chain(base, rng, route_length_edges=hops)
        inlet, outlet = _ends(graph)
        source, target = (inlet, outlet) if is_positive else (outlet, inlet)
        spec = _spec(
            graph,
            "reachable_process",
            {"source_id": source.id, "target_id": target.id},
            f"Following process-pipe arrows, can {source.tag} reach {target.tag}?",
        )
    elif level == LEVELS[4]:
        graph = build_shared_parallel(base, rng)
        inlet, outlet = _ends(graph)
        components = [
            item
            for item in graph.components
            if item.type not in {ComponentType.INLET, ComponentType.OUTLET}
        ]
        shared = next(item for item in components if item.type is ComponentType.VESSEL)
        branch_members = [item for item in components if item.id != shared.id]
        avoid = shared if not is_positive else rng.choice(branch_members)
        spec = _spec(
            graph,
            "exists_path_avoiding",
            {"source_id": inlet.id, "target_id": outlet.id, "avoid_id": avoid.id},
            f"Is there a directed process route from {inlet.tag} to {outlet.tag} that avoids {avoid.tag}?",
        )
    elif level == LEVELS[5]:
        graph = synthesize_witness_first_process_network(
            base,
            WitnessFirstSpec(
                route_count=3,
                min_equipment_count=6,
                max_equipment_count=12,
                min_parallel_depth=2,
                max_parallel_depth=4,
                seed=seed,
                target_answer=is_positive,
            ),
        )
        contract = graph.metadata["witness_first_contract"]
        roles = contract["role_ids"]
        inlet, outlet = _ends(graph)
        required = roles["witness_required"]
        excluded = [roles["witness_exclusion_x"], roles["witness_exclusion_y"]]
        required_tag = _component(graph, required).tag
        excluded_tags = [_component(graph, item).tag for item in excluded]
        spec = _spec(
            graph,
            "multi_constraint_route_exists",
            {
                "source_id": inlet.id,
                "target_id": outlet.id,
                "required_ids": [required],
                "excluded_ids": excluded,
            },
            f"Does a directed process route from {inlet.tag} to {outlet.tag} pass through {required_tag} while avoiding both {excluded_tags[0]} and {excluded_tags[1]}?",
        )
        if bool(spec.answer) is not is_positive:
            raise AssertionError(
                "witness-first positive/negative construction violated target answer"
            )
    else:
        raise ValueError(level)

    graph = _randomize_tags(graph, rng)
    # Prompts were created against old tags; replace the old visible strings in
    # the text without exposing internal component identifiers.
    old_by_id = {item.id: item.tag for item in graph.components}
    del old_by_id
    # Rebuild the question prompt from its grounded arguments after tag randomization.
    args = dict(spec.arguments)
    tags = graph.component_map()
    if spec.program == "process_arrow_points_from_to":
        prompt = f"Does the drawn process-pipe arrow point from {tags[str(args['source_id'])].tag} toward {tags[str(args['target_id'])].tag}?"
    elif spec.program == "direct_process_connection":
        prompt = f"Are {tags[str(args['node_a'])].tag} and {tags[str(args['node_b'])].tag} joined directly by a process pipe?"
    elif spec.program == "reachable_process":
        prompt = f"Following process-pipe arrows, can {tags[str(args['source_id'])].tag} reach {tags[str(args['target_id'])].tag}?"
    elif spec.program == "exists_path_avoiding":
        prompt = f"Is there a directed process route from {tags[str(args['source_id'])].tag} to {tags[str(args['target_id'])].tag} that avoids {tags[str(args['avoid_id'])].tag}?"
    else:
        prompt = (
            f"Does a directed process route from {tags[str(args['source_id'])].tag} to "
            f"{tags[str(args['target_id'])].tag} pass through {tags[str(args['required_ids'][0])].tag} "
            f"while avoiding both {tags[str(args['excluded_ids'][0])].tag} and "
            f"{tags[str(args['excluded_ids'][1])].tag}?"
        )
    spec = spec.model_copy(update={"prompt": prompt})
    return graph, spec


def _visible_graph(graph: DiagramGraph) -> dict[str, Any]:
    tags_by_id = {item.id: item.tag for item in graph.components}
    tags_by_id.update({item.id: item.tag for item in graph.junctions})
    components = [{"tag": item.tag, "type": item.type.value} for item in graph.components]
    junctions = [{"tag": item.tag, "type": item.kind} for item in graph.junctions]
    edges = [
        {
            "from": tags_by_id[graph.endpoint_owner_id(edge.source)],
            "to": tags_by_id[graph.endpoint_owner_id(edge.target)],
            "type": edge.kind.value,
        }
        for edge in graph.connections
    ]
    return {"components": components, "junctions": junctions, "connections": edges}


def _representations(graph: DiagramGraph) -> dict[str, str]:
    facts = _visible_graph(graph)
    process = [item for item in facts["connections"] if item["type"] == "process_pipe"]
    edge_list = "\n".join(f"{e['from']} -> {e['to']}" for e in process)
    adjacency: dict[str, list[str]] = {}
    for edge in process:
        adjacency.setdefault(edge["from"], []).append(edge["to"])
    adjacency_text = "\n".join(
        f"{node}: {', '.join(sorted(targets)) if targets else '(no outgoing process pipe)'}"
        for node, targets in sorted(adjacency.items())
    )
    return {
        "directed_edge_list": f"Directed process-pipe edges:\n{edge_list}",
        "adjacency_list": f"Directed process-pipe adjacency:\n{adjacency_text}",
        "typed_graph_json": json.dumps(facts, sort_keys=True, separators=(",", ":")),
    }


def _format_prompt(
    question: str, response_format: str, choice_order: tuple[str, str]
) -> tuple[str, dict[str, str] | None]:
    prefix = "Use only the supplied diagram evidence. A process-pipe arrow defines directed reachability.\n\n"
    if response_format == "boolean_json":
        return (
            prefix + question + '\nReturn only JSON: {"answer": true} or {"answer": false}.',
            None,
        )
    if response_format == "plain_yes_no":
        return prefix + question + "\nAnswer exactly YES or NO.", None
    choices = {"A": choice_order[0], "B": choice_order[1]}
    return (
        prefix
        + question
        + f"\nChoose one option: A. {choices['A']}  B. {choices['B']}\nReturn only A or B.",
        choices,
    )


def build(out: Path, owner_out: Path, *, seed: int = 873102) -> None:
    config = GeneratorConfig(
        seed=seed,
        count=1,
        output_dir="",
        svg_width=1600,
        svg_height=1000,
        image_width=1600,
        image_height=1000,
        font_size=14,
    )
    if out.exists():
        raise FileExistsError(out)
    out.mkdir(parents=True)
    image_dir = out / "images"
    image_dir.mkdir()
    records: list[dict[str, Any]] = []
    keys: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for level_index, level in enumerate(LEVELS):
        for index in range(8):
            task_seed = seed + level_index * 1009 + index * 37
            task_key = f"{seed}:{level}:{index}"
            task_id = f"d-{_hash(task_key)[:14]}"
            try:
                graph, spec = _make_task(level, index, task_seed)
                graph_report = validate_graph(graph)
                if not graph_report.ok:
                    raise RuntimeError(f"graph:{graph_report.failed_codes()}")
                artifacts = render_graph(
                    graph,
                    svg_width=config.svg_width,
                    svg_height=config.svg_height,
                    font_size=config.font_size,
                    png_width=config.image_width,
                    png_height=config.image_height,
                )
                layers = validate_artifacts(
                    artifacts,
                    spec,
                    png_width=config.image_width,
                    png_height=config.image_height,
                    font_size=config.font_size,
                    svg_ref=f"images/{task_id}.svg",
                )
                failed = {
                    name: report.failed_codes() for name, report in layers.items() if not report.ok
                }
                if failed:
                    raise RuntimeError(f"artifact:{failed}")
                png_name = f"{task_id}.png"
                svg_name = f"{task_id}.svg"
                (image_dir / png_name).write_bytes(artifacts.png_bytes)
                (image_dir / svg_name).write_text(artifacts.svg_text, encoding="utf-8")
                graph_dump = graph.model_dump(mode="json")
                graph_hash = _hash(json.dumps(graph_dump, sort_keys=True, separators=(",", ":")))
                task_record = {
                    "task_id": task_id,
                    "level": level,
                    "seed": task_seed,
                    "question": spec.prompt,
                    "answer_type": "boolean",
                    "question_program_version": spec.program,
                    "image": f"images/{png_name}",
                    "image_sha256": _hash(artifacts.png_bytes),
                    "svg_sha256": artifacts.svg_hash,
                    "graph_sha256": graph_hash,
                    "component_count": len(graph.components),
                    "process_edge_count": sum(
                        e.kind.value == "process_pipe" for e in graph.connections
                    ),
                    "layout_key": graph.layout_key,
                    "validation": {name: report.ok for name, report in layers.items()},
                }
                records.append(task_record)
                keys.append(
                    {
                        "task_id": task_id,
                        "answer": bool(spec.answer),
                        "program": spec.program,
                        "arguments": spec.arguments,
                        "graph": graph_dump,
                        "solution": spec.solution,
                    }
                )
            except Exception as error:
                failures.append(
                    {"level": level, "index": index, "seed": task_seed, "reason": str(error)}
                )
    if failures:
        (out / "rejections.json").write_text(
            json.dumps(failures, indent=2) + "\n", encoding="utf-8"
        )
    if len(records) != 48:
        raise RuntimeError(f"only {len(records)}/48 tasks passed; see {out / 'rejections.json'}")

    requests: list[dict[str, Any]] = []
    request_key_rows: list[dict[str, Any]] = []
    by_level = Counter()
    answer_counts = Counter()
    for record, key in zip(records, keys, strict=True):
        by_level[(record["level"], key["answer"])] += 1
        answer_counts[record["level"]] += int(bool(key["answer"]))
        graph = DiagramGraph.model_validate(key["graph"])
        text_reps = _representations(graph)
        for representation in REPRESENTATIONS:
            for response_format in FORMATS:
                order_rng = random.Random(
                    int(_hash(f"{record['task_id']}:{representation}:{response_format}")[:16], 16)
                )
                order = tuple(order_rng.sample(["YES", "NO"], 2))
                prompt, choice_map = _format_prompt(record["question"], response_format, order)
                request_id = f"{record['task_id']}-{representation[:3]}-{response_format[:3]}"
                request: dict[str, Any] = {
                    "request_id": request_id,
                    "task_id": record["task_id"],
                    "level": record["level"],
                    "evidence_representation": representation,
                    "response_format": response_format,
                    "question": record["question"],
                    "prompt": prompt,
                    "image": record["image"] if representation == "image" else None,
                    "image_sha256": record["image_sha256"] if representation == "image" else None,
                    "evidence_text": text_reps.get(representation),
                    "choice_map": choice_map,
                    "request_sha256": "",
                }
                request["request_sha256"] = _hash(
                    json.dumps(request, sort_keys=True, separators=(",", ":"))
                )
                requests.append(request)
                request_key_rows.append(
                    {
                        "request_id": request_id,
                        "task_id": record["task_id"],
                        "answer": key["answer"],
                        "choice_map": choice_map,
                    }
                )
    counts = {
        level: {"false": by_level[(level, False)], "true": by_level[(level, True)]}
        for level in LEVELS
    }
    if any(value != {"false": 4, "true": 4} for value in counts.values()):
        raise AssertionError(f"answer balance failed: {counts}")
    (out / "tasks.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in records), encoding="utf-8"
    )
    (out / "requests.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in requests), encoding="utf-8"
    )
    owner_out.parent.mkdir(parents=True, exist_ok=True)
    owner_out.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "private": True,
                "answers": keys,
                "request_answer_mappings": request_key_rows,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    owner_out.chmod(0o600)
    manifest = {
        "schema_version": "response-collapse-diagnostic-v1",
        "status": "frozen exploratory development set; independent review pending",
        "task_count": len(records),
        "independent_graph_instances": len(records),
        "request_count": len(requests),
        "levels": {level: {"n": 8, **counts[level]} for level in LEVELS},
        "evidence_representations": list(REPRESENTATIONS),
        "response_formats": list(FORMATS),
        "seed": seed,
        "tasks_sha256": _hash((out / "tasks.jsonl").read_bytes()),
        "requests_sha256": _hash((out / "requests.jsonl").read_bytes()),
        "limitations": [
            "The initial set uses supported process-network operations; it does not cover instrumentation.",
            "Within one level, positive and negative examples are balanced; larger matched studies are still needed.",
            "Graph and image evidence conditions share the same underlying task and are not independent samples.",
            "The typed graph text exposes topology and edge type but does not provide the answer.",
            "The multiple-choice option-to-label mapping is randomized per request and saved in the private key.",
            "All artifact validation uses the current independent SVG/PNG artifact checks; this is not general pixel-to-graph reconstruction.",
        ],
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out / "README.md").write_text(
        "# Response-collapse diagnostic v1\n\n"
        "A balanced 48-task exploratory set: eight independently generated graphs at each of six levels, four true and four false per level. Each task has image, directed edge-list, adjacency-list and typed-graph JSON evidence requests, crossed with Boolean JSON, plain YES/NO and randomized multiple-choice response contracts (576 requests total).\n\n"
        "`requests.jsonl`, PNG/SVG files, `tasks.jsonl` and the manifest are answer-free. The owner key with answers, graph certificates and oracle arguments is written separately to the local `runs/` path. Never upload or commit that key. The package is frozen before model evaluation; any revisions must use a new version directory.\n\n"
        "Every task passed semantic graph validation, registered-oracle recomputation, final SVG geometry checks, PNG artifact checks and answer balance. The renderer's current visual checks are not a general independent raster graph parser. Independent human review is pending.\n\n"
        "\nRebuild as a new frozen version with `uv run python scripts/build_response_collapse_diagnostic.py --out docs/evidence/response_collapse_diagnostic_v2 --owner-key-out runs/response_collapse_diagnostic_v2_owner_key.private.json`. Keep the owner key local.\n\n"
        "Colab GPU runner: after publishing the answer-free package to `main`, qualify with `colab run --gpu T4 --timeout 0 --env PIDFACTORY_LIMIT=12 scripts/run_response_collapse_colab.py`. The runner pulls the frozen package from GitHub, never reads the owner key and returns the raw responses in a compressed stdout bundle. The full package contains 576 request variants; run that workload only after the smoke completes and a free GPU has been allocated.\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "tasks": len(records),
                "requests": len(requests),
                "levels": manifest["levels"],
                "owner_key": str(owner_out),
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=ROOT / "docs/evidence/response_collapse_diagnostic_v1"
    )
    parser.add_argument(
        "--owner-key-out",
        type=Path,
        default=ROOT / "runs/response_collapse_diagnostic_v1_owner_key.private.json",
    )
    parser.add_argument("--seed", type=int, default=873102)
    args = parser.parse_args()
    build(args.out, args.owner_key_out, seed=args.seed)


if __name__ == "__main__":
    main()
