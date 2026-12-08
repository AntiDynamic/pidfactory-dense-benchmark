# Product vision

[Documentation](README.md)

Engineering diagrams combine visual perception with relational reasoning. Reading a pump tag is different from determining whether a route passes through that pump, and finding a controller is different from tracing which measurement drives its valve.

PIDFactory addresses this distinction through reusable benchmark generation. A structured graph provides an executable source of reference answers, while a renderer presents the same relationships as a synthetic technical drawing. Controlled changes to the graph or its appearance make targeted model experiments possible.

## Who it serves

Model researchers can investigate reasoning failure modes. Evaluation engineers can construct repeatable workloads and compare responses under fixed conditions. Dataset teams can generate controlled variations with traceable answer provenance. Technical AI teams can test whether a model's conclusions track diagram evidence.

## Design principles

- **Semantics before appearance:** encode ports, connections and relationships before rendering.
- **Reference answers by construction:** compute answers independently of the model.
- **Meaningful variation:** vary the reasoning problem, not just tags or pixels.
- **Validation before inference:** reject unsupported graphs, ambiguous artifacts and inconsistent answers.
- **Reproducible comparison:** freeze inputs, retain results and distinguish diagnostic conditions.

The initial domain is synthetic P&ID imagery. The methodology is intended for evaluation, not operational engineering design. The [architecture](../ARCHITECTURE.md) describes the implementation, and the [research guide](RESULTS.md) links measured evidence.
