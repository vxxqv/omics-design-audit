# Audit a base R design matrix

Use this example when your model starts with `stats::model.matrix()`. The exporter writes the matrix and contrast rows as UTF-8 CSV. It puts explicit sample IDs first in `model.csv` and contrast names first in `contrasts.csv`. Original coefficient names and column order carry through both files, including `(Intercept)` and interaction names. The synthetic cases use integers and the exact decimal `0.5`.

## Run the examples

From the repository root, with base R and Python 3.11 or later available, run:

```sh
scratch="$(mktemp -d)"
Rscript --vanilla integrations/r/export_cases.R "$scratch/cases"
PYTHONPATH=src python integrations/r/check_receipts.py "$scratch/cases"
```

On PowerShell:

```powershell
$scratch = Join-Path ([System.IO.Path]::GetTempPath()) ("omics-design-r-" + [guid]::NewGuid())
Rscript --vanilla integrations/r/export_cases.R $scratch
$env:PYTHONPATH = (Resolve-Path src).Path
python integrations/r/check_receipts.py $scratch
```

Choose a fresh output directory for each run. The exporter also writes `r-reference.csv` for each case. The checker runs the CLI, compares rank, residual degrees of freedom and each classification, and verifies each certificate against the original exports. For a single model and set of contrasts, use the same inputs directly:

```sh
PYTHONPATH=src python -m omics_design_audit audit \
  --model "$scratch/cases/paired/model.csv" \
  --contrasts "$scratch/cases/paired/contrasts.csv"
```

## Expected results

| Synthetic design | Rank | Residual df | Estimable | Non-estimable | Audit exit |
| --- | ---: | ---: | --- | --- | ---: |
| Paired `~ pair + condition` | 4 | 2 | Treatment, half treatment | None | 0 |
| Aliased `~ batch + condition` | 2 | 4 | Batch plus condition | Batch alone, condition alone | 1 |
| Incomplete `~ group * condition` | 3 | 3 | Treatment effect in the base group | Interaction | 1 |

R computes the reference with `qr(X, LAPACK = FALSE)`. Appending a contrast as another row leaves rank unchanged precisely when it lies in the row space. The reference uses numerical QR on small, simple matrices. Omics Design Audit works on the exact rational values written to CSV and emits certificates that can be independently checked. For a model with floating-point covariates, the exported decimal representation defines the input to the exact audit. [R model matrix documentation](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/model.matrix.html), [R QR documentation](https://stat.ethz.ch/R-manual/R-devel/library/base/html/qr.html)
