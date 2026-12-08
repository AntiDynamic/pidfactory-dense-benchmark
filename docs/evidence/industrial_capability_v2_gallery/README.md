# Industrial capability gallery: first structural v2 probe

These are actual PIDFactory outputs. The profile is explicitly synthetic and
does not represent an operating plant design.

## Gallery

Open [`contact_sheet_current.png`](contact_sheet_current.png) for the frozen v1
baseline beside the current-source v2 output. The initial exploratory run is
preserved in [`contact_sheet.png`](contact_sheet.png). Inspect each full-resolution
PNG under either run directory; SVGs, semantic graphs and per-image validation
records are saved alongside them.

| Profile/result | Accepted images | Components | Typed topology classes | Notes |
| --- | ---: | ---: | ---: | --- |
| Frozen `industrial_dense_v1`, seed 42 | 3 | 24 each | 1 | 3 accepted in 17 attempts; 14 rejected by layout validation. |
| First `industrial_dense_v2` probe, seed 620 | 4 | 23–24 | 2 | 4 accepted in 36 attempts; requested 6, so the batch ended incomplete. All 32 rejected attempts were `layout_infeasible`. |
| Current `industrial_dense_v2`, seed 620 | 3 | 23 each | 2 | 3 accepted in 4 attempts; 1 layout rejection; zero fatal saved-image findings. |

The current run was generated from source commit
[`9b2f97d`](https://github.com/priyanshuchawda/pidfactory-visual-benchmark/commit/9b2f97de8b808e2a8814bdd4730f61876c1de4d8).
Its exact config hash, command, accepted graph/image paths, topology count and
validation summary are in [`structural_v2_current/provenance.json`](structural_v2_current/provenance.json).

The exploratory v2 probe varied the exchanger bypass between an open line and a
valve-controlled line, and attempted both two- and three-pump layouts. All four
accepted examples contained two pump trains; a three-pump composition was
generated and rejected by the saved-artifact visual audit. The current v2
builder therefore stays on two pump trains and varies the validated bypass
module until the third train has a visually valid layout. This gallery
demonstrates two structural classes, not the requested family of four
independent process architectures.

Representative task from the current run:

> On a depicted process route from boundary IN-3346 to boundary OUT-6716 that
> passes through E-4384 and avoids P-4946, which control valve is connected to
> the controller receiving the measurement from the first vessel downstream
> of E-4384 on that route?

The graph-derived reference answer is `CV-1129`. No model response was collected
for this new task; this is the PIDFactory oracle result, not an AI reply.

The initial exploratory contact sheet contains seven historical/accepted PNG
and graph pairs. The current-source sheet contains six: three frozen v1 images
and three v2 images. The initial v2 batch itself has no complete manifest
because it did not reach its requested count; the current-source batch does.

## Routing diagnosis

The v1 seed-42 rejection sample had one repeated routing pattern rather than 14
independent semantic failures. Inspection of regenerated candidates found:

- Signal-to-signal proper crossings in the reserved horizontal/vertical signal
  corridors. Example: `S-6257-1-B` versus `S-6257-3-B` near `(1699, 379)`.
- A process-to-signal endpoint-to-interior contact. Example:
  `L-913-BTM-HX-CV` versus `S-913-2-B` near `(1367, 852)`.
- Repeated signal-corridor contacts at fixed geometry across the remaining
  rejected seeds, including two signal links intersecting near `(2205, 488)`.

The layout router previously allowed an unmarked proper line intersection as a
zero-violation candidate, while the saved-SVG audit correctly rejected that
geometry. The industrial regional router now treats those crossings as hard
constraints, gives control-signal edges the full bounded candidate-lane set,
and invokes obstacle-aware fallback routing. Existing v1 output 6064 was
re-rendered through this path and passed the saved-SVG visual audit with zero
fatal violations. The first implementation remains computationally expensive:
that render used 16,929 A* expansions.

The three-pump probe still failed visual verification due to a signal route
penetrating a vessel symbol and a process-header/pump-branch endpoint contact.
This is recorded as unsupported for now; no checks were relaxed.

## Reproduction

```bash
uv run pidfactory generate \
  --config examples/industrial_dense_v2.yaml \
  --seed 620 --count 3 --max-attempts 36 \
  --out docs/evidence/industrial_capability_v2_gallery/structural_v2_current

uv run python scripts/build_industrial_contact_sheet.py \
  docs/evidence/industrial_dense_v1_m1 \
  docs/evidence/industrial_capability_v2_gallery/structural_v2_current \
  --out docs/evidence/industrial_capability_v2_gallery/contact_sheet_current.png
```

The initial exploratory `4/6` run is retained separately under `structural_v2/`.
It attempted three-pump layouts before the current builder was narrowed to the
validated two-train frontier.
