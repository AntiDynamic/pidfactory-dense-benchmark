# PIDFactory Judge Readiness Plan

## Goal

Verify the public Render Studio and its three judge-facing question profiles using local, deterministic generation and browser checks. Keep the existing graph, oracle, rendering, and strict validation engine intact unless testing exposes a concrete defect.

## Verification

1. Inspect the current repository instructions, product docs, Studio routes, provider adapters, profile YAML, and focused tests.
2. Generate each Studio profile at its supported maximum task count across three seeds where runtime permits. Run saved-artifact validation and inspect question text, oracle answers, complexity metadata, and rendered diagrams. Make no AI inference calls.
3. Exercise the public Studio locally in a real browser: generation, run inspection, full-resolution diagram viewing, answer/solution reveal, validation, and offline mock evaluation. Check desktop and mobile layout, console, and request failures.
4. Verify optional-key precedence and provider request shapes with mocked transports. Never expose keys or send oracle material to models; do not run live inference.
5. Inspect Render deployment metadata, health, logs, and provider availability read-only. Do not deploy or change Render settings.
6. Fix only confirmed defects, rerun the relevant checks, and report measured outcomes and limits.

## Current state

- Repository baseline was `fae6bf0`, matching `origin/main`; the mobile Runs-view overflow fix was committed and pushed as `190e1d4`.
- Focused Python checks passed: 32 tests across Studio, cloud adapters, advanced oracles, and oracle evaluation.
- Browser checks exposed and verified a mobile overflow fix; the 390 px Runs view now has no horizontal overflow. Full-resolution image loading and answer/solution reveal work.
- Nested-profile maximum generation (2 tasks) passed across seeds 31012, 31013, and 31014. Multi-seed runs for the dense and variety profiles are underway or pending.
- Render is healthy, but still serves commit `4e581a6`; both server provider credentials report unavailable. No deployment or paid inference was performed.

## Constraints

- Do not relax validation or use AI to generate questions or ground truth.
- Keep local runs, credentials, and browser artifacts out of tracked source.
- Do not deploy, change Render configuration, or spend API credits without authorization.
- Distinguish structural complexity from measured model difficulty and report incomplete checks honestly.
