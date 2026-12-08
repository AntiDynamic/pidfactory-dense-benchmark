# Witness-first replay of saved synthesis requests

The runner replays six prior route-count requests and four prior equipment-budget requests. It constructs named route witnesses first, then checks the compiled graph, exact directed route count and the executable four-question answer vector `[false, true, true, true]`.

All ten requests passed graph construction, graph validation and question-contract checks. Requested equipment minima were met exactly (20, 24, 30 or 20 as specified); route counts were exact. Graphs and frozen question records are saved under `graphs/` and `questions/`.

This sweep does not claim all ten graphs passed rendering. One complete route-4 case, including serialized SVG/PNG checks and visual reconstruction, is separately preserved in `../witness_first_route4_v1/`.
