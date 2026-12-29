# Reading and verifying an audit receipt

Receipts follow `omics-design-audit/v1`. The inputs are the exact exported model matrix and the contrast rows aligned by literal coefficient names. `verify` hashes the original files again and uses dot products to check the certificates. It can use the receipt without sharing the source elsewhere.

## Positive and negative certificates

Let `X` have one row per sample and one column per model coefficient. Let `c` be the column vector of weights for the planned contrast.

| Receipt value | Verification |
| --- | --- |
| `row_space` | `weights` is `w`, in the model's sample row order. Check `Xᵀw = c`. This represents the contrast as a combination of observed mean directions in the encoded model. |
| `null_space` | `vector` is `v`, in coefficient order. Check `Xv = 0` and compare `cᵀv` to the recorded nonzero `dot`. Two coefficient vectors separated by `v` give the same modeled means and different contrast values. |
| `design.certificate` | Select the one-based `minor_rows` and `minor_columns`, excluding headers. The claimed inverse of that minor's transpose establishes a lower bound on rank. Null-space vectors that have an identity submatrix on the remaining columns give an independent kernel basis and establish the upper bound. |

All coefficients are canonical rational strings with reduced fractions, positive denominators, and integers represented without `/1`. Rank determines the reported residual degrees of freedom `n − rank`. The verifier tests ranks and contrast proofs without running the matrix reduction that produced them.

In the confounded demo the `condition_B` and `batch_2` columns are identical. A direction that subtracts one coefficient and adds the other leaves all fitted means unchanged. That direction changes the `condition only` contrast, and leaves `condition plus batch` unchanged. The combined contrast has its own row-space certificate and describes the combined design effect. Separating the condition from batch would require information supplied by a different design or an additional identifying assumption.

## Inputs and scope

`inputs.model_sha256` and `inputs.contrasts_sha256` preserve identity at the byte level. If supplied, `alignment.header_sha256` covers the first feature-table line including its ending if present. A change to a file's line endings will require an audit for the new bytes. The feature-table check records reordered sample positions or missing and extra identifiers. It does not change the matrix or the feature table. Receipts can contain label text and inferred structure from your data. Review them before sharing.

The design matrix can have at most 512 rows and 64 columns. The contrast file can have at most 32 rows. Both UTF-8 table files are limited to 4 MiB, and each input rational's numerator and denominator are limited to 128 bits. Valid inputs can still exceed the intermediate arithmetic limit of 8,192 bits per part. The CLI reports an error if it reaches that limit or if a receipt exceeds 16 MiB. TSV and CSV are recognized by suffix; quoted delimiters and UTF-8 BOMs are supported. The feature table header must be entirely on the first line.

Exact arithmetic refers to the exported numeric matrix. Near-collinearity in a floating-point matrix can be important even when the exported rationals are independent. The audit neither evaluates conditioning nor chooses how to round a model matrix. Some fitting software requires full column rank even if an individual contrast is estimable. Represent the matrix that the planned model will actually use. [DESeq2 design guidance](https://bioconductor.org/packages/release/bioc/vignettes/DESeq2/inst/doc/DESeq2.html#model-matrix-not-full-rank) · [R estimability reference](https://rvlenth.github.io/estimability/reference/nonest.basis.html)

## Counts-only report

`audit --counts-only` runs the same proof calculations and enforces the same limits, including the full receipt size limit. Its JSON has `format` equal to `omics-design-audit/counts-v1`.

| Report field | Meaning |
| --- | --- |
| `status` | `pass` when every contrast is estimable and any checked sample IDs reconcile. `blocked` when a contrast is non-estimable or sample IDs differ. |
| `design` | Integer `samples`, `columns`, `rank`, and `residual_df`. |
| `alignment` | `null` if no feature table was supplied. Otherwise, `status` is `aligned`, `reordered`, or `mismatch`, with integer counts `absent_from_model` and `missing_from_header`. |
| `contrasts` | Integer `total`, `estimable`, and `non_estimable` counts. |

The same exit codes apply. Exit `0` accompanies `pass`, exit `1` accompanies `blocked`, and exit `2` reports an input, arithmetic, or output failure. Diagnostics from a running counts-only audit identify the failed stage with no input values or paths. To investigate, run a detailed audit in a private environment. `verify` requires the full `omics-design-audit/v1` receipt.

## Comparing revisions

The [comparison command](comparison.md) independently checks each full receipt before summarising transitions. A comparison is a derived report. To archive the underlying proofs, run `audit` once on each model with the same contrast table and verify each receipt against its corresponding inputs.
