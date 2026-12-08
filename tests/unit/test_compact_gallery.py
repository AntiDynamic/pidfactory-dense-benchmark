from __future__ import annotations

import json
import runpy
from pathlib import Path

import pytest


def test_gallery_refuses_to_overwrite_existing_outputs(tmp_path: Path) -> None:
    generate = runpy.run_path("scripts/generate_compact_layout_gallery.py")["generate"]
    output = tmp_path / "existing"
    output.mkdir()
    marker = output / "preserve.txt"
    marker.write_text("existing evidence")
    with pytest.raises(FileExistsError):
        generate(output, seed=620, samples=1, max_attempts=1)
    assert marker.read_text() == "existing evidence"


@pytest.mark.parametrize(("samples", "attempts"), [(0, 1), (4, 1), (1, 0), (1, 9)])
def test_gallery_rejects_unbounded_requests(tmp_path: Path, samples: int, attempts: int) -> None:
    generate = runpy.run_path("scripts/generate_compact_layout_gallery.py")["generate"]
    with pytest.raises(ValueError):
        generate(tmp_path / "new", seed=620, samples=samples, max_attempts=attempts)
    assert not (tmp_path / "new").exists()


def test_native_raster_preserves_at_least_fourteen_pixel_source_text() -> None:
    width = runpy.run_path("scripts/generate_compact_layout_gallery.py")["_raster_width"]
    assert width(3000) == 3200
    assert width(6800) == 5600
    assert width(6801) * 17 / 6801 >= 14


@pytest.mark.integration
def test_manifest_survives_contact_sheet_failure(tmp_path: Path) -> None:
    generate = runpy.run_path("scripts/generate_compact_layout_gallery.py")["generate"]
    generate.__globals__["BANDS"] = (("small", 25),)
    generate.__globals__["ARCHITECTURES"] = ("separation_recovery",)

    def fail_sheet(*args: object) -> None:
        raise OSError("simulated contact sheet failure")

    generate.__globals__["_sheet"] = fail_sheet
    output = tmp_path / "run"
    with pytest.raises(OSError, match="contact sheet"):
        generate(output, seed=620, samples=1, max_attempts=1)
    manifest = json.loads((output / "manifest.json").read_text())
    assert manifest["accepted_pairs"] == 1
    assert manifest["records"][0]["semantic_graph_equal"]
