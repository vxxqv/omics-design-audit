"""Compare the CLI receipts with the exported independent R reference."""

import csv
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        return reader.fieldnames, list(reader)


def check_case(directory):
    model = directory / "model.csv"
    contrasts = directory / "contrasts.csv"
    receipt_path = directory / "receipt.json"
    _, reference = read_csv(directory / "r-reference.csv")
    expected = [(row["contrast"], row["estimable"] == "TRUE") for row in reference]
    expected_exit = 0 if all(estimable for _, estimable in expected) else 1
    command = [sys.executable, "-m", "omics_design_audit"]
    inputs = ["--model", str(model), "--contrasts", str(contrasts)]
    audit = subprocess.run([*command, "audit", *inputs, "--output", str(receipt_path)])
    if audit.returncode != expected_exit:
        raise ValueError(f"audit exited {audit.returncode}, expected {expected_exit}")

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    rank = receipt["design"]["rank"]
    residual_df = receipt["design"]["residual_df"]
    if any((rank, residual_df) != (int(row["rank"]), int(row["residual_df"])) for row in reference):
        raise ValueError("rank or residual degrees of freedom differ from base R")
    results = receipt["contrasts"]
    if [(row["name"], row["estimable"]) for row in results] != expected:
        raise ValueError("contrast names, order or classifications differ from base R")

    columns, _ = read_csv(model)
    if columns != ["sample_id", *receipt["design"]["columns"]]:
        raise ValueError("receipt changed the design coefficient names or order")
    fields, weights = read_csv(contrasts)
    if fields != ["contrast", *columns[1:]]:
        raise ValueError("exported contrast columns differ from the model")
    for result, row in zip(results, weights, strict=True):
        exported = [Fraction(row[name]) for name in columns[1:]]
        if result["name"] != row["contrast"] or list(map(Fraction, result["coefficients"])) != exported:
            raise ValueError(f"receipt changed the coefficients for {row['contrast']}")

    subprocess.run([*command, "verify", str(receipt_path), *inputs], check=True)
    print(f"{directory.name}: rank {rank}, residual df {residual_df}, "
          f"{len(expected)} contrast classifications agree with R", flush=True)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python integrations/r/check_receipts.py OUTPUT_DIRECTORY")
    root = Path(sys.argv[1])
    for case in ("paired", "aliased", "missing-interaction"):
        try:
            check_case(root / case)
        except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
            raise SystemExit(f"{case}: {error}") from error


if __name__ == "__main__":
    main()
