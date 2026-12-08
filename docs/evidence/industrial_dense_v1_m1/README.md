# Industrial dense v1 — M1 generated evidence

This archive contains a fresh standard-CLI run from the port-aware `industrial_dense_v1` profile. It is an original synthetic P&ID-inspired benchmark drawing, not an engineering design.

## Reproduce

```bash
uv run pidfactory generate --config examples/industrial_dense_v1.yaml --count 3 --out runs/industrial-dense-v1-final
uv run pidfactory validate --run runs/industrial-dense-v1-final
```

Generation accepted 3 tasks in 17 attempts. Fourteen candidates were rejected by the existing layout-feasibility gate. Saved-byte validation passed all three accepted tasks.

## Accepted diagrams

| Diagram | Components | Connections | Question answer |
| --- | ---: | ---: | --- |
| `industrial-dense-6064` | 24 | 32 | `CV-3142` |
| `industrial-dense-7286` | 24 | 32 | `CV-8005` |
| `industrial-dense-8556` | 24 | 32 | `CV-7153` |

Each contains four functional regions (separation, heat exchange, parallel pumps, instrumentation), three measurement/control chains, two parallel pump trains, a process bypass, and an exchanger with independent process and utility port circuits. The route question derives the first vessel downstream of a required exchanger on routes that avoid a named pump, then follows measurement and control links to a valve tag. The oracle receives no hidden vessel identity.

The port-aware graph prevents travel between the exchanger’s independent circuits unless an explicit transition or typed connection permits it. The saved tasks include executable oracle arguments and evidence IDs. The model-facing response for these diagrams has not been run; listed answers are graph-oracle references, not AI predictions.

## Scope and limitations

- Two parallel pump trains are the accepted M1 layout. Three-train candidates currently fail visual/layout acceptance and are not included.
- The renderer uses project-owned simplified symbols and line conventions. It does not claim ISA/ISO conformity or operational engineering validity.
- Fourteen of seventeen attempted candidates were rejected as layout-infeasible. Improving generation yield and packing density remains work.
- This run is a small generator milestone, not a benchmark freeze, independent PNG reconstruction result, or model evaluation.
