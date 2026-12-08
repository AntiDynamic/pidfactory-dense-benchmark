"""Exact answerability over an explicitly bounded intervention completion set."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from io import BytesIO
from itertools import combinations, product
from math import ceil, floor
from typing import Any

from PIL import Image, ImageDraw

from pidfactory.domain.interventions import ReachabilityInterventionFamily
from pidfactory.layout.framing import ViewBox
from pidfactory.layout.geometry import GeometryIR


class AnswerabilityStatus(StrEnum):
    """Whether the declared visible evidence fixes a unique answer."""

    DETERMINATE = "determinate"
    UNDERDETERMINED = "underdetermined"
    INFEASIBLE = "infeasible"


@dataclass(frozen=True)
class FeasibleCompletion:
    """One complete hidden-state assignment and its graph-oracle answer."""

    state: tuple[bool, ...]
    assignment: dict[str, bool]
    answer: Any


@dataclass(frozen=True)
class AnswerabilityAssessment:
    """Finite proof result over all declared completions."""

    status: AnswerabilityStatus
    observed: dict[str, bool]
    hidden_variables: tuple[str, ...]
    completions: tuple[FeasibleCompletion, ...]
    answer: Any | None
    witness_answers: tuple[FeasibleCompletion, FeasibleCompletion] | None
    proof_method: str = "exhaustive_intervention_state_enumeration"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "observed": self.observed,
            "hidden_variables": list(self.hidden_variables),
            "completion_count": len(self.completions),
            "completions": [
                {
                    "assignment": item.assignment,
                    "answer": item.answer,
                }
                for item in self.completions
            ],
            "answer": self.answer,
            "witness_answers": (
                [
                    {"assignment": item.assignment, "answer": item.answer}
                    for item in self.witness_answers
                ]
                if self.witness_answers
                else None
            ),
            "proof_method": self.proof_method,
        }


@dataclass(frozen=True)
class PixelMask:
    """Half-open pixel rectangle used to hide a declared edge's raster evidence."""

    left: int
    top: int
    right: int
    bottom: int

    def to_dict(self) -> dict[str, int]:
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
        }


@dataclass(frozen=True)
class MinimalEvidenceCertificate:
    """All inclusion-minimal observed-variable sets that fix one response."""

    actual_state: dict[str, bool]
    answer: Any
    minimal_subsets: tuple[dict[str, bool], ...]
    examined_subsets: int
    proof_method: str = "exhaustive_evidence_subset_enumeration"

    def to_dict(self) -> dict[str, Any]:
        return {
            "actual_state": self.actual_state,
            "answer": self.answer,
            "minimal_sufficient_subsets": list(self.minimal_subsets),
            "examined_subsets": self.examined_subsets,
            "proof_method": self.proof_method,
        }


def edge_pixel_mask(
    geometry: GeometryIR,
    edge_id: str,
    view_box: ViewBox,
    *,
    image_width: int,
    image_height: int,
    padding_px: int = 12,
) -> PixelMask:
    """Find a conservative raster mask covering one edge and its arrowheads."""
    if image_width <= 0 or image_height <= 0 or padding_px < 0:
        raise ValueError("image dimensions must be positive and mask padding non-negative")
    route = geometry.routes.get(edge_id)
    if route is None or len(route) < 2:
        raise ValueError(f"geometry has no route for intervention edge {edge_id}")
    if view_box.width <= 0 or view_box.height <= 0:
        raise ValueError("viewBox dimensions must be positive")
    pixel_points = tuple(
        (
            (point.x - view_box.x) * image_width / view_box.width,
            (point.y - view_box.y) * image_height / view_box.height,
        )
        for point in route
    )
    left = max(0, floor(min(x for x, _ in pixel_points)) - padding_px)
    top = max(0, floor(min(y for _, y in pixel_points)) - padding_px)
    right = min(image_width, ceil(max(x for x, _ in pixel_points)) + padding_px + 1)
    bottom = min(image_height, ceil(max(y for _, y in pixel_points)) + padding_px + 1)
    if left >= right or top >= bottom:
        raise ValueError(f"edge {edge_id} has an empty pixel mask")
    return PixelMask(left, top, right, bottom)


