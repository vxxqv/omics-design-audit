"""Replay the installed comparison CLI and its exit contract on the revision fixture."""

import json
from pathlib import Path
import subprocess
import sys

CASE = Path(__file__).resolve().parents[2] / "examples" / "revision"


def run(candidate: str, expected: int) -> dict:
    result = subprocess.run(
        [sys.executable, "-m", "omics_design_audit", "compare",
         "--baseline", CASE / "baseline.csv", "--candidate", CASE / candidate,
         "--contrasts", CASE / "contrasts.csv", "--counts-only"],
        capture_output=True, check=False, text=True, timeout=30,
    )
    if result.returncode != expected or result.stderr:
        raise RuntimeError(f"Unexpected comparison exit {result.returncode}: {result.stderr}")
    return json.loads(result.stdout)


if __name__ == "__main__":
    if run("candidate.csv", 1) != json.loads((CASE / "counts.json").read_bytes()):
        raise RuntimeError("Loss summary differs from the recorded example")
    repeated = run("baseline.csv", 0)
    if repeated["outcomes"]["lost"] or repeated["outcomes"]["still_blocked"] != 2:
        raise RuntimeError("Unchanged baseline was classified incorrectly")
    print("Verified both a rank-preserving loss and an unchanged blocked design.")
