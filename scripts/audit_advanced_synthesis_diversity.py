#!/usr/bin/env python3
"""Audit typed topology diversity of preserved advanced composition examples."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pidfactory.canonical import canonical_hash
from pidfactory.diversity import topology_classes
from pidfactory.domain.schema import DiagramGraph


def main() -> None:
    roots = (
        Path("docs/evidence/advanced_composition_v1/graphs"),
        Path("docs/evidence/advanced_composition_v2/graphs"),
    )
    files = [path for root in roots for path in sorted(root.glob("network-*.json"))]
    graphs = [DiagramGraph.model_validate_json(path.read_text(encoding="utf-8")) for path in files]
    classes = topology_classes(graphs)
    reports = []
    for index, graph in enumerate(graphs):
        route_contract = graph.metadata.get("composition_contract", {})
        reports.append(
            {
                "artifact": str(files[index]),
                "typed_topology_class": next(
                    class_index for class_index, members in enumerate(classes) if index in members
                ),
                "component_count": len(graph.components),
                "connection_count": len(graph.connections),
                "route_count": route_contract.get("achieved_route_count"),
                "canonical_graph_hash": canonical_hash(graph.canonical_dict()),
                "artifact_sha256": hashlib.sha256(files[index].read_bytes()).hexdigest(),
            }
        )
    report = {
        "schema_version": 1,
        "graph_count": len(graphs),
        "typed_topology_class_count": len(classes),
        "isomorphism_method": "Weisfeiler-Lehman candidate grouping + exact NetworkX typed multigraph isomorphism",
        "graph_instances": reports,
        "limitations": [
            "This is a small development showcase, not a representative dataset coverage estimate.",
            "Graph topology diversity does not establish visual-layout diversity or empirical difficulty.",
        ],
    }
    output = Path("docs/evidence/advanced_composition_v2/diversity_report.json")
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"output": str(output), "graphs": len(graphs), "typed_topology_classes": len(classes)}
        )
    )


if __name__ == "__main__":
    main()
