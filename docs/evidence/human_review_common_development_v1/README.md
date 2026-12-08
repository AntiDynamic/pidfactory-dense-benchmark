# Blinded human review package

Prepared from `research_v4_common_development_20261203` with seed `20261204` using `pidfactory blind-review-export`.

- Review items: 101 (96 main tasks plus 5 layout variants)
- Contents: neutral review IDs, PNGs, questions, answer types and instructions
- Excluded: reference answers, graph structures, intervention state labels and oracle certificates
- Independent human responses: not collected

The private mapping is stored at `runs/research_v4_common_development_owner_mapping.private.json` and is git-ignored. Keep it out of any reviewer distribution. Each image has a SHA-256 in `questions.csv`; reviewers should return their answer, a short visible-evidence citation, readability, and one of answer/abstain/illegible/ambiguous.
