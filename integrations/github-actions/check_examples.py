"""Verify the released counts-only contract on three synthetic cases."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
COMMAND = [sys.executable, "-I", "-m", "omics_design_audit"]
STATES = {0: "Passed", 1: "Blocked", 2: "Invalid input"}


def counts(status, rank, alignment, total, non_estimable):
    return {
        "format": "omics-design-audit/counts-v1",
        "status": status,
        "design": {"samples": 4, "columns": 3, "rank": rank, "residual_df": 4 - rank},
        "alignment": {"status": alignment, "absent_from_model": 0, "missing_from_header": 0},
        "contrasts": {"total": total, "estimable": total - non_estimable, "non_estimable": non_estimable},
    }


def run(directory, *arguments):
    return subprocess.run(
        [*COMMAND, *map(str, arguments)], cwd=directory, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, timeout=30, check=False,
    )


def verify_examples(directory):
    version = run(directory, "--version")
    if version.returncode or version.stdout.strip() != b"omics-design-audit 0.2.0":
        raise ValueError("Unexpected Omics Design Audit version")
    cases = (
        ("Paired design", "paired", "paired", 0, counts("pass", 3, "aligned", 1, 0)),
        ("Confounded design", "confounded", "confounded", 1, counts("blocked", 2, "reordered", 2, 1)),
        ("Mismatched columns", "paired", "confounded", 2, None),
    )
    rows = []
    for label, model, contrasts, expected, aggregate in cases:
        output = directory / f"{expected}.json"
        result = run(
            directory, "audit", "--counts-only", "--model", EXAMPLES / model / "model.csv",
            "--contrasts", EXAMPLES / contrasts / "contrasts.csv",
            "--feature-table", EXAMPLES / model / "feature-table.tsv", "--output", output,
        )
        if result.returncode != expected or result.stdout:
            raise ValueError("Unexpected synthetic gate outcome")
        if expected == 2:
            if output.exists():
                raise ValueError("Invalid input produced a report")
        elif json.loads(output.read_bytes()) != aggregate:
            raise ValueError("Unexpected synthetic counts-only report")
        rows.append(f"| {label} | {STATES[expected]} | {expected} |")
    return rows


def main():
    try:
        with TemporaryDirectory(prefix="oda-examples-") as directory:
            rows = verify_examples(Path(directory))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        print("The synthetic design audit did not match the expected contract.", file=sys.stderr)
        return 1
    print("### Synthetic design audit\n\n| Case | Outcome | Audit exit |\n| --- | --- | --- |")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
