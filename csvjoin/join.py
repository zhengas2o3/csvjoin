"""Core join logic for csvjoin.

Reads CSV tables into (fieldnames, rows) pairs and joins them on one or
more key columns.  Pure Python standard library, zero third-party
dependencies.

Duplicate keys produce the cartesian product of the matching groups:
if a key appears twice on the left and three times on the right, the
output contains six rows for that key.
"""

from __future__ import annotations

import csv
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = ["JoinError", "JoinStats", "read_csv", "join_tables"]

#: A table is a header plus a list of row dicts (missing cells are "").
Row = Dict[str, str]
Table = Tuple[List[str], List[Row]]


class JoinError(Exception):
    """A user-facing error: bad input, missing key column, bad option."""


class JoinStats:
    """Row counts for one join, used by ``--stats`` and the CLI."""

    def __init__(self, left: int, right: int, matched: int, output: int) -> None:
        self.left = left
        self.right = right
        self.matched = matched  # number of (left, right) pairs joined
        self.output = output

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"JoinStats(left={self.left}, right={self.right}, "
            f"matched={self.matched}, output={self.output})"
        )

    def format(self) -> str:
        return (
            f"left: {self.left} rows\n"
            f"right: {self.right} rows\n"
            f"matched: {self.matched} pairs\n"
            f"output: {self.output} rows"
        )


def read_csv(file_obj, source_name: str) -> Table:
    """Read a CSV file object into (fieldnames, rows).

    Raises JoinError if the file has no header row.
    """
    reader = csv.DictReader(file_obj)
    if reader.fieldnames is None:
        raise JoinError(f"{source_name}: empty file (no header row)")
    fieldnames = list(reader.fieldnames)
    rows: List[Row] = []
    for row in reader:
        # DictReader gives None for missing trailing cells and puts
        # extras under the None key; normalise both to "".
        clean: Row = {}
        for name in fieldnames:
            value = row.get(name)
            clean[name] = "" if value is None else value
        rows.append(clean)
    return fieldnames, rows


def _check_keys(fieldnames: Sequence[str], keys: Sequence[str], side: str) -> None:
    missing = [key for key in keys if key not in fieldnames]
    if missing:
        plural = "s" if len(missing) > 1 else ""
        raise JoinError(
            f"key column{plural} {', '.join(repr(m) for m in missing)} "
            f"not found in {side} table "
            f"(columns: {', '.join(fieldnames)})"
        )


def _key_tuple(row: Row, keys: Sequence[str]) -> Tuple[str, ...]:
    return tuple(row.get(key, "") for key in keys)


def _resolve_output_columns(
    left_fields: Sequence[str],
    right_fields: Sequence[str],
    left_keys: Sequence[str],
    right_keys: Sequence[str],
    prefix_left: Optional[str],
    prefix_right: Optional[str],
) -> Tuple[List[str], Dict[str, str], Dict[str, str]]:
    """Work out the output column names.

    Key columns appear once, under the left key name.  Non-key columns
    that collide on both sides are renamed: with a prefix, the prefixed
    name is used; without one, ``_left`` / ``_right`` suffixes are added.

    Returns (output_fields, left_renames, right_renames) where the rename
    maps are original name -> output name.
    """
    right_key_set = set(right_keys)
    left_renames: Dict[str, str] = {}
    right_renames: Dict[str, str] = {}

    left_names = set(left_fields)
    right_nonkey = [c for c in right_fields if c not in right_key_set]
    collisions = {c for c in right_nonkey if c in left_names}

    for col in left_fields:
        if col in collisions:
            if prefix_left:
                left_renames[col] = prefix_left + col
            elif not prefix_right:
                left_renames[col] = col + "_left"
            # prefix_right only: the left column keeps its plain name.

    for col in right_nonkey:
        if col in collisions:
            if prefix_right:
                right_renames[col] = prefix_right + col
            elif not prefix_left:
                right_renames[col] = col + "_right"
            # prefix_left only: the right column keeps its plain name.

    # A renamed column must not collide with an existing output name;
    # fall back to an explicit suffix in that rare case.
    output_fields: List[str] = []
    seen = set()
    for col in left_fields:
        out = left_renames.get(col, col)
        if out in seen and col in collisions:
            out = out + "_left"
        left_renames[col] = out
        output_fields.append(out)
        seen.add(out)
    for col in right_nonkey:
        out = right_renames.get(col, col)
        if out in seen:
            out = out + "_right"
        right_renames[col] = out
        output_fields.append(out)
        seen.add(out)
    return output_fields, left_renames, right_renames


