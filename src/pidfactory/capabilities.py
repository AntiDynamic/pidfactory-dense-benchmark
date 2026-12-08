"""Capability labels and conservative links to executable question families.

Capability labels describe the evidence/operation a task is intended to probe;
they are not claims that a single task isolates that capability.
"""

from __future__ import annotations

from dataclasses import dataclass

from pidfactory.domain.schema import PatternId, QuestionFamily


@dataclass(frozen=True)
class Capability:
    id: str
    name: str
    description: str
    families: tuple[QuestionFamily, ...]


CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        "symbol_recognition",
        "Symbol recognition",
        "Identify a depicted component symbol.",
        (QuestionFamily.COUNT,),
    ),
    Capability(
        "text_recognition",
        "Text recognition",
        "Read a printed component tag.",
        (QuestionFamily.TAG,),
    ),
    Capability(
        "text_symbol_binding",
        "Text-symbol binding",
        "Bind a tag to the correct component.",
        (QuestionFamily.TAG, QuestionFamily.INSTRUMENT, QuestionFamily.CONTROL),
    ),
    Capability(
        "line_type_discrimination",
        "Line-type discrimination",
        "Distinguish process, measurement, and control edges.",
        (QuestionFamily.INSTRUMENT, QuestionFamily.CONTROL, QuestionFamily.PATH),
    ),
    Capability(
        "crossing_junction_discrimination",
        "Crossing and junction discrimination",
        "Distinguish a joined junction from an unconnected crossing.",
        (QuestionFamily.CROSSING,),
    ),
    Capability(
        "direct_connectivity",
        "Direct connectivity",
        "Determine whether a single process pipe directly joins two components.",
        (QuestionFamily.DIRECT,),
    ),
    Capability(
        "directional_reasoning",
        "Directional reasoning",
        "Follow drawn direction for upstream/downstream or reachability.",
        (QuestionFamily.PATH, QuestionFamily.TAG),
    ),
    Capability(
        "multi_hop_connectivity",
        "Multi-hop connectivity",
        "Trace a process route over multiple edges.",
        (QuestionFamily.PATH,),
    ),
    Capability(
        "branch_reasoning",
        "Branch and alternative-route reasoning",
        "Compare branches or reason over alternatives.",
        (QuestionFamily.BRANCH, QuestionFamily.BYPASS),
    ),
    Capability(
        "constrained_reachability",
        "Constrained reachability",
        "Determine reachability while avoiding specified nodes.",
        (QuestionFamily.BYPASS, QuestionFamily.BRANCH),
    ),
    Capability(
        "instrument_control_tracing",
        "Instrument and control tracing",
        "Trace measurement and control associations.",
        (QuestionFamily.INSTRUMENT, QuestionFamily.CONTROL),
    ),
    Capability(
        "compositional_logic",
        "Compositional logical reasoning",
        "Combine multiple graph constraints in one operation.",
        (QuestionFamily.BRANCH,),
    ),
    Capability(
        "counterfactual_reasoning",
        "Counterfactual reasoning",
        "Update a graph-derived answer after a controlled topology change.",
        (QuestionFamily.BYPASS,),
    ),
    Capability(
        "layout_invariance",
        "Layout invariance",
        "Preserve task semantics across a changed layout.",
        tuple(QuestionFamily),
    ),
    Capability(
        "distractor_resistance",
        "Distractor resistance",
        "Ignore irrelevant components with similar visual features.",
        (QuestionFamily.TAG, QuestionFamily.INSTRUMENT, QuestionFamily.CONTROL),
    ),
)

CAPABILITY_BY_ID = {item.id: item for item in CAPABILITIES}

PATTERNS_BY_CAPABILITY: dict[str, tuple[PatternId, ...]] = {
    "symbol_recognition": (PatternId.TRANSFER, PatternId.MEASUREMENT_CONTROL),
    "text_recognition": (PatternId.TRANSFER, PatternId.MULTI_STAGE),
    "text_symbol_binding": (PatternId.MEASUREMENT_CONTROL, PatternId.PARALLEL_EQUIPMENT),
    "line_type_discrimination": (PatternId.MEASUREMENT_CONTROL,),
    "crossing_junction_discrimination": (PatternId.CROSSING, PatternId.SPLIT_MERGE),
    "direct_connectivity": (PatternId.TRANSFER, PatternId.SPLIT_MERGE),
    "directional_reasoning": (PatternId.MULTI_STAGE, PatternId.TRANSFER),
    "multi_hop_connectivity": (PatternId.MULTI_STAGE, PatternId.SERIAL_CHAIN),
    "branch_reasoning": (PatternId.SPLIT_MERGE, PatternId.PARALLEL_EQUIPMENT),
    "constrained_reachability": (
        PatternId.BYPASS,
        PatternId.EXCHANGER_BYPASS,
        PatternId.SERIAL_CHAIN,
    ),
    "instrument_control_tracing": (PatternId.MEASUREMENT_CONTROL,),
    "compositional_logic": (
        PatternId.SPLIT_MERGE,
        PatternId.PARALLEL_EQUIPMENT,
        PatternId.SHARED_PARALLEL,
        PatternId.NESTED_NETWORK,
    ),
    "counterfactual_reasoning": (PatternId.BYPASS, PatternId.EXCHANGER_BYPASS),
    "layout_invariance": tuple(PatternId),
    "distractor_resistance": (PatternId.PARALLEL_EQUIPMENT, PatternId.MEASUREMENT_CONTROL),
}

