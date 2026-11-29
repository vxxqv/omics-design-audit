# Put the audit in an analysis workflow

1. Export the numeric model matrix from your own design-building step, including original sample identifiers and coefficient names.
2. Specify the contrasts that answer the planned questions in that encoding, including each zero coefficient. Export the full set intended for that workflow run.
3. Run `audit` before fitting. Keep the original model matrix and contrast sheet with its JSON receipt. If you pass a feature table, inspect its alignment result and reconcile the order in the upstream analysis.
4. Inspect each blocked contrast. If you change the model or contrast definition, record the reason and run a new audit. Keep the original diagnostic with the change history.

This GitHub Actions recipe uses the published 0.1.0 wheel to save a full proof receipt. Generate the matrix and contrast sheet in `inputs/` before these steps. The recipe preserves the receipt when the gate blocks the analysis.

```yaml
- name: Install Omics Design Audit
  run: python -m pip install https://github.com/vxxqv/omics-design-audit/releases/download/v0.1.0/omics_design_audit-0.1.0-py3-none-any.whl
- name: Audit planned contrasts
  run: omics-design-audit audit --model inputs/model.csv --contrasts inputs/contrasts.csv --output design-audit.json
- name: Keep the audit evidence
  if: ${{ always() && hashFiles('design-audit.json') != '' }}
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
  with:
    name: design-audit
    path: design-audit.json
    if-no-files-found: error
```

Review the receipt fields before putting a project-specific output in public CI. Each positive proof encodes row weights, each negative proof encodes a coefficient-space direction, and mismatched headers list the affected sample IDs.

## Share an aggregate result in CI

On a Linux runner, install Omics Design Audit 0.2.0 and generate `inputs/model.csv`, `inputs/contrasts.csv`, and `inputs/feature-table.tsv` before these steps. Omit `--feature-table` if the workflow does not check sample alignment. The artifact step keeps reports from completed audits, including blocked designs, while the audit step still fails on exit `1` or `2`.

```yaml
- name: Audit planned contrasts and summarize the result
  id: counts_audit
  shell: bash
  run: |
    report_dir="$(mktemp -d "$RUNNER_TEMP/design-counts.XXXXXX")"
    report="$report_dir/design-counts.json"
    status=0
    omics-design-audit audit --counts-only \
      --model inputs/model.csv --contrasts inputs/contrasts.csv \
      --feature-table inputs/feature-table.tsv --output "$report" || status=$?
    if [ "$status" -le 1 ]; then
      printf 'report=%s\n' "$report" >> "$GITHUB_OUTPUT"
    fi
    exit "$status"
- name: Keep the aggregate result
  if: ${{ !cancelled() && steps.counts_audit.outputs.report != '' }}
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
  with:
    name: design-audit-counts
    path: ${{ steps.counts_audit.outputs.report }}
    if-no-files-found: error
```

Review the aggregate counts before running an upload on a public repository. Keep the full proof receipt somewhere appropriate for the source data if colleagues need to verify the audit independently.

## Reproduce the development checks

```sh
python -m pip install .
python -m unittest discover -s tests
```

The tests include an independent exact-rank check on 64 seeded matrices, pairs and interactions, arithmetic limits, changed input bytes, forged certificates, reordered sample IDs, and verification of both browser examples. [The separate base R checks](../integrations/r/README.md) export designs with `model.matrix()` and compare all fixture results against numerical QR on the same synthetic cases.
