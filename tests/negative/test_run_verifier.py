"""Adversarial saved-run tests: verify actual persisted bytes, not regenerated ones.

Each test copies a real generated run, applies one targeted tamper, and asserts
that ``verify_run`` fails with a named machine-readable code. No test merely
checks that a mock was called.
"""

from __future__ import annotations

import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from pidfactory.canonical import sha256_hex
from pidfactory.config import load_config
from pidfactory.runverifier import verify_run

ET.register_namespace("", "http://www.w3.org/2000/svg")
pytestmark = pytest.mark.slow

_RUN_FACTORY: Any = None


@pytest.fixture(scope="module", autouse=True)
def _configure_cached_run_factory(cached_generate_run: Any) -> None:
    global _RUN_FACTORY
    _RUN_FACTORY = cached_generate_run


def _generate_run(tmp_path: Path, *, count: int = 1) -> Path:
    out = tmp_path / "run"
    config = load_config(seed=42, count=count, max_attempts=120, output_dir=str(out))
    assert _RUN_FACTORY is not None
    _RUN_FACTORY(config, out)
    return out


def _copy_run(source: Path, tmp_path: Path, name: str) -> Path:
    target = tmp_path / name
    shutil.copytree(source, target)
    return target


def _codes(run: Path) -> set[str]:
    result = verify_run(run)
    assert not result.ok, "tampered run must not verify"
    return {failure.code for failure in result.failures}


def _write_tasks(run: Path, records: list[dict[str, Any]]) -> None:
    (run / "tasks.jsonl").write_text(
        "".join(
            json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n" for record in records
        ),
        encoding="utf-8",
    )


def _read_tasks(run: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in (run / "tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _first_svg(run: Path) -> Path:
    return sorted((run / "diagrams").glob("*.svg"))[0]


def _resign_manifest(run: Path, manifest: dict[str, Any]) -> None:
    """Recompute the manifest self-hash so deeper cross-checks are exercised."""
    manifest.pop("manifest_sha256", None)
    payload = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    manifest["manifest_sha256"] = sha256_hex(payload)
    (run / "manifest.json").write_bytes(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    )


def _read_manifest(run: Path) -> dict[str, Any]:
    return json.loads((run / "manifest.json").read_bytes().decode("utf-8"))


def _valve_component_id(run: Path, diagram_id: str) -> str:
    graph = json.loads((run / "graphs" / f"{diagram_id}.json").read_text(encoding="utf-8"))
    for component in graph["components"]:
        if component["type"] in {"valve", "control_valve"}:
            return str(component["id"])
    raise AssertionError(f"no valve in graph {diagram_id}")


def test_generated_run_verifies_clean(tmp_path: Path) -> None:
    run = _generate_run(tmp_path, count=4)
    result = verify_run(run)
    assert result.ok, [failure.to_dict() for failure in result.failures]
    assert result.tasks_checked >= 4
    assert result.pairs_checked >= 1


def test_flipped_png_pixel_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "flip")
    png_path = sorted((tampered / "diagrams").glob("*.png"))[0]
    with Image.open(png_path) as image:
        rgb = image.convert("RGB")
        pixel = (image.width // 2, image.height // 2)
        before = rgb.getpixel(pixel)
        rgb.putpixel(pixel, tuple(255 - value for value in before[:3]))
        rgb.save(png_path)
    codes = _codes(tampered)
    assert "png_hash_mismatch" in codes


def test_altered_svg_path_endpoint_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "path")
    svg_path = _first_svg(tampered)
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    for element in root.iter():
        if element.get("data-role") == "edge":
            points = element.get("points", "").split()
            if len(points) >= 2:
                x, y = points[0].split(",")
                points[0] = f"{float(x) + 12:g},{float(y) + 9:g}"
                element.set("points", " ".join(points))
                break
    else:
        raise AssertionError("no saved edge polyline")
    svg_path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
    codes = _codes(tampered)
    assert codes & {"svg_hash_mismatch", "svg_endpoint_mismatch"}


def test_deleted_valve_glyph_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "glyph")
    svg_path = _first_svg(tampered)
    diagram_id = svg_path.stem
    valve_id = _valve_component_id(tampered, diagram_id)
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    for child in list(root):
        if child.get("data-role") == "glyph" and child.get("data-id") == valve_id:
            root.remove(child)
            break
    else:
        raise AssertionError(f"glyph {valve_id} not found in {diagram_id}")
    svg_path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
    codes = _codes(tampered)
    assert "svg_structure_invalid" in codes


def test_replaced_displayed_tag_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "tag")
    svg_path = _first_svg(tampered)
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    for element in root.iter():
        if element.get("data-role") == "label" and (element.text or "").strip():
            element.text = "TAG-FORGED"
            break
    else:
        raise AssertionError("no saved label")
    svg_path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
    codes = _codes(tampered)
    assert codes & {"missing_svg_text", "svg_hash_mismatch"}


def test_deleted_junction_marker_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "junction")
    candidates = sorted((tampered / "diagrams").glob("*.svg"))
    changed = False
    for svg_path in candidates:
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        for child in list(root):
            if child.get("data-role") == "junction":
                root.remove(child)
                svg_path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
                changed = True
                break
        if changed:
            break
    assert changed, "no saved junction marker in generated run"
    codes = _codes(tampered)
    assert "svg_structure_invalid" in codes


