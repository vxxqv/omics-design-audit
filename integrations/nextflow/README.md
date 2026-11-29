# Check contrasts before model fitting in Nextflow

Run this preflight after your formula and count-table header have been exported. It uses Omics Design Audit 0.1.0 and Nextflow 26.10.7. Provide a design CSV, a contrast CSV and a feature-table TSV with sample IDs in the header. These steps use the local executor and the installed command.

1. Install the [0.1.0 command](https://github.com/vxxqv/omics-design-audit/releases/tag/v0.1.0) into the environment used by Nextflow. Confirm `omics-design-audit --version`.
2. Run the paired synthetic fixture from the repository root.

```sh
nextflow run integrations/nextflow/main.nf \
  --model examples/paired/model.csv --contrasts examples/paired/contrasts.csv \
  --features examples/paired/feature-table.tsv -output-dir paired-preflight
cat paired-preflight/audit.status
```

The workflow independently checks the generated receipt against the same inputs. It publishes `receipt.json` and `audit.status` as ordinary files. Status is `0` when all requested contrasts are estimable and the sample header aligns. Status is `1` when at least one contrast is blocked or the sample IDs disagree. The status marker lets a downstream gate stop fitting after the receipt has been saved.

```sh
test "$(cat paired-preflight/audit.status)" = 0
```

Use a fresh output directory for each run. For an intentionally blocked case, replace each `examples/paired/` path with `examples/confounded/` and choose `confounded-preflight`. The report and status marker still publish. An input or verification error fails the process.

[Workflow output copying](https://docs.seqera.io/nextflow/tutorials/workflow-outputs) · [Project documentation](https://vxxqv.github.io/omics-design-audit/)
