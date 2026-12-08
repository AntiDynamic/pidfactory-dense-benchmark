# Advanced composition rejection record

This record preserves a six-request exact synthesis sweep that produced no accepted images. It is retained to make current generator limits inspectable; it is not a successful showcase.

| Requested routes | Seed | Outcome |
| ---: | ---: | --- |
| 4 | 704 | Constraint-family construction could not produce distinct violating route classes |
| 5 | 705 | Constraint-family construction could not produce distinct violating route classes |
| 7 | 706 | Constraint-family construction could not produce distinct violating route classes |
| 10 | 707 | Final visual gates found label/pipe occlusion and raster text-route collision |
| 3 | 708 | Constraint-family construction could not produce distinct violating route classes |
| 12 | 709 | Constraint-family construction could not produce distinct violating route classes |

The builder rejected every requested candidate; it did not write candidate diagrams. The static layout probe also remains in the manifest but is excluded from the six-request rejection count. The exact errors and validation details are preserved in `manifest.json`.

This exposes two current limits: the question-family synthesizer expects several distinct route-violation classes, making some low and high route counts infeasible; and the 10-route layout still has a label collision that correctly fails validation.

A second seeded sweep varying the equipment budget from 20 to 34 while requesting 8 or 9 routes also produced no accepted candidate. All four graphs failed before rendering because the fixed difficult-question contract could not find routes spanning all required violation patterns. The complete second manifest is `equipment_budget_sweep.json`. This indicates current question construction is a stronger feasibility bottleneck than the equipment-budget variation itself.