def mask_png_region(
    png_bytes: bytes,
    mask: PixelMask,
    *,
    fill: tuple[int, int, int] = (190, 196, 205),
) -> bytes:
    """Apply a visible, opaque neutral mask to a PNG region."""
    with Image.open(BytesIO(png_bytes)) as source:
        image = source.convert("RGB")
    if not (0 <= mask.left < mask.right <= image.width):
        raise ValueError("pixel mask horizontal bounds are outside the image")
    if not (0 <= mask.top < mask.bottom <= image.height):
        raise ValueError("pixel mask vertical bounds are outside the image")
    ImageDraw.Draw(image).rectangle(
        (mask.left, mask.top, mask.right - 1, mask.bottom - 1),
        fill=fill,
    )
    output = BytesIO()
    image.save(output, format="PNG", optimize=False)
    return output.getvalue()


def visible_pixels_equal(
    first_png: bytes, second_png: bytes, first_mask: PixelMask, second_mask: PixelMask
) -> bool:
    """Check exact equality of all visible pixels outside identical mask bounds."""
    if first_mask != second_mask:
        return False
    with (
        Image.open(BytesIO(first_png)) as first_source,
        Image.open(BytesIO(second_png)) as second_source,
    ):
        first = first_source.convert("RGB")
        second = second_source.convert("RGB")
    if first.size != second.size:
        return False
    mask = first_mask
    if not (0 <= mask.left < mask.right <= first.width):
        return False
    if not (0 <= mask.top < mask.bottom <= first.height):
        return False
    regions = (
        (0, 0, mask.left, first.height),
        (mask.right, 0, first.width, first.height),
        (mask.left, 0, mask.right, mask.top),
        (mask.left, mask.bottom, mask.right, first.height),
    )
    return all(first.crop(region).tobytes() == second.crop(region).tobytes() for region in regions)


def assess_family_answerability(
    family: ReachabilityInterventionFamily,
    *,
    observed: dict[str, bool],
    hidden_variables: tuple[str, ...],
    allowed_states: tuple[tuple[bool, ...], ...] | None = None,
) -> AnswerabilityAssessment:
    """Exhaustively assess a question over a declared finite family of worlds.

    ``observed`` and ``hidden_variables`` must partition the family variables.
    The result is exact only within that intervention completion space.
    """
    names = family.variable_names or tuple(
        chr(65 + i) for i in range(len(family.variable_edge_ids))
    )
    return assess_response_table_answerability(
        {variant.state: variant.expected_answer for variant in family.variants},
        variable_names=names,
        observed=observed,
        hidden_variables=hidden_variables,
        allowed_states=allowed_states,
    )


def _response_key(value: Any) -> str:
    """Return a type-preserving key for a JSON-compatible structured response."""
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as error:
        raise ValueError("answerability responses must be finite JSON-compatible values") from error


def _validate_state_space(
    answer_by_state: Mapping[tuple[bool, ...], Any], variable_names: tuple[str, ...]
) -> set[tuple[bool, ...]]:
    if not isinstance(variable_names, tuple) or any(
        not isinstance(name, str) for name in variable_names
    ):
        raise ValueError("variable_names must be a tuple of strings")
    if len(variable_names) > 6:
        raise ValueError("answerability enumeration is bounded to six binary variables")
    if len(set(variable_names)) != len(variable_names) or any(not name for name in variable_names):
        raise ValueError("variable names must be unique, non-empty strings")
    expected = set(product((False, True), repeat=len(variable_names)))
    for state, answer in answer_by_state.items():
        if (
            not isinstance(state, tuple)
            or len(state) != len(variable_names)
            or any(type(value) is not bool for value in state)
        ):
            raise ValueError("state keys must contain one Boolean value per variable")
        _response_key(answer)
    if set(answer_by_state) != expected:
        raise ValueError("answerability requires one response for every binary state")
    return expected


