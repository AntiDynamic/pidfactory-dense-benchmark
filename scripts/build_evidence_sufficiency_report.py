"""Build exact minimal-evidence certificates for a graph-validated family."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pidfactory.answerability import minimal_sufficient_evidence
from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
)


def build_report(seed: int) -> dict[str, object]:
    """Enumerate the context-specific minimal evidence for A AND (B OR C)."""
    expression = AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C")))))
    family = make_dependency_intervention_family(expression, seed=seed)
    names = family.variable_names
    responses = {variant.state: variant.expected_answer for variant in family.variants}
    states = [
        {
            "state": list(state),
            **minimal_sufficient_evidence(
                responses,
                variable_names=names,
                actual_state=state,
            ).to_dict(),
        }
        for state in sorted(responses)
    ]
    return {
        "schema_version": "evidence_sufficiency_v1",
        "seed": seed,
        "family_expression": family.expression,
        "question": family.variants[0].question.prompt,
        "response_source": "graph-oracle-validated_intervention_variants",
        "variables": list(names),
        "state_count": len(states),
        "proof_scope": "all binary completions in this finite family",
        "states": states,
        "limitations": [
            "Certificates concern only the declared intervention variables and graph question.",
            "This report is a graph-level proof artifact, not a model answerability result.",
            "Rendered pixel equivalence for hidden-state variants is assessed separately.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(build_report(args.seed), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote evidence-sufficiency certificates to {args.out}")


if __name__ == "__main__":
    main()
