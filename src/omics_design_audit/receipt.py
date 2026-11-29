"""Build receipts and check their proofs against the tabular inputs."""

from __future__ import annotations

from fractions import Fraction
import re
from typing import Any

from .tabular import Alignment, Contrasts, ModelMatrix


FORMAT = "omics-design-audit/v1"
COUNTS_FORMAT = "omics-design-audit/counts-v1"
MAX_RECEIPT_BYTES = 16 * 1024 * 1024
_EXACT = re.compile(r"-?(?:0|[1-9][0-9]{0,2466})(?:/[1-9][0-9]{0,2466})?\Z")
_MAX_PROOF_BITS = 8192


def _as_strings(vector: tuple[Fraction, ...]) -> list[str]:
    return [str(value) for value in vector]


def _alignment_data(alignment: Alignment | None) -> dict[str, Any] | None:
    if alignment is None:
        return None
    return {
        "status": alignment.status,
        "header_sha256": alignment.sha256,
        "absent_from_model": list(alignment.absent_from_model),
        "missing_from_header": list(alignment.missing_from_header),
        "header_positions_in_model_order": list(alignment.header_positions) if alignment.header_positions else None,
    }


def build_receipt(model: ModelMatrix, contrasts: Contrasts, alignment: Alignment | None) -> dict[str, Any]:
    from .estimability import analyze_design

    design = analyze_design(model.rows)
    results: list[dict[str, Any]] = []
    for name, vector in zip(contrasts.names, contrasts.vectors):
        result = design.check_contrast(vector)
        if result.estimable:
            assert result.row_weights is not None
            certificate = {"kind": "row_space", "weights": _as_strings(result.row_weights)}
        else:
            assert result.witness is not None and result.witness_dot is not None
            certificate = {"kind": "null_space", "vector": _as_strings(result.witness), "dot": str(result.witness_dot)}
        results.append({"name": name, "coefficients": _as_strings(vector), "estimable": result.estimable, "certificate": certificate})
    return {
        "format": FORMAT,
        "inputs": {"model_sha256": model.sha256, "contrasts_sha256": contrasts.sha256},
        "design": {
            "samples": len(model.rows),
            "columns": list(model.columns),
            "rank": design.rank,
            "residual_df": design.residual_df,
            "certificate": {
                "minor_rows": [index + 1 for index in design.basis_rows],
                "minor_columns": [index + 1 for index in design.pivot_columns],
                "minor_transpose_inverse": [_as_strings(row) for row in design.basis_transpose_inverse],
                "nullspace": [_as_strings(direction) for direction in design.nullspace],
            },
        },
        "alignment": _alignment_data(alignment),
        "contrasts": results,
    }


def build_counts_report(receipt: dict[str, Any]) -> dict[str, Any]:
    """Select only aggregate outcomes from an internally generated proof receipt."""
    design = receipt["design"]
    results = receipt["contrasts"]
    alignment = receipt["alignment"]
    estimable = sum(result["estimable"] for result in results)
    non_estimable = len(results) - estimable
    aligned = alignment is None or alignment["status"] != "mismatch"
    return {
        "format": COUNTS_FORMAT,
        "status": "pass" if non_estimable == 0 and aligned else "blocked",
        "design": {
            "samples": design["samples"],
            "columns": len(design["columns"]),
            "rank": design["rank"],
            "residual_df": design["residual_df"],
        },
        "alignment": None if alignment is None else {
            "status": alignment["status"],
            "absent_from_model": len(alignment["absent_from_model"]),
            "missing_from_header": len(alignment["missing_from_header"]),
        },
        "contrasts": {"total": len(results), "estimable": estimable, "non_estimable": non_estimable},
    }


def _exact_vector(values: object, length: int) -> tuple[Fraction, ...]:
    if not isinstance(values, list) or len(values) != length:
        raise ValueError(f"expected {length} certificate coefficients")
    numbers: list[Fraction] = []
    for value in values:
        if not isinstance(value, str) or not _EXACT.fullmatch(value):
            raise ValueError("certificate coefficients must be exact rational strings")
        number = Fraction(value)
        if str(number) != value or max(number.numerator.bit_length(), number.denominator.bit_length()) > _MAX_PROOF_BITS:
            raise ValueError("certificate coefficients must use canonical fractions")
        numbers.append(number)
    return tuple(numbers)


def _dot(left: tuple[Fraction, ...], right: tuple[Fraction, ...]) -> Fraction:
    total = Fraction(0)
    for a, b in zip(left, right, strict=True):
        if a and b:
            total += a * b
            if max(total.numerator.bit_length(), total.denominator.bit_length()) > 2 * _MAX_PROOF_BITS:
                raise ValueError("certificate verification exceeded the arithmetic limit")
    return total


