"""Check a pinned installation with the repository's synthetic CSV fixtures."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
COMMAND = [sys.executable, "-I", "-m", "omics_design_audit"]


def check(directory, expected, *arguments):
    result = subprocess.run(
        [*COMMAND, *map(str, arguments)], cwd=directory,
        capture_output=True, text=True, timeout=30, check=False,
    )
    if result.returncode != expected:
        raise RuntimeError(
            f"{arguments[0]} exited {result.returncode}, expected {expected}: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def inputs(fixture, contrasts=None):
    source = EXAMPLES / fixture
    return [
        "--model", source / "model.csv",
        "--contrasts", contrasts or source / "contrasts.csv",
        "--feature-table", source / "feature-table.tsv",
    ]


def main():
    if sys.prefix == sys.base_prefix:
        raise RuntimeError("Run this smoke check with the freshly installed virtual environment's Python")
    with tempfile.TemporaryDirectory(prefix="omics-design-audit-") as work:
        directory = Path(work)
        version = check(directory, 0, "--version").rsplit(maxsplit=1)[-1]
        if version != "0.1.0":
            raise RuntimeError(f"Expected Omics Design Audit 0.1.0, found {version}")

        for fixture, status, rank, estimable in (
            ("paired", 0, 3, [True]),
            ("confounded", 1, 2, [False, True]),
        ):
            receipt = directory / f"{fixture}.json"
            source = inputs(fixture)
            check(directory, status, "audit", *source, "--output", receipt)
            record = json.loads(receipt.read_text(encoding="utf-8"))
            outcomes = [row["estimable"] for row in record["contrasts"]]
            if record["design"]["rank"] != rank or outcomes != estimable:
                raise RuntimeError(f"Unexpected rank or estimability in the {fixture} receipt")
            check(directory, 0, "verify", receipt, *source)
            print(f"{fixture}: audit exited {status}, receipt verified")

        invalid = directory / "invalid.json"
        mismatch = inputs("paired", EXAMPLES / "confounded" / "contrasts.csv")
        check(directory, 2, "audit", *mismatch, "--output", invalid)
        if invalid.exists():
            raise RuntimeError("Invalid inputs produced a receipt")
        print("invalid columns: audit exited 2, no receipt created")


if __name__ == "__main__":
    main()
