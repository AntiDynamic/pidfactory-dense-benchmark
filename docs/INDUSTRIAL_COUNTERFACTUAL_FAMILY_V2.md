# Industrial mesh pivotal-edge family v2

## Changes from v1

- Removed coordinate-derived crossing IDs from visible drawing labels. The IDs remain internal to geometry validation.
- Centered flow arrows on their selected straight pipe spans.
- Increased stage spacing to give tapped pipe arrows more separation from junction markers.
- Reduced stagger between macro rows and moved instrument bubbles closer to their measured vessels.
- Added reproducible raster-difference statistics and matching close-up crops to the family builder.
- Added a matched answer-preserving control question: “How many control valves are drawn on this schematic?” Its oracle answer is 4 in both states.
- Added a whole-network shortest-route analysis over the same image pair. Removing the local bypass changes the shortest inlet-to-outlet route from 28 to 30 pipe segments.

The older v1 run remains preserved. These changes create a separately versioned v2 mesh layout.

## Frozen pair

Both images use the same answer-changing question: **Is there a depicted process-piping route from J-5132 to J-9099 that avoids VE-9354?** The oracle returns true for the base image and false after removal of one pivotal bypass edge. Both images also use the same answer-preserving control: **How many control valves are drawn on this schematic?** The oracle returns 4 in both states.

A separate global question asks: **How many depicted process-pipe segments are on the shortest directed route from IN-5944 to OUT-1416?** The shortest-route oracle returns 28 for the base and 30 after the bypass removal. Its path witness has exactly the reported number of edges in each state, and the oracle cross-checks its route search against an independently constructed BFS. This makes the pair useful for a multi-hop consequence test as well as the local connectivity question. It does not establish that a VLM can perceive or reason over the path.

The base has 50 components, 41 junctions, and 109 connections. The counterfactual removes `M02_B01_BYPASS`, leaving 108 connections. The registered oracle changes from `true` to `false`; both states pass the graph, oracle, geometry, image, visual-quality, and raster checks.

The raster comparison uses a threshold of more than 50 intensity levels in any RGB channel. At 5,000 × 2,026 pixels, 2,823 pixels exceed that threshold (0.0279%), within bounding box `(1475, 1772, 2270, 1835)`. This confirms the saved images differ locally under that specific pixel criterion; it does not prove that every visual change is semantically intended or that a person can reliably read the whole drawing.

## Full paths

- Base PNG: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\base\diagram.png`
- Edge-removed PNG: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\edge_removed\diagram.png`
- Base close-up: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\base\changed_region.png`
- Edge-removed close-up: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\edge_removed\changed_region.png`
- Manifest and hashes: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\manifest.json`
- Private answer key: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\private\answer_key.json`
- Private global route analysis: `C:\Users\Admin\Desktop\industrial\runs\industrial_intervention_family_v2_multihop\private\global_route_analysis.json`

To reproduce using a fresh output directory:

```powershell
uv run python scripts\build_industrial_intervention_family.py --out runs\industrial_intervention_family_v2_replay
```

To recompute the multi-hop route comparison from the saved graph pair without rerendering:

```powershell
uv run python scripts\analyze_global_route_intervention.py --family runs\industrial_intervention_family_v2_multihop
```

The computed answers and path witnesses are written under `private\` and are not placed in the public image manifest.

The answer key is excluded from Git with the rest of `runs\`. The saved experiment is graph/oracle and artifact validated; it has not received human review or model evaluation.

## Limitations

The image no longer exposes crossing coordinates as visible text, and the local bypass is easy to compare in the generated close-ups. The arrow placement and stage spacing were adjusted, but no calibrated raster-distance rule for every arrow/junction or parallel-pipe pair has been added. The full sheet still has large interior white areas, repeated branch motifs, and project-owned simplified glyphs. Labels can become too small if a downstream service resizes a 5,000-pixel-wide image aggressively. Automated geometry checks do not certify industrial realism or human readability. No model inference, independent reviewer feedback, or external standards audit has been run for this pair. The experimental mesh still uses repeated regional branch motifs; broader asymmetric topology variation remains future work.
