"""Deterministic aspect-ratio grid selection used by supported VLM adapters."""

from __future__ import annotations


def internvl_grid(
    width: int,
    height: int,
    *,
    image_size: int = 448,
    max_num: int = 4,
) -> tuple[int, int]:
    """Port InternVL's documented closest-aspect grid selection."""
    if width <= 0 or height <= 0 or image_size <= 0 or max_num <= 0:
        raise ValueError("image dimensions and tile limits must be positive")
    aspect = width / height
    ratios = {
        (columns, rows)
        for count in range(1, max_num + 1)
        for columns in range(1, count + 1)
        for rows in range(1, count + 1)
        if 1 <= columns * rows <= max_num
    }
    ordered = sorted(ratios, key=lambda ratio: ratio[0] * ratio[1])
    target = (1, 1)
    best_difference = float("inf")
    for ratio in ordered:
        difference = abs(aspect - ratio[0] / ratio[1])
        if difference < best_difference:
            best_difference = difference
            target = ratio
        elif difference == best_difference and width * height > (
            0.5 * image_size * image_size * ratio[0] * ratio[1]
        ):
            target = ratio
    return target