def test_changed_saved_oracle_answer_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "answer")
    records = _read_tasks(tampered)
    original = records[0]
    original["answer"] = "PT-FORGED" if original["answer_type"] == "tag" else not original["answer"]
    original["accepted_answers"] = [original["answer"]]
    _write_tasks(tampered, records)
    codes = _codes(tampered)
    assert "oracle_mismatch" in codes


def test_corrupted_paired_variant_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "pair")
    pair_graphs = sorted((tampered / "pairs").glob("*.svg"))
    assert pair_graphs, "expected pair variants"
    svg_path = pair_graphs[0]
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    for child in list(root):
        if child.get("data-role") == "glyph":
            root.remove(child)
            break
    else:
        raise AssertionError("no glyph in paired variant")
    svg_path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
    codes = _codes(tampered)
    assert "svg_structure_invalid" in codes
    assert any(
        task_id is not None for task_id in (f.task_id for f in verify_run(tampered).failures)
    )


def test_path_traversal_image_ref_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "traversal")
    records = _read_tasks(tampered)
    records[0]["image_ref"] = "../escaped.png"
    _write_tasks(tampered, records)
    codes = _codes(tampered)
    assert "unsafe_image_ref" in codes


def test_missing_evidence_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "missing")
    sorted((tampered / "diagrams").glob("*.png"))[0].unlink()
    assert "artifact_missing" in _codes(tampered)


def test_manifest_tamper_fails(tmp_path: Path) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "manifest")
    path = tampered / "manifest.json"
    manifest = json.loads(path.read_bytes().decode("utf-8"))
    manifest["counts"]["accepted"] += 1
    path.write_bytes(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode())
    assert "manifest_hash_mismatch" in _codes(tampered)


def test_tampered_crossing_declaration_fails(tmp_path: Path) -> None:
    """A forged crossing marker in a saved graph must not match the drawing."""
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "crossings")
    graph_path = sorted((tampered / "graphs").glob("*.json"))[0]
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    graph["metadata"]["crossing_ids"] = ["X-FORGED"]
    graph_path.write_text(json.dumps(graph, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    codes = _codes(tampered)
    assert "crossing_declaration_mismatch" in codes


def test_tampered_task_rewrite_history_fails(tmp_path: Path) -> None:
    """A provenance rewrite history must match the saved graph metadata."""
    run = _generate_run(tmp_path, count=4)
    tampered = _copy_run(run, tmp_path, "task-history")
    records = _read_tasks(tampered)
    target = next(
        (record for record in records if record["provenance"].get("rewrite_history")), None
    )
    assert target is not None, "expected at least one rewritten task"
    target["provenance"]["rewrite_history"] = target["provenance"]["rewrite_history"][:-1]
    _write_tasks(tampered, records)
    codes = _codes(tampered)
    assert "rewrite_history_mismatch" in codes


def test_tampered_graph_rewrite_record_fails(tmp_path: Path) -> None:
    """A forged rewrite record in the saved graph must be detected."""
    run = _generate_run(tmp_path, count=4)
    tampered = _copy_run(run, tmp_path, "graph-history")
    graph_path = next(
        (
            path
            for path in sorted((tampered / "graphs").glob("*.json"))
            if json.loads(path.read_text(encoding="utf-8"))["metadata"].get("rewrite_history")
        ),
        None,
    )
    assert graph_path is not None, "expected at least one rewritten graph"
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    history = graph["metadata"].get("rewrite_history", [])
    assert history
    history[-1]["destination_graph_hash"] = "forged"
    graph["metadata"]["rewrite_history"] = history
    graph_path.write_text(json.dumps(graph, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    codes = _codes(tampered)
    assert codes & {
        "rewrite_record_invalid",
        "rewrite_terminal_hash_mismatch",
        "graph_hash_mismatch",
    }


def test_manifest_count_crosscheck_fails(tmp_path: Path) -> None:
    """Declared counts must match the saved tasks even with a valid self-hash."""
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "counts")
    manifest = _read_manifest(tampered)
    manifest["counts"]["accepted"] += 1
    _resign_manifest(tampered, manifest)
    assert "manifest_count_mismatch" in _codes(tampered)


def test_manifest_family_quota_crosscheck_fails(tmp_path: Path) -> None:
    """A forged quota declaration must be rejected even with a valid self-hash."""
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "quota")
    manifest = _read_manifest(tampered)
    manifest["family_quota"]["enabled"] = True
    manifest["family_quota"]["targets"] = {"branch": 99}
    _resign_manifest(tampered, manifest)
    assert "manifest_family_quota_mismatch" in _codes(tampered)


def test_manifest_diversity_crosscheck_fails(tmp_path: Path) -> None:
    """Declared topology counts are recomputed from the saved graphs."""
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, "diversity")
    manifest = _read_manifest(tampered)
    manifest["diversity"]["topology_distinct_graph_count"] += 1
    _resign_manifest(tampered, manifest)
    assert "manifest_diversity_mismatch" in _codes(tampered)


@pytest.mark.parametrize("role", ["glyph", "port", "edge", "junction"])
def test_missing_structured_id_fails(tmp_path: Path, role: str) -> None:
    run = _generate_run(tmp_path)
    tampered = _copy_run(run, tmp_path, f"missing-{role}")
    candidates = sorted((tampered / "diagrams").glob("*.svg"))
    changed = False
    for svg_path in candidates:
        root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
        for element in root.iter():
            if element.get("data-role") == role:
                element.attrib.pop("data-id", None)
                svg_path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
                changed = True
                break
        if changed:
            break
    assert changed
    codes = _codes(tampered)
    assert "svg_structure_invalid" in codes
