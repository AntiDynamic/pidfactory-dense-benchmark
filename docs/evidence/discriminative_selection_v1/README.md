# Discriminative task selection study v1

This report compares greedy selection of graph questions that distinguish
registered deterministic solvers with uniform random selection at equal budgets.
It is a generator and scoring-method study; it contains no vision-language model
or human predictions.

## Reproduction

```bash
uv run python scripts/run_discriminative_selection_study.py \
  --out docs/evidence/discriminative_selection_v1/report.json \
  --seed-count 6 \
  --repetitions 100
```

The candidate pool contains 34 graph families and 400 questions. Thirty families
come from five recursive series/parallel dependency structures across six seeds.
Four additional families use the saved, visually validated advanced composition
graphs and their executable interacting-constraint questions. Each selection is
capped at one task per graph family. Random coverage is summarized across 100
fixed-seed repetitions at each budget.

## Observed result

The registered solver set has 14 distinguishable pairs in this candidate pool.
Greedy selection covers all 14 with four tasks. Random selection covers a mean
of 82.5% at budget 4 (range 57.1–92.9%), 87.6% at budget 8, 88.8% at budget 12,
and 90.2% at budget 16. Random runs reached full coverage at some budgets, so
the result is an efficiency difference for this pool, not a claim that random
selection cannot find the same coverage.

## Limits

- The alternatives are a small declared set of deterministic solvers; real
  model behavior can be noisy, mixed, or absent from this set.
- Coverage means that two registered solvers predict different normalized
  answers on at least one selected question.
- Selection is a deterministic greedy heuristic, not a globally optimal set
  cover solution.
- The study establishes no claim about model accuracy, internal reasoning,
  human answerability, or generalization beyond these candidate families.
- The four advanced graph families have separate PNG/SVG and visual-validation
  artifacts under `advanced_composition_v1/`.
