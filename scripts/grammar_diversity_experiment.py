"""Small graph-only comparison for legacy and expanded grammar profiles."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from pidfactory.diversity import compare_topology_splits, diversity_summary
from pidfactory.domain.complexity import compute_complexity
from pidfactory.domain.grammar import compose_graph_detailed
from pidfactory.domain.graph import semantic_graph_hash
from pidfactory.domain.patterns import EXPANDED_PATTERNS, LEGACY_PATTERNS
from pidfactory.domain.rewrites import EXPANDED_OPERATORS, LEGACY_OPERATORS
from pidfactory.domain.schema import DiagramGraph
from pidfactory.validate import validate_graph


def _sample(profile: str, count: int) -> tuple[list[DiagramGraph], dict[str, object]]:
    patterns = LEGACY_PATTERNS if profile == "legacy_v1" else EXPANDED_PATTERNS
    operators = LEGACY_OPERATORS if profile == "legacy_v1" else EXPANDED_OPERATORS
    graphs: list[DiagramGraph] = []
    rewrite_rejections: Counter[str] = Counter()
    graph_validation_failures: Counter[str] = Counter()
    composition_errors: Counter[str] = Counter()
    operator_counts: Counter[str] = Counter()
    for index in range(count):
        pattern = patterns[index % len(patterns)]
        try:
            composed = compose_graph_detailed(
                pattern,
                seed=42 + index,
                attempt_index=index,
                rewrite_steps=2,
                max_components=24,
                operators=operators,
                grammar_profile=profile,
            )
            report = validate_graph(composed.graph)
            operator_counts.update(record.operator for record in composed.rewrite_history)
            rewrite_rejections.update(
                record.rejection_reason
                for record in composed.rejected_attempts
                if record.rejection_reason
            )
            if not report.ok:
                graph_validation_failures.update(report.failed_codes())
                continue
            graphs.append(composed.graph)
        except Exception as exc:  # bounded experiment reports generator failures
            composition_errors[type(exc).__name__] += 1
    details: dict[str, object] = {
        "requested": count,
        "accepted_graphs": len(graphs),
        "rewrite_rejection_attempts": dict(sorted(rewrite_rejections.items())),
        "graph_validation_failures": dict(sorted(graph_validation_failures.items())),
        "composition_errors": dict(sorted(composition_errors.items())),
        "pattern_counts": dict(sorted(Counter(graph.pattern_id.value for graph in graphs).items())),
        "rewrite_operator_counts": dict(sorted(operator_counts.items())),
        "component_count_distribution": dict(
            sorted(Counter(len(graph.components) for graph in graphs).items())
        ),
        "junction_count_distribution": dict(
            sorted(Counter(len(graph.junctions) for graph in graphs).items())
        ),
        "longest_path_edges": [
            compute_complexity(graph).longest_process_path_edges for graph in graphs
        ],
        "topology": diversity_summary(
            graphs,
            graph_hashes=[semantic_graph_hash(graph) for graph in graphs],
            representative_ids=[graph.id for graph in graphs],
        ),
        "graphs": graphs,
    }
    return graphs, details


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.count < 2 or args.count > 36:
        parser.error("--count must be between 2 and 36")
    legacy_graphs, legacy = _sample("legacy_v1", args.count)
    expanded_graphs, expanded = _sample("expanded_v2", args.count)
    comparison = compare_topology_splits(
        {"legacy_v1": legacy_graphs, "expanded_v2": expanded_graphs}
    )
    legacy.pop("graphs")
    expanded.pop("graphs")
    report = {
        "experiment": "graph-only grammar comparison; not validated benchmark tasks",
        "seed_policy": "seed=42+candidate_index, attempt_index=candidate_index",
        "legacy_v1": legacy,
        "expanded_v2": expanded,
        "cross_split_topology": comparison,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                key: {
                    "accepted_graphs": report[key]["accepted_graphs"],
                    "topologies": report[key]["topology"]["topology_distinct_graph_count"],
                }
                for key in ("legacy_v1", "expanded_v2")
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