def _positions(values: object, size: int, limit: int) -> tuple[int, ...]:
    if not isinstance(values, list) or len(values) != size or any(type(value) is not int or not 1 <= value <= limit for value in values):
        raise ValueError("rank certificate has invalid minor positions")
    if len(set(values)) != size:
        raise ValueError("rank certificate repeats a minor position")
    return tuple(value - 1 for value in values)


def _vectors(values: object, count: int, width: int) -> tuple[tuple[Fraction, ...], ...]:
    if not isinstance(values, list) or len(values) != count:
        raise ValueError(f"expected {count} certificate vectors")
    return tuple(_exact_vector(vector, width) for vector in values)


def _check_rank(proof: object, matrix: tuple[tuple[Fraction, ...], ...], rank: int) -> None:
    if not isinstance(proof, dict):
        raise ValueError("missing rank certificate")
    width = len(matrix[0])
    rows = _positions(proof.get("minor_rows"), rank, len(matrix))
    columns = _positions(proof.get("minor_columns"), rank, width)
    inverse = _vectors(proof.get("minor_transpose_inverse"), rank, rank)
    transposed_minor = [tuple(matrix[row][column] for row in rows) for column in columns]
    # A certified invertible minor gives a lower bound on rank.
    for i, inverse_row in enumerate(inverse):
        if any(_dot(inverse_row, column) != (i == j) for j, column in enumerate(zip(*transposed_minor))):
            raise ValueError("rank certificate does not invert the selected minor")

    pivot_set = set(columns)
    free = tuple(column for column in range(width) if column not in pivot_set)
    nullspace = _vectors(proof.get("nullspace"), len(free), width)
    # Identity on the free coordinates proves the kernel vectors are independent.
    for i, direction in enumerate(nullspace):
        if any(direction[column] != (i == j) for j, column in enumerate(free)):
            raise ValueError("rank certificate does not prove independent null-space vectors")
        if any(_dot(row, direction) for row in matrix):
            raise ValueError("rank certificate contains a vector outside the null space")


def _check_certificate(
    result: dict[str, Any], matrix: tuple[tuple[Fraction, ...], ...], vector: tuple[Fraction, ...]
) -> None:
    proof = result.get("certificate")
    if not isinstance(proof, dict):
        raise ValueError("missing certificate")
    if result.get("estimable") is True and proof.get("kind") == "row_space":
        weights = _exact_vector(proof.get("weights"), len(matrix))
        reconstructed = tuple(_dot(column, weights) for column in zip(*matrix))
        if reconstructed == vector:
            return
        raise ValueError("row-space certificate does not reconstruct the contrast")
    if result.get("estimable") is False and proof.get("kind") == "null_space":
        witness = _exact_vector(proof.get("vector"), len(vector))
        observed = _exact_vector([proof.get("dot")], 1)[0]
        if observed and _dot(witness, vector) == observed and all(_dot(row, witness) == 0 for row in matrix):
            return
        raise ValueError("null-space certificate does not separate the contrast from the model rows")
    raise ValueError("certificate kind and estimability flag disagree")


def verify_receipt(
    receipt: object, model: ModelMatrix, contrasts: Contrasts, alignment: Alignment | None
) -> int:
    """Check input identities, rank and every contrast without using elimination."""
    if not isinstance(receipt, dict) or receipt.get("format") != FORMAT:
        raise ValueError(f"expected receipt format {FORMAT}")
    if receipt.get("inputs") != {"model_sha256": model.sha256, "contrasts_sha256": contrasts.sha256}:
        raise ValueError("the model or contrasts do not match the recorded input hashes")
    if receipt.get("alignment") != _alignment_data(alignment):
        raise ValueError("sample alignment does not match the receipt; supply the original feature table when used")
    design = receipt.get("design")
    if not isinstance(design, dict) or design.get("columns") != list(model.columns) or design.get("samples") != len(model.rows):
        raise ValueError("design dimensions or column names do not match the inputs")
    rank = design.get("rank")
    if type(rank) is not int or not 0 <= rank <= min(len(model.columns), len(model.rows)) or design.get("residual_df") != len(model.rows) - rank:
        raise ValueError("invalid rank or residual degrees of freedom in the receipt")
    _check_rank(design.get("certificate"), model.rows, rank)
    results = receipt.get("contrasts")
    if not isinstance(results, list) or len(results) != len(contrasts.names):
        raise ValueError("receipt contrast count does not match the inputs")
    for result, name, vector in zip(results, contrasts.names, contrasts.vectors):
        if not isinstance(result, dict) or result.get("name") != name or result.get("coefficients") != _as_strings(vector):
            raise ValueError(f"contrast {name!r} does not match the input")
        try:
            _check_certificate(result, model.rows, vector)
        except ValueError as error:
            raise ValueError(f"contrast {name!r}: {error}") from error
    return len(results)
