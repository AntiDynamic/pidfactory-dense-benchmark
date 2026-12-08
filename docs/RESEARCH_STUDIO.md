# Offline research studio

The studio builder creates a local interactive viewer from the advanced
diagnostic candidate, its private owner mapping, and the archived six-model
aggregate report. It makes no network or model calls.

## Build and open

From the repository root, create the advanced candidate if it is not already
present, then build the studio:

```bash
uv run python scripts/assemble_advanced_diagnostic_v1.py
uv run python scripts/build_research_studio.py
python -m http.server 8765 --directory runs/research_studio_v1
```

Open `http://127.0.0.1:8765` in a browser. The HTTP server is needed because the
page loads its local JSON and image files with `fetch`.

The output is written to ignored `runs/research_studio_v1/`. It contains the
answer key and provenance from
`runs/advanced_diagnostic_v1_owner_key.private.json`. Keep the directory local;
do not publish it or upload it as an answer-free model package.

## Included views

- Filter the actual 63 candidate tasks by capability and split.
- Inspect each saved PNG and question, then reveal the reference answer.
- Browse records grouped in the same intervention family.
- Inspect source validation and the three masked-evidence certificates.
- View actual historical aggregate image and graph scores for six evaluated
  configurations on the earlier four-family benchmark.

The model table is aggregate-only because the consolidated historical report
does not include per-question raw responses. The advanced candidate has no model
results yet. The page therefore does not present historical scores as results
on the new candidate.

## Current limits

This is an offline evidence browser, not yet a full research studio. It does not
generate new diagrams interactively, run alternative solvers, replay individual
raw model responses, or provide live inference. Its displayed answers are
included for local inspection and invalidate the output as a blinded review or
model-facing package.
