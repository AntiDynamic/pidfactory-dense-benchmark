# PIDFactory Studio

Launch the local control panel from the repository root:

```bash
uv run python scripts/run_studio.py
```

Open `http://127.0.0.1:8765`. The panel lists the reviewed example profiles,
starts deterministic generation from a selected seed and task count, then runs
saved-artifact validation and builds the HTML report. The Runs view shows the
actual saved questions and diagrams. It can also validate an existing run or
run the offline mock evaluator to exercise scoring. Comparison bars read the
evaluation `metrics.json` files saved in each run; they do not synthesize
scores. Local and cloud inference remain available through the documented CLI
so model paths, provenance, network permission, and spend limits stay explicit.

The local server defaults to loopback. Render deployments bind to the provided
`PORT` on `0.0.0.0`. Cloud requests start only when an evaluator is selected and
server-side credentials are configured. Generated artifacts are written under
`runs/`; treat the local folder according to the privacy and answer-key guidance
below.

# Offline evidence browser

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

## Render deployment

A Render Blueprint is provided in `render.yaml`. It binds to Render's `PORT`,
serves on `0.0.0.0`, and exposes `/healthz` for service health checks. The
Studio defaults to the dense industrial CAD v3 profile. Cloud evaluation reads
`OPENAI_API_KEY` and `GEMINI_API_KEY` from server environment variables. The
Provider keys panel also accepts temporary keys over HTTPS when
`STUDIO_ACCESS_TOKEN` is configured. Enter that workspace token in the access
code field before saving a key; if `/api/status` reports auth disabled, set
`STUDIO_ACCESS_TOKEN` in the Render service Environment settings and redeploy
before using the panel. These keys remain in server process memory only, are
never returned to the browser, and disappear when the process
restarts or redeploys. For durable configuration, add them as secret
environment variables in the Render Dashboard. The Blueprint creates a random
`STUDIO_ACCESS_TOKEN` for protected generation, evaluation and temporary key
updates. Share that access code only with intended users.

OpenAI evaluation uses GPT-4o mini and a $2 per-run cap, at most five tasks from
the selected run. Gemini uses Gemini 2.5 Flash with the same $2 cap and
task limit. Gemini may have free-tier quota on eligible projects. Cloud requests send images and questions to
the provider. Public run views expose questions and generated
diagrams, while answer-bearing reports and private run files are not served.

The free Render plan uses an ephemeral filesystem. Generated runs and metrics
can disappear when the service restarts or is redeployed; use a persistent disk
for durable benchmark records.
