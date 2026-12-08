#!/usr/bin/env python3
"""Measure a whole-network shortest-route effect in a saved image pair."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from pidfactory.domain.schema import ComponentType, DiagramGraph
from pidfactory.oracle_registry import evaluate_oracle


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(family: Path) -> dict[str, Any]:
    graphs = {
        state: DiagramGraph.model_validate_json((family / state / "graph.json").read_text())
        for state in ("base", "edge_removed")
    }
    images = {state: family / state / "diagram.png" for state in ("base", "edge_removed")}
    inlets = sorted(
        (item for item in graphs["base"].components if item.type is ComponentType.INLET),
        key=lambda item: item.id,
    )
    outlets = sorted(
        (item for item in graphs["base"].components if item.type is ComponentType.OUTLET),
        key=lambda item: item.id,
    )
    if not inlets or not outlets:
        raise RuntimeError("Saved graph pair must contain an inlet and outlet")
    source, target = inlets[0], outlets[0]
    arguments: dict[str, object] = {"source_id": source.id, "target_id": target.id}
    prompt = (
        f"How many depicted process-pipe segments are on the shortest directed route "
        f"from {source.tag} to {target.tag}?"
    )
    measurements: dict[str, dict[str, Any]] = {}
    for state, graph in graphs.items():
        result = evaluate_oracle(graph, "shortest_process_route_length", arguments)
        if not isinstance(result.answer, int) or len(result.edge_ids) != result.answer:
            raise RuntimeError(f"Shortest-route witness check failed for {state}")
        measurements[state] = {
            "answer": result.answer,
            "witness_edge_count": len(result.edge_ids),
            "witness_edge_ids": list(result.edge_ids),
            "graph_sha256": hashlib.sha256(
                json.dumps(graph.model_dump(mode="json"), sort_keys=True).encode()
            ).hexdigest(),
            "image_sha256": _sha256(images[state]),
        }
    if measurements["base"]["answer"] == measurements["edge_removed"]["answer"]:
        raise RuntimeError("The intervention did not affect the global shortest route")
    report = {
        "experiment": "global_shortest_route_intervention_analysis",
        "input_family": str(family.resolve()),
        "question": prompt,
        "source_tag": source.tag,
        "target_tag": target.tag,
        "oracle": "shortest_process_route_length; internally cross-checks graph BFS against independent BFS",
        "states": measurements,
        "answer_delta": (measurements["edge_removed"]["answer"] - measurements["base"]["answer"]),
        "model_evaluation": "not_run",
        "human_review": "not_run",
    }
    out = family / "private" / "global_route_analysis.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(analyze(args.family), indent=2))