# Executable operations the current implementation can actually target. An
# empty entry means the taxonomy item is documented but not generatable.
PROGRAMS_BY_CAPABILITY: dict[str, tuple[str, ...]] = {
    "symbol_recognition": ("count_components",),
    "text_recognition": ("tag_of_process_predecessor",),
    "text_symbol_binding": (
        "tag_of_process_predecessor",
        "measurement_target",
        "control_signal_source",
    ),
    "line_type_discrimination": ("measurement_target", "control_signal_source"),
    "crossing_junction_discrimination": ("marker_has_junction",),
    "direct_connectivity": ("direct_process_connection",),
    "directional_reasoning": (
        "tag_of_process_predecessor",
        "reachable_process",
        "shortest_process_route_length",
    ),
    "multi_hop_connectivity": (
        "shortest_process_route_length",
        "count_type_on_unique_process_route",
        "ordered_equipment_on_unique_process_route",
    ),
    "branch_reasoning": ("outgoing_process_degree", "compare_branch_route_lengths"),
    "constrained_reachability": (
        "exists_path_avoiding",
        "reachable_requiring_avoiding",
        "multi_constraint_route_exists",
        "count_constrained_process_routes",
    ),
    "instrument_control_tracing": ("measurement_target", "control_signal_source"),
    "compositional_logic": (
        "compare_branch_route_lengths",
        "reachable_requiring_avoiding",
        "multi_constraint_route_exists",
        "count_constrained_process_routes",
        "component_on_every_process_route",
    ),
    "counterfactual_reasoning": ("exists_path_avoiding",),
    "layout_invariance": (),
    "distractor_resistance": (),
}

PRIORITY_CAPABILITIES = (
    "crossing_junction_discrimination",
    "directional_reasoning",
    "multi_hop_connectivity",
    "constrained_reachability",
    "compositional_logic",
    "counterfactual_reasoning",
    "layout_invariance",
)


def capability_ids_for_task(family: QuestionFamily, program: str) -> tuple[str, ...]:
    """Return conservative labels supported by current family/program semantics."""
    by_family = {
        QuestionFamily.COUNT: ("symbol_recognition",),
        QuestionFamily.TAG: ("text_recognition", "text_symbol_binding", "directional_reasoning"),
        QuestionFamily.DIRECT: ("direct_connectivity",),
        QuestionFamily.PATH: ("directional_reasoning",),
        QuestionFamily.BYPASS: ("constrained_reachability",),
        QuestionFamily.BRANCH: ("branch_reasoning",),
        QuestionFamily.INSTRUMENT: (
            "line_type_discrimination",
            "text_symbol_binding",
            "instrument_control_tracing",
        ),
        QuestionFamily.CONTROL: (
            "line_type_discrimination",
            "text_symbol_binding",
            "instrument_control_tracing",
        ),
        QuestionFamily.CROSSING: ("crossing_junction_discrimination",),
    }
    labels = list(by_family[family])
    if program == "compare_branch_route_lengths" and "compositional_logic" not in labels:
        labels.append("compositional_logic")
    if program == "shortest_process_route_length":
        labels.append("multi_hop_connectivity")
    if (
        program
        in {
            "reachable_requiring_avoiding",
            "multi_constraint_route_exists",
            "count_constrained_process_routes",
            "component_on_every_process_route",
        }
        and "compositional_logic" not in labels
    ):
        labels.append("compositional_logic")
    if (
        program
        in {
            "count_type_on_unique_process_route",
            "ordered_equipment_on_unique_process_route",
        }
        and "multi_hop_connectivity" not in labels
    ):
        labels.append("multi_hop_connectivity")
    return tuple(labels)