def join_tables(
    left: Table,
    right: Table,
    left_keys: Sequence[str],
    right_keys: Optional[Sequence[str]] = None,
    how: str = "inner",
    prefix_left: Optional[str] = None,
    prefix_right: Optional[str] = None,
    select: Optional[Sequence[str]] = None,
    sort_by: Optional[str] = None,
) -> Tuple[List[str], List[Row], JoinStats]:
    """Join two tables on their key columns.

    ``how`` is one of ``inner`` (default), ``left``, ``right`` or
    ``full``.  Returns (fieldnames, rows, stats).  Rows are dicts keyed
    by output column name; cells from the unmatched side of an outer
    join are ``None`` (written as empty fields by the CSV writer).
    """
    if how not in ("inner", "left", "right", "full"):
        raise JoinError(
            f"unknown join type {how!r} (expected inner, left, right or full)"
        )
    if right_keys is None:
        right_keys = left_keys
    if len(left_keys) != len(right_keys):
        raise JoinError(
            f"left and right key lists have different lengths "
            f"({len(left_keys)} vs {len(right_keys)})"
        )
    if not left_keys:
        raise JoinError("at least one key column is required (use --on)")

    left_fields, left_rows = left
    right_fields, right_rows = right
    _check_keys(left_fields, left_keys, "left")
    _check_keys(right_fields, right_keys, "right")

    output_fields, left_renames, right_renames = _resolve_output_columns(
        left_fields, right_fields, left_keys, right_keys, prefix_left, prefix_right
    )

    # Index the right table by key, preserving file order inside a group.
    right_index: Dict[Tuple[str, ...], List[Row]] = {}
    for row in right_rows:
        right_index.setdefault(_key_tuple(row, right_keys), []).append(row)
    left_index: Dict[Tuple[str, ...], List[Row]] = {}
    for row in left_rows:
        left_index.setdefault(_key_tuple(row, left_keys), []).append(row)

    def merged(left_row: Optional[Row], right_row: Optional[Row]) -> Row:
        out: Row = {}
        for col in left_fields:
            out_col = left_renames[col]
            if left_row is not None:
                out[out_col] = left_row.get(col, "")
            elif col in left_keys:
                # Key value comes from the right side in right/full joins.
                idx = list(left_keys).index(col)
                out[out_col] = right_row.get(right_keys[idx], "") if right_row else ""
            else:
                out[out_col] = None
        for col in right_fields:
            if col in right_keys:
                continue
            out_col = right_renames[col]
            out[out_col] = right_row.get(col, "") if right_row is not None else None
        return out

    result: List[Row] = []
    matched = 0

    if how in ("inner", "left", "full"):
        for left_row in left_rows:
            key = _key_tuple(left_row, left_keys)
            matches = right_index.get(key, [])
            if matches:
                matched += len(matches)
                for right_row in matches:
                    result.append(merged(left_row, right_row))
            elif how in ("left", "full"):
                result.append(merged(left_row, None))

    if how in ("right", "full"):
        for right_row in right_rows:
            key = _key_tuple(right_row, right_keys)
            matches = left_index.get(key, [])
            if how == "full":
                # Matched pairs were already emitted in the left pass;
                # only emit right rows with no left match here.
                if not matches:
                    result.append(merged(None, right_row))
                continue
            if matches:
                matched += len(matches)
                for left_row in matches:
                    result.append(merged(left_row, right_row))
            else:
                result.append(merged(None, right_row))

    stats = JoinStats(
        left=len(left_rows), right=len(right_rows), matched=matched, output=len(result)
    )

    fields = output_fields
    if select is not None:
        unknown = [c for c in select if c not in fields]
        if unknown:
            raise JoinError(
                f"selected column{'' if len(unknown) == 1 else 's'} "
                f"{', '.join(repr(u) for u in unknown)} not in output "
                f"(columns: {', '.join(fields)})"
            )
        result = [{c: row.get(c) for c in select} for row in result]
        fields = list(select)

    if sort_by is not None:
        if sort_by not in fields:
            raise JoinError(
                f"sort column {sort_by!r} not in output "
                f"(columns: {', '.join(fields)})"
            )
        # Empty/missing values sort last; the rest sort as strings.
        result.sort(
            key=lambda r: (r.get(sort_by) in (None, ""), str(r.get(sort_by) or ""))
        )

    return fields, result, stats


def write_csv(file_obj, fieldnames: Sequence[str], rows: Iterable[Row]) -> None:
    """Write rows as CSV, turning None cells into empty fields."""
    writer = csv.DictWriter(
        file_obj, fieldnames=list(fieldnames), extrasaction="ignore"
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {name: ("" if row.get(name) is None else row.get(name)) for name in fieldnames}
        )
