# Gate an exported design in GitHub Actions

[Copy the example workflow](design-audit.yml) to `.github/workflows/design-audit.yml`.
In another repository, also copy this folder and the `examples/paired` and
`examples/confounded` folders at the same relative paths. Once the workflow is on
the default branch, start it from the Actions tab.

The job downloads the [Omics Design Audit 0.2.0 wheel](https://github.com/vxxqv/omics-design-audit/releases/tag/v0.2.0),
checks its pinned SHA-256, and installs it in a fresh environment with the
package index and dependency downloads disabled. The copyable workflow and
the [maintained Linux CI job](../../.github/workflows/ci.yml) use the same
[composite action](action.yml). Both check that a scratch copy with changed bytes
is rejected before installation. The installed version then produces a summary
like this.

| Case | Outcome | Audit exit |
| --- | --- | --- |
| Paired design | Passed | 0 |
| Confounded design | Blocked | 1 |
| Mismatched columns | Invalid input | 2 |

The example job succeeds when these three outcomes occur as expected. It
checks the exact counts-only reports for the two completed audits and confirms
that the invalid case leaves no report.

## Gate your own exported design

Set `install-only` on the composite action, then run your audit in the next
step. Supply your matrix, contrasts, and optional feature-table header from
your workflow's earlier steps. Omit `--feature-table` if you are not checking
sample alignment.

```yaml
- uses: ./integrations/github-actions
  with:
    install-only: 'true'
- name: Gate the exported design
  shell: bash
  run: |
    report_dir="$(mktemp -d "$RUNNER_TEMP/design-counts.XXXXXX")"
    status=0
    "$RUNNER_TEMP/design-audit-venv/bin/python" -I -m omics_design_audit audit \
      --counts-only --model inputs/model.csv --contrasts inputs/contrasts.csv \
      --feature-table inputs/feature-table.tsv --output "$report_dir/counts.json" \
      2>/dev/null || status=$?
    case "$status" in
      0) outcome=Passed ;;
      1) outcome=Blocked ;;
      *) outcome=Error
         status=2 ;;
    esac
    printf '### Design audit\n\n%s (exit `%s`).\n' "$outcome" "$status" >> "$GITHUB_STEP_SUMMARY"
    exit "$status"
```

Exit `1` blocks the downstream work while retaining the completed counts
report on the runner. Exit `2` indicates an invalid input or an execution
error. The status-only summary stays visible without echoing the tool's stderr
or source values. [GitHub Actions job summaries](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands#adding-a-job-summary).

## Pick what to share

**Job summary.** Use the fixed outcome for shared CI. The template uploads
no artifacts.

**Aggregate report.** If you choose to retain a report in CI, publish only the
explicitly selected `counts.json` from a completed audit. Review whether its
sample total, dimensions, rank, or contrast counts reveal information about a
small cohort before choosing its visibility. Keep raw inputs and stderr out of
the artifact.

**Full proof.** Run a detailed audit in a private local directory with the
installed CLI. The receipt includes source fingerprints, coefficient names,
exact proof vectors, and sample IDs in some alignment diagnostics. Choose a
new output file. A completed blocked audit still writes its proof.

```bash
mkdir -p private
omics-design-audit audit --model inputs/model.csv --contrasts inputs/contrasts.csv \
  --feature-table inputs/feature-table.tsv --output private/design-audit.json
omics-design-audit verify private/design-audit.json \
  --model inputs/model.csv --contrasts inputs/contrasts.csv --feature-table inputs/feature-table.tsv
```

Verification needs the original inputs and a full proof receipt. An aggregate
report has the counts needed for review and omits those certificates.
