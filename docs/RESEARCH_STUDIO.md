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
Studio is public with no login or access code. Its home screen has optional
Gemini and OpenAI key fields; keys remain in page memory and are sent only with
an evaluation request. A supplied key takes precedence and is never silently
replaced by the server key after an authentication failure. Judges can reveal
each task's oracle answer and recorded solution on demand. Those fields are
served by a separate endpoint and are not included in model-evaluation inputs.

The public generator offers three reviewed presets. The first and recommended
choice is the dense industrial v3 profile, which produces high-resolution
industrial sheets and multi-route instrument/control tracing. The nested
compositional profile targets long required/avoided-equipment routes; the
reasoning-variety sampler covers crossing/junction, route-counting, and
constrained reachability. The startup sample still contains two nested
compositional questions and is generated and validated offline. Each preset
allows 1–20 tasks per run, with one generated diagram per accepted task. The
retry budget scales with batch size, and large batches can take considerably
longer on the free Render instance. The full-resolution diagram opens from each
task card. The seed field starts with a fresh random value and advances after a
successful run; enter a saved seed to reproduce that run.
Structural metrics describe graph features and are not human-calibrated
difficulty ratings. The judge sample is generated offline on service startup;
it does not require an AI provider key. Public cloud evaluation allows at most
five tasks per request, with one question selected by default.

OpenAI evaluation supports GPT-5.4 at the published paid API rates.
Gemini supports Gemini 2.5 Flash. Free-tier availability depends on project and
quota. Cloud requests send images and questions to the
provider. Live evaluations have an estimated $0.25 per-request cap. Public run views expose questions and generated
diagrams, while answer-bearing reports and private run files are not served.

The free Render plan uses an ephemeral filesystem. Generated runs and metrics
can disappear when the service restarts or is redeployed; use a persistent disk
for durable benchmark records.
