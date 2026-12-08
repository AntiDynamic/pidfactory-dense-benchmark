# Command and verification contract

[User guide](docs/USAGE.md) · [Documentation](docs/README.md)

The [CLI implementation](src/pidfactory/cli.py) is the authoritative command interface. Run `uv run pidfactory --help` or a subcommand with `--help` for supported flags.

## Commands

| Command | Purpose |
| --- | --- |
| doctor | Inspect the local runtime and rendering environment |
| generate | Create a validated run from configuration and seed |
| validate | Independently verify a saved run |
| inspect | Inspect task provenance and oracle information |
| analyze-diversity | Measure structural diversity |
| screen-shortcuts | Screen selected task shortcuts |
| review-pack | Build an answer-bearing inspection bundle |
| blind-review-export | Build a neutral reviewer package and separate owner mapping |
| evaluate | Run a supported adapter and score responses |
| report | Build static and machine-readable reports |
| demo --offline | Exercise generation, verification, mock scoring and reporting |
| self-test | Exercise supported pattern/render checks |

Commands return nonzero exit status on failures. Structured diagnostics include a named error code. Incomplete generation must not be represented as an accepted requested batch. A successful mock run does not establish real model inference.

## Verification

```sh
uv sync --locked --dev
uv run pidfactory doctor
uv run pidfactory demo --offline --seed 42 --out runs/verification-demo
uv run pidfactory validate --run runs/verification-demo
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q -m "not integration and not slow and not research"
```

Release checks include the full suite, package build, deterministic replay, saved-artifact verification and inspection of representative images. See [release verification](docs/handoff/TEST_RELEASE.md). No offline command or routine test should spend API credits or send owner-side reference data to a model.
