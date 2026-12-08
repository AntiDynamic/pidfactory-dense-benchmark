"""Generate reproducible multi-seed and holdout evidence for M7/M8.

All work is offline. The script writes a machine-readable summary plus run
artifacts; it never claims human visual sign-off or model performance.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from pidfactory.config import load_config
from pidfactory.diversity import diversity_summary
from pidfactory.domain.schema import DiagramGraph
from pidfactory.reviewpack import build_review_pack
from pidfactory.runverifier import verify_run
from pidfactory.shortcuts import screen_shortcuts
from pidfactory.tasks import generate_run, load_pair_tasks, load_tasks


def _summarize_run(run: Path, *, holdout: bool) -> dict[str, Any]:
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    tasks = load_tasks(run)
    graphs = [
        DiagramGraph.model_validate(
            json.loads((run / "graphs" / f"{task.diagram_id}.json").read_text(encoding="utf-8"))
        )
        for task in tasks
    ]
    diversity = diversity_summary(
        graphs,
        graph_hashes=[str(task.provenance.get("graph_hash", "")) for task in tasks],
        representative_ids=[task.task_id for task in tasks],
    )
    verification = verify_run(run)
    return {
        "run": run.name,
        "holdout": holdout,
        "seed": manifest["config"]["seed"],
        "accepted": manifest["counts"]["accepted"],
        "attempts": manifest["counts"]["attempts"],
        "family_quota": manifest["family_quota"],
        "visual_quality": manifest["visual_quality"],
        "diversity": {
            key: diversity[key]
            for key in (
                "tag_distinct_graph_count",
                "topology_distinct_graph_count",
                "topology_class_sizes",
                "layout_distinct_graph_count",
                "layout_class_sizes",
                "topology_and_layout_distinct_count",
                "hard_negative_pairs",
                "tag_regularity",
                "structural_distributions",
            )
        },
        "pairs": {
            "total": len(manifest.get("pairs", [])),
            "by_type": {
                pair_type: sum(
                    1 for pair in manifest.get("pairs", []) if pair.get("pair_type") == pair_type
                )
                for pair_type in sorted(
                    {pair.get("pair_type", "") for pair in manifest.get("pairs", [])}
                )
            },
        },
        "shortcuts": {
            "ok": screen_shortcuts([*tasks, *load_pair_tasks(run)])["ok"],
            "flags_by_code": screen_shortcuts([*tasks, *load_pair_tasks(run)])["flags_by_code"],
            "tasks_screened": len(tasks) + len(load_pair_tasks(run)),
        },
        "saved_run_verification_ok": verification.ok,
        "semantic_hashes": sorted(task.semantic_hash() for task in tasks),
    }


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: multiseed_evidence.py RUNS_ROOT OUTPUT_JSON")
    runs_root = Path(sys.argv[1])
    output = Path(sys.argv[2])
    runs_root.mkdir(parents=True, exist_ok=True)

    summaries: list[dict[str, Any]] = []
    for seed in (42, 43, 44):
        run = runs_root / f"seed_{seed}"
        config = load_config(
            seed=seed,
            count=18,
            max_attempts=140,
            balance_families=True,
            output_dir=str(run),
        )
        generate_run(config, run)
        build_review_pack(run)
        summaries.append(_summarize_run(run, holdout=False))

    training_hashes = {value for summary in summaries for value in summary["semantic_hashes"]}
    holdout_summary: dict[str, Any] | None = None
    chosen_seed = 0
    for seed in (99, 101, 103, 107, 109):
        run = runs_root / f"holdout_{seed}"
        config = load_config(
            seed=seed,
            count=12,
            max_attempts=140,
            balance_families=True,
            output_dir=str(run),
        )
        generate_run(config, run)
        candidate = _summarize_run(run, holdout=True)
        if not training_hashes.intersection(candidate["semantic_hashes"]):
            holdout_summary, chosen_seed = candidate, seed
            break
    if holdout_summary is None:
        raise SystemExit("no deterministic holdout seed with zero semantic overlap was found")
    summaries.append(holdout_summary)

    holdout_hashes = set(holdout_summary["semantic_hashes"])
    payload: dict[str, Any] = {
        "schema_version": "1.0",
        "claim": "offline multi-seed production evidence; no human sign-off, no model results",
        "runs": [
            {key: value for key, value in summary.items() if key != "semantic_hashes"}
            for summary in summaries
        ],
        "holdout_seed": chosen_seed,
        "holdout_overlap": {
            "training_tasks": len(training_hashes),
            "holdout_tasks": len(holdout_hashes),
            "overlap": sorted(training_hashes & holdout_hashes),
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    )
    print(
        f"wrote {len(summaries)} run summaries; holdout overlap="
        f"{len(payload['holdout_overlap']['overlap'])} -> {output}"
    )


if __name__ == "__main__":
    main()
