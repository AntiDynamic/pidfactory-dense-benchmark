# OpenAI and Gemini visual evaluation

This guide runs every validated main task and every declared pair variant from a source run. It writes one isolated request per diagram/question, saves each answer as it completes, continues after provider request errors, and builds a local HTML results report with the actual diagram images and model predictions. It does not promise every answer will be correct: abstentions, malformed responses, request errors and incorrect answers remain distinct outcomes.

## Models and behavior

| Provider | Model | API | Billing |
| --- | --- | --- | --- |
| OpenAI | `gpt-5.5` | Responses | Paid; explicit `--allow-spend`; no PIDFactory spend ceiling unless `--max-usd` is supplied |
| Google | `gemini-3.8-flash` | Gemini Developer API `generateContent` | Free Tier input/output token price is $0; project tier must be checked in AI Studio |

Both adapters send the original validated PNG, question and strict answer format only. They do not send task IDs, reference answers, graph data or oracle programs. GPT-5.5 uses low reasoning effort; Gemini 3.8 Flash uses low thinking level. No client output-token ceiling is set unless `--max-tokens` is supplied. Requests use separate contexts. `--task-id` and `--pair-id` are optional selectors; omit them to process all main tasks and all declared pairs in the source run. `--total-timeout-seconds` is unset by default. API/provider rate limits and request timeouts still apply.

OpenAI may charge for use. Gemini's $0 estimate applies only when the API key's Google project is on the Free Tier; PIDFactory cannot verify project billing. Google states Free Tier content may be used to improve its products. Use synthetic diagrams only. Neither adapter retries automatically; an error is saved, and the run advances to the next item. Resume with identical frozen inputs to continue an interrupted run.

Official references: [GPT-5.5 model and pricing](https://developers.openai.com/api/docs/models/gpt-5.5), [Responses structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses), [Gemini 3.8 Flash Free Tier pricing](https://ai.google.dev/gemini-api/docs/pricing), [Gemini multimodal input and structured output](https://ai.google.dev/gemini-api/docs/get-started), and [Gemini thinking configuration](https://ai.google.dev/gemini-api/docs/thought-signatures).

## Credentials

Copy `.env.example` to `.env`, then add `OPENAI_API_KEY` and `GEMINI_API_KEY` (or `GOOGLE_API_KEY`). `.env` is ignored by Git. API keys remain in process memory and are never placed in the request body or reports.

## Run all tasks and pairs

The checked-in local sample currently has three main tasks and three matched variants. This is all that source run contains; the CLI does not cap the number of source tasks. To evaluate a larger dataset, point `--run` at that validated run. Each provider run is stored under `RUN/evaluations/PROVIDER/`; use a new source run or `--resume` with unchanged settings.

```powershell
uv run pidfactory evaluate --run runs/cloud_smoke_source_20261206 --provider openai `
  --model gpt-5.5 --reasoning-effort low `
  --allow-network --allow-spend

uv run pidfactory evaluate --run runs/cloud_smoke_source_20261206 --provider gemini `
  --model gemini-3.8-flash --allow-network
```

OpenAI has no PIDFactory spend ceiling in these commands. Add `--max-usd VALUE` only if you want a local guard. Gemini rejects paid-spend flags. Runs are sequential in the example to avoid concurrent submissions. Any failed request is retained in the results and does not prevent later tasks from being attempted.

## Results UI

After each completed provider evaluation, the CLI refreshes `RUN/report/index.html`. It shows aggregate scores, a row for every main question, actual PNGs for each matched original/variant pair, reference answers, and each model's prediction and scoring state. The HTML report can combine multiple provider runs. For separately located evaluation folders, create a combined report with repeated `--evaluation-dir` options:

```powershell
uv run pidfactory report --run runs/cloud_smoke_source_20261206 `
  --evaluation-dir runs/cloud_smoke_openai `
  --evaluation-dir runs/cloud_smoke_gemini
```

Open the resulting HTML file in a browser. Do not commit `.env`, evaluation outputs or owner data. The sample is a development dataset and cannot support a general model ranking.
