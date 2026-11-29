"""Read explicit model matrices and named contrasts without guessing a formula."""

from __future__ import annotations

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import io
from pathlib import Path
import re


MAX_TABLE_BYTES = 4 * 1024 * 1024
MAX_ROWS = 512
MAX_COLUMNS = 64
MAX_CONTRASTS = 32
MAX_CELL_CHARS = 256
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:/[0-9]+|\.[0-9]+)?|\.[0-9]+)\Z")


@dataclass(frozen=True)
class ModelMatrix:
    columns: tuple[str, ...]
    sample_ids: tuple[str, ...]
    rows: tuple[tuple[Fraction, ...], ...]
    sha256: str


@dataclass(frozen=True)
class Contrasts:
    names: tuple[str, ...]
    vectors: tuple[tuple[Fraction, ...], ...]
    sha256: str


@dataclass(frozen=True)
class Alignment:
    missing_from_header: tuple[str, ...]
    absent_from_model: tuple[str, ...]
    header_positions: tuple[int, ...] | None
    sha256: str

    @property
    def status(self) -> str:
        if self.header_positions is None:
            return "mismatch"
        if self.header_positions == tuple(range(1, len(self.header_positions) + 1)):
            return "aligned"
        return "reordered"


def _delimiter(path: Path) -> str:
    if path.suffix.lower() == ".csv":
        return ","
    if path.suffix.lower() == ".tsv":
        return "\t"
    raise ValueError(f"{path.name}: expected a .csv or .tsv file")


def _table(path: Path) -> tuple[Iterator[list[str]], str]:
    delimiter = _delimiter(path)
    with path.open("rb") as source:
        raw = source.read(MAX_TABLE_BYTES + 1)
    if len(raw) > MAX_TABLE_BYTES:
        raise ValueError(f"{path.name}: input exceeds {MAX_TABLE_BYTES} bytes")
    decoded = raw.decode("utf-8-sig")
    return csv.reader(io.StringIO(decoded, newline=""), delimiter=delimiter, strict=True), sha256(raw).hexdigest()


def _label(value: str, location: str) -> str:
    if (
        not value
        or len(value) > MAX_CELL_CHARS
        or value != value.strip()
        or any(not char.isprintable() for char in value)
    ):
        raise ValueError(f"{location}: invalid or empty label {value[:40]!r}")
    return value


def _unique(values: tuple[str, ...], location: str) -> None:
    seen: set[str] = set()
    for index, value in enumerate(values, 1):
        _label(value, f"{location}, position {index}")
        if value in seen:
            raise ValueError(f"{location}, position {index}: duplicate label {value!r}")
        seen.add(value)


def _fraction(value: str, location: str) -> Fraction:
    if len(value) > 128 or not _NUMBER.fullmatch(value):
        raise ValueError(f"{location}: expected an integer, decimal or fraction")
    try:
        number = Fraction(value)
    except ZeroDivisionError as error:
        raise ValueError(f"{location}: fraction denominator is zero") from error
    if max(number.numerator.bit_length(), number.denominator.bit_length()) > 128:
        raise ValueError(f"{location}: rational value exceeds the 128-bit input limit")
    return number


def read_model(path: Path) -> ModelMatrix:
    reader, digest = _table(path)
    header = next(reader, [])
    if len(header) < 2 or header[0] != "sample_id" or len(header) > MAX_COLUMNS + 1:
        raise ValueError(f"{path.name}: expected sample_id followed by 1–{MAX_COLUMNS} model columns")
    columns = tuple(header[1:])
    _unique(columns, f"{path.name} coefficient header")
    sample_ids: list[str] = []
    rows: list[tuple[Fraction, ...]] = []
    for record, fields in enumerate(reader, 2):
        if len(rows) == MAX_ROWS:
            raise ValueError(f"{path.name}: maximum model size is {MAX_ROWS} samples")
        if len(fields) != len(header):
            raise ValueError(f"{path.name} record {record}: expected {len(header)} fields, got {len(fields)}")
        sample_ids.append(fields[0])
        rows.append(tuple(_fraction(value, f"{path.name} record {record}, {name}") for name, value in zip(columns, fields[1:])))
    if not rows:
        raise ValueError(f"{path.name}: expected at least one model row")
    _unique(tuple(sample_ids), f"{path.name} sample IDs (excluding the header)")
    return ModelMatrix(columns, tuple(sample_ids), tuple(rows), digest)


def read_contrasts(path: Path, columns: tuple[str, ...]) -> Contrasts:
    reader, digest = _table(path)
    header = next(reader, [])
    if not header or header[0] != "contrast" or len(header) != len(columns) + 1:
        raise ValueError(f"{path.name}: expected contrast followed by the model coefficient names")
    supplied = tuple(header[1:])
    _unique(supplied, f"{path.name} contrast header")
    if set(supplied) != set(columns):
        raise ValueError(f"{path.name}: missing {sorted(set(columns) - set(supplied))!r}, unexpected {sorted(set(supplied) - set(columns))!r}")
    positions = {column: index for index, column in enumerate(supplied, 1)}
    names: list[str] = []
    vectors: list[tuple[Fraction, ...]] = []
    for record, fields in enumerate(reader, 2):
        if len(names) == MAX_CONTRASTS:
            raise ValueError(f"{path.name}: maximum is {MAX_CONTRASTS} contrasts")
        if len(fields) != len(header):
            raise ValueError(f"{path.name} record {record}: expected {len(header)} fields, got {len(fields)}")
        names.append(fields[0])
        vector = tuple(_fraction(fields[positions[column]], f"{path.name} record {record}, {column}") for column in columns)
        if not any(vector):
            raise ValueError(f"{path.name} record {record}: all contrast coefficients are zero")
        vectors.append(vector)
    if not names:
        raise ValueError(f"{path.name}: expected at least one contrast row")
    _unique(tuple(names), f"{path.name} contrast names (excluding the header)")
    return Contrasts(tuple(names), tuple(vectors), digest)


def read_sample_header(path: Path, model_ids: tuple[str, ...]) -> Alignment:
    """Reconcile a feature table's header without reading its measurement rows."""
    delimiter = _delimiter(path)
    with path.open("rb") as source:
        raw_header = source.readline(MAX_TABLE_BYTES + 1)
    if len(raw_header) > MAX_TABLE_BYTES:
        raise ValueError(f"{path.name}: sample header exceeds {MAX_TABLE_BYTES} bytes")
    reader = csv.reader([raw_header.decode("utf-8-sig")], delimiter=delimiter, strict=True)
    header = next(reader, [])
    if len(header) < 2 or len(header) > MAX_ROWS + 1:
        raise ValueError(f"{path.name}: expected a feature-ID column followed by 1–{MAX_ROWS} sample columns")
    samples = tuple(header[1:])
    _unique(samples, f"{path.name} feature table sample header")
    positions = {sample: index for index, sample in enumerate(samples, 1)}
    model_set = set(model_ids)
    missing = tuple(sample for sample in model_ids if sample not in positions)
    unexpected = tuple(sample for sample in samples if sample not in model_set)
    order = None if missing or unexpected else tuple(positions[sample] for sample in model_ids)
    return Alignment(missing, unexpected, order, sha256(raw_header).hexdigest())
