"""Command-line interface for csvjoin.

Joins two CSV files on one or more key columns and writes the result
as CSV to stdout (or to a file with ``--output``).
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Sequence

from .join import JoinError, join_tables, read_csv, write_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csvjoin",
        description=(
            "Join two CSV files on one or more key columns "
            "(inner, left, right or full outer join)."
        ),
    )
    parser.add_argument("left", help="left CSV file ('-' reads stdin)")
    parser.add_argument("right", help="right CSV file")
    parser.add_argument(
        "--on",
        dest="on",
        action="append",
        metavar="COL",
        help="key column present in both files (repeatable for composite keys)",
    )
    parser.add_argument(
        "--left-on",
        dest="left_on",
        action="append",
        metavar="COL",
        help="key column in the left file (pairs with --right-on)",
    )
    parser.add_argument(
        "--right-on",
        dest="right_on",
        action="append",
        metavar="COL",
        help="key column in the right file (pairs with --left-on)",
    )
    parser.add_argument(
        "--how",
        choices=["inner", "left", "right", "full"],
        default="inner",
        help="join type (default: inner)",
    )
    parser.add_argument(
        "--prefix-left",
        metavar="PREFIX",
        help="prefix for colliding columns coming from the left file",
    )
    parser.add_argument(
        "--prefix-right",
        metavar="PREFIX",
        help="prefix for colliding columns coming from the right file",
    )
    parser.add_argument(
        "--select",
        metavar="COL,...",
        help="comma-separated list of output columns to keep",
    )
    parser.add_argument(
        "--sort-by",
        metavar="COL",
        help="sort output rows by this column (empty values last)",
    )
    parser.add_argument(
        "--output",
        "-o",
        metavar="FILE",
        help="write output to FILE instead of stdout",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="print row counts (left/right/matched/output) to stderr",
    )
    return parser


def _resolve_keys(args: argparse.Namespace) -> tuple[List[str], List[str]]:
    if args.on and (args.left_on or args.right_on):
        raise JoinError("use either --on or --left-on/--right-on, not both")
    if args.on:
        return list(args.on), list(args.on)
    if args.left_on or args.right_on:
        if not args.left_on or not args.right_on:
            raise JoinError("--left-on and --right-on must be given together")
        return list(args.left_on), list(args.right_on)
    raise JoinError("a key is required: use --on COL (or --left-on/--right-on)")


def _read_table(path: str, side: str):
    """Open a CSV file (or stdin) and read it into a table."""
    if path == "-":
        return read_csv(sys.stdin, side)
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return read_csv(handle, side)
    except OSError as exc:
        raise JoinError(f"cannot read {side} file {path!r}: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise JoinError(f"cannot read {side} file {path!r}: not valid UTF-8 ({exc})") from exc


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        left_keys, right_keys = _resolve_keys(args)
        left = _read_table(args.left, "left")
        right = _read_table(args.right, "right")
        select = (
            [c.strip() for c in args.select.split(",") if c.strip()]
            if args.select
            else None
        )
        fields, rows, stats = join_tables(
            left,
            right,
            left_keys,
            right_keys,
            how=args.how,
            prefix_left=args.prefix_left,
            prefix_right=args.prefix_right,
            select=select,
            sort_by=args.sort_by,
        )
    except JoinError as exc:
        print(f"csvjoin: error: {exc}", file=sys.stderr)
        return 1

    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8", newline="") as handle:
                write_csv(handle, fields, rows)
        except OSError as exc:
            print(
                f"csvjoin: error: cannot write output file {args.output!r}: {exc.strerror}",
                file=sys.stderr,
            )
            return 1
    else:
        write_csv(sys.stdout, fields, rows)

    if args.stats:
        print(f"csvjoin: {stats.format()}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
