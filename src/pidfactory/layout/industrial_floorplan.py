"""Content-sized deterministic region placement, independent of process semantics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RegionFloorplan:
    column_widths: tuple[float, ...]
    row_centers: tuple[float, ...]
    canvas_width: int
    canvas_height: int


def compact_region_floorplan(
    lengths: tuple[int, ...],
    branches: tuple[int, ...],
    instrument_stacks: tuple[int, ...],
    *,
    columns: int = 2,
) -> RegionFloorplan:
    """Reserve actual branch, instrument and side-draw bands for each row.

    Equipment pitch is unchanged. Each physical column is sized by its own
    modules, rather than imposing the longest module on the entire drawing.
    Row clearance includes three stacked signal lanes and a side product below
    the lowest process branch. No graph or random stream is modified.
    """
    if not lengths or not (len(lengths) == len(branches) == len(instrument_stacks)):
        raise ValueError("region extent arrays must be nonempty and have equal lengths")
    if columns < 1 or any(n < 1 for n in (*lengths, *branches)):
        raise ValueError("columns, lengths and branches must be positive")
    if any(n < 0 for n in instrument_stacks):
        raise ValueError("instrument stacks cannot be negative")
    widths = [0.0] * columns
    row_count = (len(lengths) + columns - 1) // columns
    tops, bottoms = [0.0] * row_count, [0.0] * row_count
    for region, (length, count, stack) in enumerate(
        zip(lengths, branches, instrument_stacks, strict=True)
    ):
        row, slot = divmod(region, columns)
        column = slot if row % 2 == 0 else columns - 1 - slot
        widths[column] = max(widths[column], 500.0 + length * 160.0)
        half_band = (count - 1) * 120.0
        signal_band = 110.0 + max(0, stack - 1) * 78.0 if stack else 0.0
        tops[row] = max(tops[row], half_band + max(150.0, signal_band + 80.0))
        bottoms[row] = max(bottoms[row], half_band + 220.0)
    centers: list[float] = []
    cursor = 100.0
    for top, bottom in zip(tops, bottoms, strict=True):
        centers.append(cursor + top)
        cursor += top + bottom + 120.0
    return RegionFloorplan(
        tuple(widths), tuple(centers), int(350 + sum(widths) + 500), int(cursor + 100)
    )