def assess_response_table_answerability(
    answer_by_state: Mapping[tuple[bool, ...], Any],
    *,
    variable_names: tuple[str, ...],
    observed: dict[str, bool],
    hidden_variables: tuple[str, ...],
    allowed_states: tuple[tuple[bool, ...], ...] | None = None,
) -> AnswerabilityAssessment:
    """Exhaustively assess scalar or structured responses over binary completions.

    The complete response table is authoritative. This supports route counts,
    tag sequences, sets serialized as arrays, and other JSON answer values in
    addition to Boolean reachability.
    """
    all_states = _validate_state_space(answer_by_state, variable_names)
    names = variable_names
    if set(observed) & set(hidden_variables):
        raise ValueError("a variable cannot be both observed and hidden")
    if set(observed) | set(hidden_variables) != set(names):
        raise ValueError("observed and hidden variables must partition the family variables")
    if any(type(value) is not bool for value in observed.values()):
        raise ValueError("observed intervention values must be Boolean")
    if not isinstance(hidden_variables, tuple) or any(
        not isinstance(name, str) for name in hidden_variables
    ):
        raise ValueError("hidden_variables must be a tuple of variable names")
    if len(set(hidden_variables)) != len(hidden_variables):
        raise ValueError("hidden variable names must be unique")
    if allowed_states is not None:
        if any(
            not isinstance(state, tuple)
            or len(state) != len(names)
            or any(type(value) is not bool for value in state)
            for state in allowed_states
        ):
            raise ValueError(
                "allowed completion states must be Boolean tuples of the declared width"
            )
        if len(set(allowed_states)) != len(allowed_states):
            raise ValueError("allowed completion states must be unique")
    feasible_states = set(allowed_states) if allowed_states is not None else all_states
    if not feasible_states.issubset(all_states):
        raise ValueError("allowed completion states must belong to the validated family")

    completions: list[FeasibleCompletion] = []
    for state in sorted(feasible_states):
        assignment = dict(zip(names, state, strict=True))
        if all(assignment[name] is value for name, value in observed.items()):
            completions.append(FeasibleCompletion(state, assignment, answer_by_state[state]))

    if not completions:
        return AnswerabilityAssessment(
            AnswerabilityStatus.INFEASIBLE,
            dict(observed),
            hidden_variables,
            (),
            None,
            None,
        )
    answer_keys = {_response_key(item.answer) for item in completions}
    if len(answer_keys) == 1:
        answer = completions[0].answer
        return AnswerabilityAssessment(
            AnswerabilityStatus.DETERMINATE,
            dict(observed),
            hidden_variables,
            tuple(completions),
            answer,
            None,
        )
    first = completions[0]
    first_key = _response_key(first.answer)
    second = next(item for item in completions if _response_key(item.answer) != first_key)
    return AnswerabilityAssessment(
        AnswerabilityStatus.UNDERDETERMINED,
        dict(observed),
        hidden_variables,
        tuple(completions),
        None,
        (first, second),
    )


def minimal_sufficient_evidence(
    answer_by_state: Mapping[tuple[bool, ...], Any],
    *,
    variable_names: tuple[str, ...],
    actual_state: tuple[bool, ...],
) -> MinimalEvidenceCertificate:
    """Find every inclusion-minimal observed subset fixing the actual response.

    Exhaustively enumerates all subsets of the declared binary visual variables
    and all compatible completions. A certificate is exact only for this finite
    state table.
    """
    all_states = _validate_state_space(answer_by_state, variable_names)
    if len(actual_state) != len(variable_names) or any(
        type(value) is not bool for value in actual_state
    ):
        raise ValueError("actual_state must contain one Boolean value per variable")
    if actual_state not in all_states:
        raise ValueError("actual_state is outside the declared binary state space")

    actual_assignment = dict(zip(variable_names, actual_state, strict=True))
    minimal: list[tuple[frozenset[str], dict[str, bool]]] = []
    for size in range(len(variable_names) + 1):
        for selected in combinations(variable_names, size):
            selected_set = frozenset(selected)
            if any(existing.issubset(selected_set) for existing, _ in minimal):
                continue
            matching = [
                state
                for state in all_states
                if all(
                    state[variable_names.index(name)] is actual_assignment[name]
                    for name in selected
                )
            ]
            responses = {_response_key(answer_by_state[state]) for state in matching}
            if len(responses) == 1:
                minimal.append(
                    (
                        selected_set,
                        {name: actual_assignment[name] for name in selected},
                    )
                )
    return MinimalEvidenceCertificate(
        actual_assignment,
        answer_by_state[actual_state],
        tuple(assignment for _, assignment in minimal),
        1 << len(variable_names),
    )
