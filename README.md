# Omics Design Audit

[![CI](https://github.com/vxxqv/omics-design-audit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vxxqv/omics-design-audit/actions/workflows/ci.yml) [![Versioned Zenodo archives](https://zenodo.org/badge/DOI/10.5281/zenodo.24659759.svg)](https://doi.org/10.5281/zenodo.24659759)

Check which planned contrasts an exported omics model matrix can identify. Omics Design Audit produces an exact certificate for each contrast and for the matrix rank. Review the evidence before fitting, or run the check as a workflow gate after generating the matrix.

[Documentation and interactive examples](https://vxxqv.github.io/omics-design-audit/) · [Downloads](https://github.com/vxxqv/omics-design-audit/releases) · [Base R](integrations/r/README.md) · [Galaxy](integrations/galaxy/README.rst) · [Nextflow](integrations/nextflow/README.md) · [v0.2.0 source archive](https://doi.org/10.5281/zenodo.24664339)

## Install

Requires Python 3.11 or later. The installed command has no runtime dependencies and runs locally. Download the 0.3.0 wheel and install it from the directory where you saved it. [GitHub Releases](https://github.com/vxxqv/omics-design-audit/releases)

```sh
python -m pip install ./omics_design_audit-0.3.0-py3-none-any.whl
omics-design-audit --version
```

Download or clone the repository at the same version to use the examples. To build from that source, run `python -m pip install .` in the source directory.

The offline installation example verifies the published 0.1.0 wheel using its recorded SHA-256. [Hash-pinned offline installation](integrations/offline/README.md)

## Quickstart

From the root of the source tree, try the paired example.

```sh
omics-design-audit audit --model examples/paired/model.csv --contrasts examples/paired/contrasts.csv --feature-table examples/paired/feature-table.tsv --output paired.json
omics-design-audit verify paired.json --model examples/paired/model.csv --contrasts examples/paired/contrasts.csv --feature-table examples/paired/feature-table.tsv
```

It reports three identifiable dimensions in four samples, one residual degree of freedom, and an estimable `condition B vs A` contrast. The `confounded` example represents all condition B samples in batch 2. It returns a certificate against `condition only` and a separate certificate for the estimable `condition plus batch`. Try both receipts in the [browser demo](https://vxxqv.github.io/omics-design-audit/#demo).

### Compare two revisions

Both models in this example have rank two and the same number of estimable contrasts. The revision loses A and gains C. The command returns 1 for the loss, even when the totals match.

```sh
omics-design-audit compare --baseline examples/revision/baseline.csv --candidate examples/revision/candidate.csv --contrasts examples/revision/contrasts.csv --counts-only
```

Omit `--counts-only` to see each named outcome. A zero exit means no losses. Use `audit` to check for existing blocks. [Comparison guide](docs/comparison.md)

### Input contract

| Input | Format |
| --- | --- |
| `--model` | UTF-8 CSV or TSV. `sample_id` first, then the coefficient columns of an already exported numeric design. One record per sample. |
| `--contrasts` | UTF-8 CSV or TSV. `contrast` first, then the exact same coefficient names in any order. One row per planned named contrast. Include explicit zeros. |
| `--feature-table` | Optional UTF-8 CSV or TSV. A feature-ID field followed by sample IDs, on the first line. Only header bytes participate in the audit. Measurement rows can be omitted. |

Sample IDs, contrasts, and design headers are matched literally. `0007`, `7`, `A-1` and `A.1` are distinct. Duplicate names and leading or trailing whitespace are errors. A reordered feature header produces a 1-based mapping from each model sample to its position among the feature table's sample columns. The feature-ID field is outside that mapping.

Use integers, finite decimals, or fractions such as `-1/2`. Exported decimals are interpreted exactly as written. The audit supports up to 512 sample rows, 64 coefficient columns, and 32 named contrasts, with bounded input size and rational arithmetic. See [the receipt and limits reference](docs/certificates.md) for the schema and proof equations.

### Automation

`audit` writes the receipt to standard output unless `--output` names a fresh file. Exit `0` means all contrasts are estimable and, if supplied, all sample IDs reconcile. Exit `1` is a valid audit with a blocked contrast or sample mismatch. Exit `2` means invalid input, an arithmetic limit, or an I/O failure.

`verify` takes the original files and the receipt. Exit `0` confirms its proofs and header evidence, including valid certificates that proved non-estimability. Gate analysis with the `audit` exit code. See [the workflow guide](docs/workflow.md) for preserving the audit report in CI.

## Share aggregate results

Omics Design Audit 0.2.0 adds `--counts-only`. It runs the same exact audit and writes a compact report for CI or collaborator review.

```sh
omics-design-audit audit --counts-only --model examples/paired/model.csv --contrasts examples/paired/contrasts.csv --feature-table examples/paired/feature-table.tsv --output design-counts.json
```

The report gives the design dimensions, rank, residual degrees of freedom, counts of estimable and non-estimable contrasts, and optional sample-alignment counts. It omits labels, input paths and hashes, reorder positions, and exact proofs. Review the aggregate counts before sharing, especially for small cohorts. Keep a full `audit` receipt privately if you need to run `verify` later. [Report format](docs/certificates.md#counts-only-report) · [CI recipe](docs/workflow.md#share-an-aggregate-result-in-ci)

Open the saved JSON with **Open local receipt** in the browser viewer. **Counts-only example** shows the aggregate result for the synthetic condition and batch design. [Browser viewer](https://vxxqv.github.io/omics-design-audit/#demo)

## What the evidence means

In an encoded model with design matrix \(X\), a contrast \(c^T\beta\) is estimable when \(c\) lies in the row space of \(X\). The tool shows this with sample-row weights or an explicit null direction. A full-rank design can still have zero residual degrees of freedom. An estimable contrast certifies a property of the exported matrix. Statistical uncertainty, model-fitting compatibility, causal interpretation, and biological validity require separate evidence.

This project complements [OpenOmicsBench](https://github.com/vxxqv/openomicsbench). OpenOmicsBench validates supported benchmarking inputs and compares downstream results. Omics Design Audit works on an explicit matrix from a user's own software, including rank-deficient matrices with a mix of estimable and blocked contrasts.

- [Base R examples and independent cross-checks](integrations/r/README.md)
- [Certificate reference and numerical scope](docs/certificates.md)
- [Test and workflow guide](docs/workflow.md)
- [Changelog](CHANGELOG.md)
- [License](LICENSE) · [Cite this software](CITATION.cff) · [Report a security issue](SECURITY.md)
