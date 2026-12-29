# Detect lost estimability across two exports

Use `compare` when the same coefficient names have the same interpretation in both exports. A recoded reference level or changed unit can change a contrast's meaning even if the names still match. The CLI cannot detect such changes.

## Worked example

```sh
omics-design-audit compare --baseline examples/revision/baseline.csv --candidate examples/revision/candidate.csv --contrasts examples/revision/contrasts.csv
```

Both synthetic matrices have rank two. Both identify two of four contrasts. The baseline spans the A and B coordinate axes, whereas the revision spans B and C. Reordering the columns in the candidate does not change the interpretation because the reader aligns by name.

| Contrast | Baseline | Candidate | Outcome |
| --- | --- | --- | --- |
| A | Yes | No | lost |
| B | Yes | Yes | retained |
| C | No | Yes | gained |
| A minus C | No | No | still_blocked |

The command returns 1 because A was lost. The newly estimable C does not offset the loss. Repeating the baseline on both sides returns 0 even though two contrasts remain blocked. Use `audit` on the candidate for an absolute check.

## Reading the JSON

The CLI reads one shared contrast table, aligns columns by literal name, computes both exact receipts and verifies the rank and contrast certificates against each matrix. Input and proof limits apply separately to each side. The output is a summary of that verification. Keep the inputs to reproduce it.

- `baseline` and `candidate` report dimensions, rank and residual degrees of freedom.
- `samples` counts shared, removed and added sample IDs by exact match. A shared ID can have different numerical values.
- `outcomes` counts each of the four transitions. A positive `lost` count sets `status` to `loss`, otherwise it is `no_loss`.
- `omics-design-audit/comparison-v1` includes input hashes and an ordered list of named outcomes. Add `--counts-only` for [the aggregate version](../examples/revision/counts.json) without names or hashes. Review small counts before sharing. Counts-only runtime diagnostics omit paths and source values. Avoid passing sensitive values as command-line options.

Exit 2 indicates invalid input, a verification or arithmetic error, or a write failure. Use `--output` with a new file. The JSON is specific to this CLI command. Use full `audit` receipts for the proof viewer or `verify`. The comparison does not check feature headers, sample quality or model suitability.
