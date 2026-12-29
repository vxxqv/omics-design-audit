"""Command line interface for exact contrast auditing."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from . import __version__
from .comparison import compare_models
from .receipt import MAX_RECEIPT_BYTES, build_counts_report, build_receipt, verify_receipt
from .tabular import read_contrasts, read_model, read_sample_header


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="omics-design-audit", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    modes = parser.add_subparsers(dest="mode", required=True)
    audit = modes.add_parser("audit", help="compute exact contrast certificates")
    audit.add_argument("--output", type=Path, help="create a new JSON file (default: standard output)")
    audit.add_argument(
        "--counts-only", action="store_true", help="report aggregate outcomes without labels, hashes or proofs"
    )
    compare = modes.add_parser("compare", help="flag losses of estimability across two model exports")
    compare.add_argument("--baseline", type=Path, required=True, help="original model CSV or TSV")
    compare.add_argument("--candidate", type=Path, required=True, help="revised model CSV or TSV")
    compare.add_argument("--contrasts", type=Path, required=True, help="one contrast table for both exports")
    compare.add_argument("--counts-only", action="store_true", help="omit contrast names and input hashes")
    compare.add_argument("--output", type=Path, help="create a new JSON file (default: standard output)")
    verify = modes.add_parser("verify", help="check rank and contrast certificates against the original inputs")
    verify.add_argument("receipt", type=Path)
    for mode in (audit, verify):
        mode.add_argument("--model", type=Path, required=True, help="CSV or TSV design matrix with sample_id first")
        mode.add_argument("--contrasts", type=Path, required=True, help="CSV or TSV with named contrast rows")
        mode.add_argument("--feature-table", type=Path, help="optional CSV/TSV; only the sample header is read")
    return parser


def _load_receipt(path: Path) -> object:
    with path.open("rb") as source:
        raw = source.read(MAX_RECEIPT_BYTES + 1)
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ValueError("receipt exceeds the 16 MiB size limit")
    return json.loads(raw)


def _write_report(path: Path | None, payload: str) -> None:
    if path is None:
        sys.stdout.write(payload)
    else:
        with path.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write(payload)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    counts_only = args.mode in ("audit", "compare") and args.counts_only
    stage = "reading the model matrix"
    try:
        if args.mode == "compare":
            stage = "checking the two matrices and shared contrasts"
            comparison = compare_models(args.baseline, args.candidate, args.contrasts, counts_only=counts_only)
            stage = "writing the comparison"
            _write_report(args.output, json.dumps(comparison, ensure_ascii=True, indent=2) + "\n")
            return 1 if comparison["status"] == "loss" else 0
        model = read_model(args.model)
        stage = "reading the contrasts"
        contrasts = read_contrasts(args.contrasts, model.columns)
        stage = "reading the feature table header"
        alignment = read_sample_header(args.feature_table, model.sample_ids) if args.feature_table else None
        if args.mode == "verify":
            count = verify_receipt(_load_receipt(args.receipt), model, contrasts, alignment)
            print(f"Verified rank and {count} contrast certificate{'s' if count != 1 else ''}.")
            return 0
        stage = "computing the exact audit"
        receipt = build_receipt(model, contrasts, alignment)
        payload = json.dumps(receipt, ensure_ascii=True, indent=2) + "\n"
        if len(payload) > MAX_RECEIPT_BYTES:
            raise ValueError("receipt exceeds the 16 MiB size limit")
        counts = build_counts_report(receipt)
        if counts_only:
            payload = json.dumps(counts, ensure_ascii=True, indent=2) + "\n"
        stage = "writing the report"
        _write_report(args.output, payload)
        return 0 if counts["status"] == "pass" else 1
    except (ArithmeticError, OSError, ValueError, csv.Error) as error:
        message = (
            f"counts-only audit failed while {stage}. Run a detailed audit privately for more information."
            if counts_only else str(error)
        )
        print(f"omics-design-audit: {message}", file=sys.stderr)
        return 2
