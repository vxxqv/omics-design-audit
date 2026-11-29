"""Command line interface for exact contrast auditing."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from . import __version__
from .receipt import MAX_RECEIPT_BYTES, build_receipt, verify_receipt
from .tabular import read_contrasts, read_model, read_sample_header


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    modes = parser.add_subparsers(dest="mode", required=True)
    audit = modes.add_parser("audit", help="compute exact contrast certificates")
    audit.add_argument("--output", type=Path, help="create a new JSON file (default: standard output)")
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


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        model = read_model(args.model)
        contrasts = read_contrasts(args.contrasts, model.columns)
        alignment = read_sample_header(args.feature_table, model.sample_ids) if args.feature_table else None
        if args.mode == "verify":
            count = verify_receipt(_load_receipt(args.receipt), model, contrasts, alignment)
            print(f"Verified rank and {count} contrast certificate{'s' if count != 1 else ''}.")
            return 0
        receipt = build_receipt(model, contrasts, alignment)
        payload = json.dumps(receipt, ensure_ascii=True, indent=2) + "\n"
        if len(payload) > MAX_RECEIPT_BYTES:
            raise ValueError("receipt exceeds the 16 MiB size limit")
        if args.output is None:
            sys.stdout.write(payload)
        else:
            with args.output.open("x", encoding="utf-8", newline="\n") as destination:
                destination.write(payload)
        passed = all(contrast["estimable"] for contrast in receipt["contrasts"])
        return 0 if passed and (alignment is None or alignment.status != "mismatch") else 1
    except (ArithmeticError, OSError, ValueError, csv.Error) as error:
        print(f"omics-design-audit: {error}", file=sys.stderr)
        return 2
