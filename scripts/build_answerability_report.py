"""Build exact graph-completion answerability examples for A AND (B OR C)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pidfactory.answerability import assess_family_answerability
from pidfactory.domain.interventions import (
    AllOf,
    AnyOf,
    VariableGate,
    make_dependency_intervention_family,
)


def build_report(seed: int) -> dict[str, object]:
    """Evaluate three contexts that hide the same B connection."""
    expression = AllOf((VariableGate("A"), AnyOf((VariableGate("B"), VariableGate("C")))))
    family = make_dependency_intervention_family(expression, seed=seed)
    cases = (
        ("hidden_B_pivotal", {"A": True, "C": False}, ("B",)),
        ("hidden_B_irrelevant_shared_off", {"A": False, "C": False}, ("B",)),
        ("hidden_B_irrelevant_C_on", {"A": True, "C": True}, ("B",)),
    )
    return {
        "seed": seed,
        "family_expression": family.expression,
        "question": family.variants[0].question.prompt,
        "method": "exhaustive enumeration of graph-oracle-validated family states",
        "cases": [
            {
                "case_id": name,
                **assess_family_answerability(
                    family, observed=observed, hidden_variables=hidden
                ).to_dict(),
            }
            for name, observed, hidden in cases
        ],
        "limitations": [
            "This certifies graph-level uncertainty over this finite direction-intervention family.",
            "No masked PNGs are generated here; visually equivalent hidden-state renderings are not yet certified.",
            "No model has been evaluated on these cases.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=23)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    report = build_report(args.seed)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote finite completion proof cases to {args.out}")


if __name__ == "__main__":
    main()
