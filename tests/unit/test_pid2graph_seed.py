from __future__ import annotations

import json
from pathlib import Path

import networkx as nx

from pidfactory.domain.pid2graph_seed import (
    collapse_pid2graph_topology,
    load_pid2graph_seed,
    render_seed_redraw,
    write_seed_redraw,
)

_GRAPHML = """<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
  <key id="label" for="node" attr.name="label" attr.type="string"/>
  <key id="xmin" for="node" attr.name="xmin" attr.type="double"/>
  <key id="xmax" for="node" attr.name="xmax" attr.type="double"/>
  <key id="ymin" for="node" attr.name="ymin" attr.type="double"/>
  <key id="ymax" for="node" attr.name="ymax" attr.type="double"/>
  <key id="edge_label" for="edge" attr.name="edge_label" attr.type="string"/>
  <graph id="G" edgedefault="undirected">
    <node id="pump1"><data key="label">pump</data><data key="xmin">10</data><data key="xmax">30</data><data key="ymin">30</data><data key="ymax">50</data></node>
    <node id="connector1"><data key="label">connector</data><data key="xmin">39</data><data key="xmax">43</data><data key="ymin">38</data><data key="ymax">42</data></node>
    <node id="valve1"><data key="label">valve</data><data key="xmin">55</data><data key="xmax">75</data><data key="ymin">30</data><data key="ymax">50</data></node>
    <edge source="pump1" target="connector1"><data key="edge_label">solid</data></edge>
    <edge source="connector1" target="valve1"><data key="edge_label">solid</data></edge>
  </graph>
</graphml>
"""


def _seed_file(tmp_path: Path) -> Path:
    path = tmp_path / "seed.graphml"
    path.write_text(_GRAPHML, encoding="utf-8")
    return path


def test_pid2graph_import_preserves_annotation_classes_and_unknown_direction(
    tmp_path: Path,
) -> None:
    seed = load_pid2graph_seed(_seed_file(tmp_path))

    assert len(seed.nodes) == 3
    assert len(seed.edges) == 2
    assert seed.class_counts() == {"connector": 1, "pump": 1, "valve": 1}
    assert seed.as_annotation_graph()["direction_policy"] == "unknown; no flow direction imported"


def test_seed_collapse_contracts_connectors_and_preserves_edge_class(tmp_path: Path) -> None:
    path = _seed_file(tmp_path)
    graph = nx.read_graphml(path)
    graph.edges["pump1", "connector1"]["edge_label"] = "solid"
    graph.edges["connector1", "valve1"]["edge_label"] = "non-solid"
    nx.write_graphml(graph, path)
    seed = load_pid2graph_seed(path)

    edges = collapse_pid2graph_topology(seed)

    assert len(edges) == 1
    assert edges[0].source == "pump1"
    assert edges[0].target == "valve1"
    assert edges[0].path_ids == ("pump1", "connector1", "valve1")
    assert edges[0].label == "non-solid"


def test_seed_collapse_keeps_arrow_annotations_on_a_continuous_object_link(
    tmp_path: Path,
) -> None:
    path = _seed_file(tmp_path)
    graph = nx.read_graphml(path)
    graph.remove_edge("connector1", "valve1")
    graph.add_node("arrow1", label="arrow", xmin=45.0, xmax=49.0, ymin=38.0, ymax=42.0)
    graph.add_node("connector2", label="connector", xmin=50.0, xmax=54.0, ymin=38.0, ymax=42.0)
    graph.add_edges_from(
        (("connector1", "arrow1"), ("arrow1", "connector2"), ("connector2", "valve1")),
        edge_label="solid",
    )
    nx.write_graphml(graph, path)
    seed = load_pid2graph_seed(path)

    edges = collapse_pid2graph_topology(seed)

    assert len(edges) == 1
    assert edges[0].path_ids == (
        "pump1",
        "connector1",
        "arrow1",
        "connector2",
        "valve1",
    )
    assert "arrow" not in seed.physical_class_counts()


def test_seed_collapse_does_not_traverse_crossing_markers(tmp_path: Path) -> None:
    graph = nx.Graph()
    for node_id, label, x in (
        ("pump1", "pump", 10),
        ("connector1", "connector", 30),
        ("crossing1", "crossing", 40),
        ("connector2", "connector", 50),
        ("valve1", "valve", 60),
    ):
        graph.add_node(
            node_id,
            label=label,
            xmin=float(x),
            xmax=float(x + 4),
            ymin=30.0,
            ymax=34.0,
        )
    graph.add_edges_from(
        (
            ("pump1", "connector1"),
            ("connector1", "crossing1"),
            ("crossing1", "connector2"),
            ("connector2", "valve1"),
        ),
        edge_label="solid",
    )
    path = tmp_path / "crossing.graphml"
    nx.write_graphml(graph, path)

    assert collapse_pid2graph_topology(load_pid2graph_seed(path)) == ()


def test_seed_redraw_is_deterministic_and_tags_do_not_encode_classes(tmp_path: Path) -> None:
    seed = load_pid2graph_seed(_seed_file(tmp_path))

    first_svg, first_metadata = render_seed_redraw(seed, seed_value=37)
    replay_svg, replay_metadata = render_seed_redraw(seed, seed_value=37)
    other_svg, _ = render_seed_redraw(seed, seed_value=38)

    assert first_svg == replay_svg
    assert first_metadata == replay_metadata
    assert first_svg != other_svg
    pump_tag = first_metadata["generated_tags"]["pump1"]
    valve_tag = first_metadata["generated_tags"]["valve1"]
    assert pump_tag[:2] not in {"P-", "PU"}
    assert valve_tag[:2] not in {"V-", "VA"}
    assert first_metadata["direction_policy"].startswith("unknown")


def test_seed_redraw_keeps_model_request_separate_from_private_answer(tmp_path: Path) -> None:
    source = _seed_file(tmp_path)
    output = tmp_path / "out"
    metadata = write_seed_redraw(source, output, seed_value=8)

    request = json.loads((output / "request.json").read_text(encoding="utf-8"))
    private = json.loads((output / "private_answer.json").read_text(encoding="utf-8"))
    annotation_graph = json.loads((output / "annotation_graph.json").read_text(encoding="utf-8"))
    provenance = json.loads((output / "provenance.json").read_text(encoding="utf-8"))
    assert (output / "diagram.png").is_file()
    assert (output / "diagram.svg").is_file()
    assert "answer" not in request
    assert private["answer"] == 1
    assert "answer" not in provenance
    assert request["request_id"] == private["request_id"]
    assert (
        annotation_graph["source_graph_semantics"] == "undirected_symbol_and_connector_annotations"
    )
    assert metadata["answer"] == 1
