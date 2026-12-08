# Industrial mesh pivotal-edge family v1

## Purpose

This local experiment demonstrates a controlled visual counterfactual on a larger generated process network. The same question and all components remain fixed; one depicted process-pipe edge is removed. The executable oracle verifies that reachability changes.

## Reproduce

From `C:\Users\Admin\Desktop\industrial`:

```powershell
uv run python scripts\build_industrial_intervention_family.py --out runs\industrial_intervention_family_v1_replay
```

The builder refuses to overwrite a non-empty output directory. It keeps the answer key under the selected output's `private\` folder, which is excluded from Git.

## Frozen question and change

Question in both states: **Is there a depicted process-piping route from J-5132 to J-9099 that avoids VE-9354?**

The base graph has 50 components, 41 explicit junctions, and 109 connections. The counterfactual removes the single process edge `M02_B01_BYPASS`, leaving 108 connections. The base answer is `true`; the changed answer is `false`. The pair uses the same seed (`670`), graph layout, question wording, image dimensions, renderer profile, and symbol rendering.

## Artifacts

- Base PNG: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v1\base\diagram.png`
- Edge-removed PNG: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v1\edge_removed\diagram.png`
- Close-up of changed region, base: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v1\base\changed_region.png`
- Close-up of changed region, counterfactual: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v1\edge_removed\changed_region.png`
- Public manifest with image/SVG/graph hashes: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v1\manifest.json`
- Private answer mapping: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v1\private\answer_key.json`

The manifest records the output hashes. Validation reports are adjacent to each state under `base\validation.json` and `edge_removed\validation.json`.

## Validation and interpretation

Both states passed the existing graph, oracle, geometry, image, visual-quality, and raster validation layers. The oracle registry recomputes the answer for each state; the pair is not labeled from an image inspection. This is evidence that the synthetic graph and rendered artifacts are internally consistent under PIDFactory's declared semantics.

Visual inspection confirms the removed bypass edge is visible in the close-up. It also confirms the current layout still has repeated modular trains, broad whitespace, and coordinate-style crossing labels. The drawing is therefore useful as a controlled development example, but is not accepted as an industrially realistic P&ID.

No VLM was evaluated, no human reviewer validated readability, and no external engineering standard was audited. Do not combine this pair with historical model scores: it has no model responses and is a separate development condition.
