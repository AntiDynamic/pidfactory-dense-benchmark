"""Diversity counts must not confuse tag renaming with new topology."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from pidfactory.cli import app
from pidfactory.diversity import diversity_summary
from pidfactory.domain.grammar import compose_graph
from pidfactory.domain.schema import PatternId

runner = CliRunner()


def test_tag_renamed_graph_is_one_topology_class() -> None:
    original = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    renamed = original.model_copy(
        update={
            "components": tuple(
                component.model_copy(update={"tag": f"RENAMED-{component.tag}"})
                for component in original.components
            )
        }
    )

    summary = diversity_summary([original, renamed], graph_hashes=["hash-a", "hash-b"])
    assert summary["tag_distinct_graph_count"] == 2
    assert summary["topology_distinct_graph_count"] == 1
    assert summary["topology_class_sizes"] == [2]
    assert summary["tag_distinct_is_topology_distinct"] is False


def test_layout_variation_is_counted_separately_from_topology() -> None:
    original = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    hints = original.metadata.get("layout_hints", {})
    moved_hints = {
        key: [float(value[0]) + 80, float(value[1]) + 60]
        for key, value in hints.items()
        if isinstance(value, (list, tuple)) and len(value) == 2
    }
    moved = original.model_copy(
        update={"metadata": {**original.metadata, "layout_hints": moved_hints}}
    )
    summary = diversity_summary([original, moved], graph_hashes=["a", "b"])
    assert summary["topology_distinct_graph_count"] == 1
    assert summary["layout_distinct_graph_count"] == 2
    assert summary["topology_and_layout_distinct_count"] == 2


def test_hard_negative_pairs_share_a_coarse_signature() -> None:
    graphs = [
        compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0),
        compose_graph(PatternId.BYPASS, seed=42, attempt_index=0),
        compose_graph(PatternId.CROSSING, seed=42, attempt_index=0),
    ]
    summary = diversity_summary(
        graphs, graph_hashes=["a", "b", "c"], representative_ids=["t1", "b1", "x1"]
    )
    assert isinstance(summary["hard_negative_pairs"], int)
    for example in summary["hard_negative_examples"]:
        assert len(example["signature"]) == 3
        assert example["first"] != example["second"]


def test_different_patterns_are_distinct_topologies() -> None:
    first = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    second = compose_graph(PatternId.BYPASS, seed=42, attempt_index=0)
    summary = diversity_summary([first, second], graph_hashes=["a", "b"])
    assert summary["topology_distinct_graph_count"] == 2


def test_edge_kind_change_is_a_distinct_topology() -> None:
    from pidfactory.domain.schema import EdgeKind

    original = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    pipe = next(
        connection
        for connection in original.connections
        if connection.kind is EdgeKind.PROCESS_PIPE
    )
    changed = original.model_copy(
        update={
            "connections": tuple(
                connection.model_copy(
                    update={"kind": EdgeKind.MEASUREMENT_LINK} if connection.id == pipe.id else {}
                )
                for connection in original.connections
            )
        }
    )
    summary = diversity_summary([original, changed], graph_hashes=["a", "b"])
    assert summary["topology_distinct_graph_count"] == 2


def test_tag_regularity_detects_arithmetic_sequences() -> None:
    from pidfactory.domain.schema import Component, ComponentType, Port

    def tagged(value: int) -> Component:
        return Component(
            id=f"C{value}",
            type=ComponentType.VALVE,
            tag=f"XV-{value:03d}",
            ports=(
                Port(
                    id=f"C{value}-in", component_id=f"C{value}", role="process_in", medium="process"
                ),
            ),
        )

    graphs = [
        compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0).model_copy(
            update={"components": (tagged(101), tagged(102), tagged(103))}
        )
    ]
    regularity = diversity_summary(graphs, graph_hashes=["regular"])["tag_regularity"]
    assert regularity["arithmetic_sequences"]
    assert regularity["arithmetic_sequences"][0]["step"] == 1
    assert regularity["numeric_suffix_fraction"] == 1.0
    assert "not a VLM test" in regularity["limitation"]


def test_structural_distributions_are_present_and_scoped() -> None:
    graph = compose_graph(PatternId.TRANSFER, seed=42, attempt_index=0)
    distributions = diversity_summary([graph], graph_hashes=["one"])["structural_distributions"]
    assert distributions["degree_histogram"]
    assert distributions["longest_path_depth_histogram"]
    assert distributions["declared_crossing_count_histogram"]
    assert "not calibrated to VLM difficulty" in distributions["limitation"]


def test_analyze_diversity_cli_writes_honest_counts(tmp_path: Path) -> None:
    run = tmp_path / "run"
    assert (
        runner.invoke(
            app, ["generate", "--seed", "42", "--count", "6", "--out", str(run)]
        ).exit_code
        == 0
    )
    result = runner.invoke(app, ["analyze-diversity", "--run", str(run)])
    assert result.exit_code == 0, result.stdout
    summary = json.loads((run / "diversity.json").read_text(encoding="utf-8"))
    assert summary["tag_distinct_graph_count"] >= summary["topology_distinct_graph_count"]
    assert summary["topology_distinct_graph_count"] >= 1
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    assert (
        manifest["diversity"]["topology_distinct_graph_count"]
        == summary["topology_distinct_graph_count"]
    )
