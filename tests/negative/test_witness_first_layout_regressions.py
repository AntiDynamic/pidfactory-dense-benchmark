"""Saved witness-first routing failures remain regression fixtures."""

from __future__ import annotations

import pytest

from pidfactory.advanced_synthesis import synthesize_witness_first_route_family
from pidfactory.domain.composition import WitnessFirstSpec
from pidfactory.layout.routing import build_geometry


@pytest.mark.slow
def test_seed_711_sibling_branches_do_not_gain_an_extra_endpoint_join() -> None:
    seed = 711
    example = synthesize_witness_first_route_family(
        5000 + seed,
        WitnessFirstSpec(
            route_count=9,
            min_equipment_count=24,
            max_equipment_count=30,
            min_parallel_depth=2,
            max_parallel_depth=4,
            seed=seed,
        ),
    )
    geometry = build_geometry(example.graph, svg_width=5000, svg_height=1000, font_size=26)

    assert not geometry.diagnostics["hard_conflict_edges"]
    assert geometry.routes["L026"] != geometry.routes["L031"]
