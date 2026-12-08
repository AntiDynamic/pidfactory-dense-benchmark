# Evidence integrity and multi-agent handoff

Evidence is part of the scientific deliverable. Preserve original run artifacts, failures, hashes, manifests, historical reports, selected evidence images and model output. A documentation-only checkpoint does not manufacture new tests or results.

## Storage rules

- `runs/`, outputs, logs, model weights, local venv and caches are not tracked. `docs/evidence/` contains intentionally selected, sanitized evidence and freezes. Never replace files inside an earlier milestone evidence directory; use a new dated/condition-specific directory and link prior evidence.
- For a new run use a unique name including experiment/condition/platform or date; append a suffix rather than overwrite. Save source SHA, commit, config, exact input hashes, runtime and command. Archive the complete validated source dataset privately if the owner authorizes; fresh clones otherwise lack the historical source. An excerpt or contact sheet is not a complete run.
- SHA-256 proves identity of the bytes hashed, not validity, source authenticity, or scientific quality. Bind evidence to revision and actual command. Never edit original logs to correct an interpretation; write a new explanatory report. If the old metrics incorrectly say zero offloaded layers (M19.1), keep original and link the complete log evidence.
- Historical graphs, task IDs, answer keys, pair relationships, generator metadata, overlays and source mapping are scorer/owner-only inputs. Keep them away from the model and independent reviewer. Review public-release packages for hidden metadata, answers and credentials; neutral names are pseudonyms, not cryptographic anonymity.
- Report units precisely (GiB versus GB, ms versus s, generation tok/s versus image/prompt eval). Summed engine activity can exceed 100 and is not normalized GPU load. Never treat absent telemetry as zero or device enumeration as inference evidence.
- Store original request errors even after retry. No selective discard of abstentions or incorrect responses. Keep mock, local, live, graph diagnostic and changed preprocessing/quantization conditions separate. No paid requests without explicit consent and implemented safeguards.

## Evidence register format (new records)

```markdown
# Milestone/experiment
- Base and final commit:
- Branch / issue / PR (if real):
- Platform + OS/kernel + CPU/GPU/driver + RAM:
- Python/uv/dependency/rendering/runtime versions:
- Model and projector revision/license/quantization/SHA-256:
- Source run manifest SHA-256, frozen inputs path/hash:
- Actual command and flags:
- Started/ended UTC, exit code, wall duration:
- Selected / attempted / not-run / error / correct / wrong / abstain:
- Pair counts and strict/coverage:
- Raw artifacts and checksums:
- Retry attempts, failures, known limitations:
- Review gates and next action:
```

Use null/not available for unmeasured fields. For docs-only tasks model/measurement fields are not applicable. Note actual vs proposed commands and actual vs owner-reported results. A clean worktree or passing lint is not proof of release acceptance.

## Git and concurrent agent procedure

Inspect before editing: git status --short --branch, git log -5 --oneline, git diff, git diff --cached, and authorized remote status. Avoid overwriting another agent's work; use a dedicated branch or worktree per contributor and one owner per branch. Never use reset --hard, clean -fd, force push, delete branches, rewrite history, merge to main, publish or run deployments without explicit owner authorization. Do not commit global machine state or generated bulk artifacts. Review changed paths and diff, link relevant tests, commit coherent scope and push only when authorized. Use PR template and real issue references; don't invent a linked issue or approval. Reconcile current branch if upstream moved; do not force a lease.

## Handoff template to fill at session end

```markdown
## Current state
- Objective, permissions and explicit non-goals:
- Actual starting and ending SHA, local/remote branch:
- Working tree state:
## Done
- Files changed and why:
- Exact verification and results (including failed commands):
- Evidence paths/hashes:
## Pending
- Next smallest task and acceptance criteria:
- Dependencies/blockers, resource budget:
- Deferred tests, model experiments, review/CI/release gates:
## Platform
- New OS-specific files added:
- Shared code changes and compatibility evidence:
- Windows workflow preserved? What was actually tested?
```

At next session, read AGENTS, README, handoff index, work plan and actual changed files; do not rely solely on conversation memory. See the [contribution guide](../../CONTRIBUTING.md) for the active workflow.
