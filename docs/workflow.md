# Put the audit in an analysis workflow

1. Export the numeric model matrix from your own design-building step, including original sample identifiers and coefficient names.
2. Specify the contrasts that answer the planned questions in that encoding, including each zero coefficient. Export the full set intended for that workflow run.
3. Run `audit` before fitting. Keep the original model matrix and contrast sheet with its JSON receipt. If you pass a feature table, inspect its alignment result and reconcile the order in the upstream analysis.
4. Inspect each blocked contrast. If you change the model or contrast definition, record the reason and run a new audit. Keep the original diagnostic with the change history.

## Share an aggregate result in CI

The copyable GitHub Actions job checks the published 0.2.0 wheel by SHA-256,
installs it offline, and exercises passed, blocked, and invalid synthetic designs.
Its summary contains only the case labels and outcomes. Adapt the audit step for
your own inputs and keep certificate-bearing proofs in a local directory.
[GitHub Actions example and sharing guidance](../integrations/github-actions/README.md).

## Reproduce the development checks

```sh
python -m pip install .
python -m unittest discover -s tests
```

The tests include an independent exact-rank check on 64 seeded matrices, pairs and interactions, arithmetic limits, changed input bytes, forged certificates, reordered sample IDs, and verification of both browser examples. [The separate base R checks](../integrations/r/README.md) export designs with `model.matrix()` and compare all fixture results against numerical QR on the same synthetic cases.
