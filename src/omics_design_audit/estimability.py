"""Exact linear estimability for an explicitly encoded design matrix."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from fractions import Fraction

MAX_ROWS = 512
MAX_COLUMNS = 64
MAX_VALUE_BITS = 128
MAX_INTERMEDIATE_BITS = 8_192

Exact = int | Fraction
Vector = tuple[Fraction, ...]


def _limited(value: Fraction, bits: int, message: str) -> Fraction:
    if value.numerator.bit_length() > bits or value.denominator.bit_length() > bits:
        raise ValueError(message)
    return value


def _input_value(value: Exact) -> Fraction:
    if type(value) is int:
        value = Fraction(value)
    if not isinstance(value, Fraction):
        raise ValueError("Design entries and contrast weights must be exact integers or fractions.")
    return _limited(value, MAX_VALUE_BITS, f"Input fractions are limited to {MAX_VALUE_BITS} bits per part.")


def _intermediate(value: Fraction) -> Fraction:
    return _limited(value, MAX_INTERMEDIATE_BITS, "Design arithmetic exceeded the intermediate fraction limit.")


def _dot(left: Vector, right: Vector) -> Fraction:
    total = Fraction(0)
    for a, b in zip(left, right, strict=True):
        if a and b:
            total = _intermediate(total + a * b)
    return total


@dataclass(frozen=True)
class ContrastAssessment:
    estimable: bool
    nullspace_dots: Vector
    witness: Vector | None
    witness_dot: Fraction | None
    row_weights: Vector | None


@dataclass(frozen=True)
class DesignAnalysis:
    row_count: int
    column_count: int
    rank: int
    residual_df: int
    pivot_columns: tuple[int, ...]
    nullspace: tuple[Vector, ...]
    basis_rows: tuple[int, ...] = field(repr=False)
    basis_transpose_inverse: tuple[Vector, ...] = field(repr=False)

    def check_contrast(self, vector: Sequence[Exact]) -> ContrastAssessment:
        """Return an exact witness for the supplied coefficient-space contrast."""
        if len(vector) != self.column_count:
            raise ValueError("Contrast width must match the design's coefficient count.")
        contrast = tuple(_input_value(value) for value in vector)
        dots = tuple(_dot(contrast, direction) for direction in self.nullspace)
        for index, value in enumerate(dots):
            if value:
                return ContrastAssessment(False, dots, self.nullspace[index], value, None)

        # The independent sample rows span the row space. Match their coordinates
        # on the pivot columns, which determine all other row-space coordinates.
        pivot_values = tuple(contrast[column] for column in self.pivot_columns)
        weights = [Fraction(0)] * self.row_count
        for row, inverse_row in zip(self.basis_rows, self.basis_transpose_inverse, strict=True):
            weights[row] = _dot(inverse_row, pivot_values)
        return ContrastAssessment(True, dots, None, None, tuple(weights))


def _reduce(rows: list[list[Fraction]], pivot_width: int) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Reduce rows in place and return pivot columns and original pivot-row indices."""
    order = list(range(len(rows)))
    pivots: list[int] = []
    width = len(rows[0])
    for column in range(pivot_width):
        rank = len(pivots)
        chosen = next((index for index in range(rank, len(rows)) if rows[index][column]), None)
        if chosen is None:
            continue
        rows[rank], rows[chosen] = rows[chosen], rows[rank]
        order[rank], order[chosen] = order[chosen], order[rank]
        pivot = rows[rank]
        divisor = pivot[column]
        pivot[column] = Fraction(1)
        if divisor != 1:
            for j in range(column + 1, width):
                if pivot[j]:
                    pivot[j] = _intermediate(pivot[j] / divisor)
        for index, row in enumerate(rows):
            if index == rank or not row[column]:
                continue
            factor = row[column]
            row[column] = Fraction(0)
            for j in range(column + 1, width):
                if pivot[j]:
                    row[j] = _intermediate(row[j] - factor * pivot[j])
        pivots.append(column)
        if len(pivots) == len(rows):
            break
    return tuple(pivots), tuple(order[:len(pivots)])


def _nullspace(rows: list[list[Fraction]], pivots: tuple[int, ...], width: int) -> tuple[Vector, ...]:
    pivot_set = set(pivots)
    basis = []
    for column in range(width):
        if column in pivot_set:
            continue
        vector = [Fraction(0)] * width
        vector[column] = Fraction(1)
        for index, pivot in enumerate(pivots):
            vector[pivot] = -rows[index][column]
        basis.append(tuple(vector))
    return tuple(basis)


def _basis_inverse(matrix: tuple[Vector, ...], pivots: tuple[int, ...], basis: tuple[int, ...]) -> tuple[Vector, ...]:
    rank = len(pivots)
    if not rank:
        return ()
    # Invert the transpose of the square submatrix at the selected rows and columns.
    augmented = [
        [matrix[row][column] for row in basis] + [Fraction(i == j) for j in range(rank)]
        for i, column in enumerate(pivots)
    ]
    inverse_pivots, _ = _reduce(augmented, rank)
    if len(inverse_pivots) != rank:
        raise RuntimeError("Internal error: the selected pivot basis is singular.")
    return tuple(tuple(row[rank:]) for row in augmented)


def analyze_design(matrix: Sequence[Sequence[Exact]]) -> DesignAnalysis:
    """Analyze a nonempty rectangular matrix, retaining its input row and column order."""
    row_count = len(matrix)
    if not 1 <= row_count <= MAX_ROWS:
        raise ValueError(f"Design must contain between 1 and {MAX_ROWS} rows.")
    if not isinstance(matrix[0], Sequence):
        raise ValueError("Design rows must be sequences of exact values.")
    column_count = len(matrix[0])
    if not 1 <= column_count <= MAX_COLUMNS:
        raise ValueError(f"Design must contain between 1 and {MAX_COLUMNS} columns.")
    if any(not isinstance(row, Sequence) or len(row) != column_count for row in matrix):
        raise ValueError("Design must be rectangular.")
    original = tuple(tuple(_input_value(item) for item in row) for row in matrix)
    reduced = [list(row) for row in original]
    pivots, basis = _reduce(reduced, column_count)
    rank = len(pivots)
    return DesignAnalysis(
        row_count=row_count,
        column_count=column_count,
        rank=rank,
        residual_df=row_count - rank,
        pivot_columns=pivots,
        nullspace=_nullspace(reduced, pivots, column_count),
        basis_rows=basis,
        basis_transpose_inverse=_basis_inverse(original, pivots, basis),
    )
