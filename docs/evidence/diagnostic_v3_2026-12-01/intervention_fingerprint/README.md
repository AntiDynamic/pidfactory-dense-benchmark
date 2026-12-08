# Three-variable directed reachability intervention family

This prototype constructs eight valid diagrams from one connected network. The same question is asked in every image: “Is there a directed process-piping route from IN-4123 to OUT-5030?”

The interventions reverse three junction-to-junction process connections. `A` is the shared upstream connection; `B` and `C` are alternative downstream branch connections. Component identities, positions, undirected connectivity and question wording are preserved. Only the three directed edge orientations change. No valve states or physical process assumptions are modeled.

The answer vector is derived from the compiled graph and checked against `A AND (B OR C)`. The certificate also reports context-specific pivotal variables and minimal changes between all-false/all-true states, derived from the eight graph-evaluated answers. Every graph passed graph/oracle validation, every saved SVG passed geometry verification, and all images passed automated visual checks with zero fatal contacts. `review_packages/` contains an image, the shared question and response fields only; answer/state mapping is in the separate owner certificate.

The contact sheet is a navigation view. Inspect full-resolution files in `diagrams/`. This is one small synthetic intervention family, not independent human review or a model result.
