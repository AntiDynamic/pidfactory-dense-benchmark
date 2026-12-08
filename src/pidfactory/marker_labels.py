"""Answer-neutral visible labels for generated junction and crossing markers."""

from __future__ import annotations

from pidfactory.canonical import canonical_hash
from pidfactory.domain.schema import DiagramGraph


def neutralize_marker_labels(graph: DiagramGraph, seed: int) -> DiagramGraph:
    """Assign coordinate-independent marker labels from one shared neutral space."""
    raw_crossings = graph.metadata.get("crossing_ids", [])
    crossing_ids = (
        [value for value in raw_crossings if isinstance(value, str)]
        if isinstance(raw_crossings, list)
        else []
    )
    already_neutral = graph.metadata.get("marker_label_scheme") in {
        "diagnostic_neutral_v1",
        "neutral_all_profiles_v2",
    }
    neutral_crossings = {
        marker_id
        for marker_id in crossing_ids
        if already_neutral and marker_id.startswith("M-") and marker_id[2:].isdigit()
    }
    marker_ids = [
        *([] if already_neutral else (junction.id for junction in graph.junctions)),
        *(marker_id for marker_id in crossing_ids if marker_id not in neutral_crossings),
    ]
    if not marker_ids:
        return graph

    assigned: dict[str, str] = {}
    used_suffixes: set[int] = {
        int(junction.tag.split("-")[1])
        for junction in graph.junctions
        if already_neutral and junction.tag.startswith("M-") and junction.tag[2:].isdigit()
    }
    used_suffixes.update(int(marker_id[2:]) for marker_id in neutral_crossings)
    assigned.update({marker_id: marker_id for marker_id in neutral_crossings})
    ordered_ids = sorted(
        marker_ids,
        key=lambda marker_id: canonical_hash(
            {"seed": seed, "graph": graph.id, "marker": marker_id}
        ),
    )
    for marker_id in ordered_ids:
        digest = canonical_hash(
            {"seed": seed, "graph": graph.id, "marker": marker_id, "purpose": "neutral-tag"}
        )
        suffix = 1000 + int(digest[:12], 16) % 9000
        while suffix in used_suffixes:
            suffix = 1000 + (suffix - 999) % 9000
        used_suffixes.add(suffix)
        assigned[marker_id] = f"M-{suffix}"

    metadata = {**graph.metadata, "marker_label_scheme": "diagnostic_neutral_v1"}
    if crossing_ids:
        metadata["crossing_ids"] = [assigned[marker_id] for marker_id in crossing_ids]
    return graph.model_copy(
        update={
            "junctions": graph.junctions
            if already_neutral
            else tuple(
                junction.model_copy(update={"tag": assigned[junction.id]})
                for junction in graph.junctions
            ),
            "metadata": metadata,
        }
    )
