from __future__ import annotations

from itertools import pairwise
from typing import Any

import pytest

from pidfactory.canonical import canonical_hash
from pidfactory.domain.industrial_network import build_industrial_region_network_v4
from pidfactory.layout.industrial_floorplan import compact_region_floorplan
from pidfactory.validate import validate_graph


def build(profile: str = "legacy", seed: int = 20261205) -> Any:
    return build_industrial_region_network_v4(
        seed,
        target_components=50,
        architecture="separation_recovery",
        layout_profile=profile,
    )


def test_default_layout_remains_identical_to_explicit_legacy() -> None:
    default = build_industrial_region_network_v4(
        20261205, target_components=50, architecture="separation_recovery"
    )
    assert default.model_dump() == build().model_dump()
    assert canonical_hash(default.model_dump(mode="json")) == (
        "02da95e138852919f53f90f7f2941fecdaaabf29927952c59a1b59f3283d41d4"
    )


def test_compact_layout_preserves_semantics_and_reduces_canvas() -> None:
    legacy, compact = build(), build("compact_v1")
    assert legacy.canonical_dict() == compact.canonical_dict()
    assert validate_graph(compact).ok
    old, new = legacy.metadata["grid"], compact.metadata["grid"]
    assert new["canvas_width_hint"] * new["canvas_height_hint"] < (
        old["canvas_width_hint"] * old["canvas_height_hint"] * 0.9
    )
    assert compact.model_dump() == build("compact_v1").model_dump()
    for x, y in compact.metadata["layout_hints"].values():
        assert 0 < x < new["canvas_width_hint"]
        assert 0 < y < new["canvas_height_hint"]


@pytest.mark.parametrize("count", (25, 50, 100, 150))
def test_compact_layout_keeps_typed_graph_at_all_scales(count: int) -> None:
    graph = build_industrial_region_network_v4(
        627 + count,
        target_components=count,
        architecture="pump_distribution",
        layout_profile="compact_v1",
    )
    assert len(graph.components) == count
    assert validate_graph(graph).ok


def test_invalid_layout_profile_fails_explicitly() -> None:
    with pytest.raises(ValueError, match="layout_profile"):
        build("unknown")


def test_compact_grid_reports_effective_width_and_row_pitch() -> None:
    graph = build_industrial_region_network_v4(
        620, target_components=100, architecture="separation_recovery", layout_profile="compact_v1"
    )
    grid = graph.metadata["grid"]
    assert grid["cell_width"] == max(grid["column_widths"])
    centers = grid["row_centers"]
    assert grid["row_height"] == max(b - a for a, b in pairwise(centers))


def test_floorplan_sizes_columns_from_their_own_regions() -> None:
    plan = compact_region_floorplan((3, 8, 7, 2), (2, 1, 2, 1), (1, 0, 2, 0))
    # Serpentine order puts regions 0/3 in column 0 and 1/2 in column 1.
    assert plan.column_widths == (980.0, 1780.0)
    assert plan.row_centers[1] > plan.row_centers[0]


@pytest.mark.parametrize(
    ("lengths", "branches", "stacks"),
    [((), (), ()), ((1,), (1, 2), (1,)), ((0,), (1,), (0,)), ((1,), (1,), (-1,))],
)
def test_floorplan_rejects_invalid_extents(lengths: Any, branches: Any, stacks: Any) -> None:
    with pytest.raises(ValueError):
        compact_region_floorplan(lengths, branches, stacks)
