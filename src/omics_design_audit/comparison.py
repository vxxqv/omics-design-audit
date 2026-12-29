"""Compare two exported matrices against the same contrast definitions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .receipt import MAX_RECEIPT_BYTES, build_counts_report, build_receipt, verify_receipt
from .tabular import Contrasts, ModelMatrix, read_contrasts, read_model

OUTCOMES = {
    (True, True): "retained",
    (True, False): "lost",
    (False, True): "gained",
    (False, False): "still_blocked",
}


def _verified(model: ModelMatrix, contrasts: Contrasts) -> dict[str, Any]:
    receipt = build_receipt(model, contrasts, None)
    if len(json.dumps(receipt, ensure_ascii=True, indent=2)) + 1 > MAX_RECEIPT_BYTES:
        raise ValueError("receipt exceeds the 16 MiB size limit")
    verify_receipt(receipt, model, contrasts, None)
    return receipt


def compare_models(
    baseline: Path, candidate: Path, contrasts: Path, *, counts_only: bool = False
) -> dict[str, Any]:
    """Read a single contrast file and permute it into the candidate's column order."""
    left, right = read_model(baseline), read_model(candidate)
    if set(left.columns) != set(right.columns):
        raise ValueError("both models must have the same set of coefficient names")
    planned = read_contrasts(contrasts, left.columns)
    order = [left.columns.index(name) for name in right.columns]
    reordered = Contrasts(
        planned.names,
        tuple(tuple(vector[i] for i in order) for vector in planned.vectors),
        planned.sha256,
    )
    before = _verified(left, planned)
    after = _verified(right, reordered)
    totals = dict.fromkeys(OUTCOMES.values(), 0)
    rows = []
    for old, new in zip(before["contrasts"], after["contrasts"], strict=True):
        outcome = OUTCOMES[old["estimable"], new["estimable"]]
        totals[outcome] += 1
        rows.append({"name": old["name"], "outcome": outcome})

    shared = len(set(left.sample_ids).intersection(right.sample_ids))
    report = {
        "format": "omics-design-audit/comparison-counts-v1" if counts_only else "omics-design-audit/comparison-v1",
        "status": "loss" if totals["lost"] else "no_loss",
        "baseline": build_counts_report(before)["design"],
        "candidate": build_counts_report(after)["design"],
        "samples": {
            "shared": shared,
            "removed": len(left.sample_ids) - shared,
            "added": len(right.sample_ids) - shared,
        },
        "outcomes": totals,
    }
    if not counts_only:
        report["inputs"] = {
            "baseline_sha256": left.sha256,
            "candidate_sha256": right.sha256,
            "contrasts_sha256": planned.sha256,
        }
        report["contrasts"] = rows
    return report
