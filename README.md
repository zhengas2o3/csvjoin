# csvjoin

[![Python](https://img.shields.io/badge/python-%3E%3D3.9-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](pyproject.toml)

Join two CSV files on key columns from the command line — inner, left,
right, and full outer joins — with zero third-party dependencies and
only the Python standard library.

csvjoin is a small, predictable tool for the everyday data-wrangling
step of combining two tables: a roster and its scores, an experiment
log and its metadata, a schedule and its resource assignments. It
reads both files, matches rows on one or more key columns, and writes
the joined table as CSV to stdout or to a file.

Duplicate keys produce the cartesian product of the matching groups:
if a key appears twice on the left and three times on the right, the
output contains six rows for that key.

## Features

- **Four join types** — `inner` (default), `left`, `right`, and `full`
  outer joins.
- **Composite keys** — repeat `--on` for multi-column keys.
- **Different key names** — `--left-on` / `--right-on` when the two
  files name the key differently; the key appears once in the output,
  under the left name.
- **Column collisions handled** — `--prefix-left` / `--prefix-right`
  disambiguate shared non-key columns; without a prefix they get
  `_left` / `_right` suffixes.
- **Column selection and sorting** — `--select col,...` keeps only the
  listed output columns; `--sort-by col` sorts output rows (empty
  values last).
- **Stdin and file output** — `-` reads the left file from stdin;
  `--output` writes to a file instead of stdout.
- **Row counts** — `--stats` prints left / right / matched / output
  counts to stderr.
- **Script-friendly errors** — a missing key column or unreadable file
  prints a clear message to stderr and exits non-zero; nothing is
  written to stdout on failure.
- **Correct CSV handling** — quoting, embedded commas, and UTF-8 via
  the `csv` module.

## Installation

Requires Python 3.9 or later. No third-party dependencies.

```bash
pip install .
```

Or install from source in editable mode for development:

```bash
git clone https://github.com/zhengas2o3/csvjoin.git
cd csvjoin
pip install -e .
```

## Quickstart

Join the bundled examples, a student roster
(`examples/students.csv`) and their scores (`examples/scores.csv`):

```console
$ python3 -m csvjoin --on id examples/students.csv examples/scores.csv
id,name,city,subject,score
1,Alice,Beijing,Math,92
1,Alice,Beijing,English,88
2,Bob,Shanghai,Math,75
3,Carol,Guangzhou,Physics,81
```

Alice has two scores, so she appears twice; David has no score and
the score for id `5` has no matching student, so neither appears in
an inner join. A left join keeps David, with empty score fields, and
`--stats` reports the row counts (printed to stderr):

```console
$ python3 -m csvjoin --on id --how left --stats examples/students.csv examples/scores.csv
id,name,city,subject,score
1,Alice,Beijing,Math,92
1,Alice,Beijing,English,88
2,Bob,Shanghai,Math,75
3,Carol,Guangzhou,Physics,81
4,David,Shenzhen,,
csvjoin: left: 4 rows
csvjoin: right: 5 rows
csvjoin: matched: 4 pairs
csvjoin: output: 5 rows
```

Pipe the left file through stdin and keep only two columns, sorted
by score:

```console
$ cat examples/students.csv | python3 -m csvjoin --on id --select name,score --sort-by score - examples/scores.csv
name,score
Bob,75
Carol,81
Alice,88
Alice,92
```

When both files share a non-key column, prefixes disambiguate it:

```console
$ csvjoin --on id --prefix-left l_ --prefix-right r_ left.csv right.csv
id,l_note,r_note
1,left-note,right-note
```

Without a prefix the same columns become `note_left` and
`note_right`.

## Usage

```
csvjoin --on COL [--on COL ...] [--how inner|left|right|full]
        [--left-on COL --right-on COL]
        [--prefix-left PREFIX] [--prefix-right PREFIX]
        [--select COL,...] [--sort-by COL]
        [--output FILE] [--stats]
        LEFT RIGHT
```

`LEFT` may be `-` to read from stdin. Options:

| Option | Meaning |
| ------ | ------- |
| `--on COL` | Key column present in both files; repeatable for composite keys |
| `--left-on COL` / `--right-on COL` | Key columns when the two files name them differently |
| `--how TYPE` | `inner` (default), `left`, `right`, or `full` |
| `--prefix-left` / `--prefix-right` | Prefix for colliding non-key columns from each side |
| `--select COL,...` | Keep only the listed output columns |
| `--sort-by COL` | Sort output rows by this column (empty values last) |
| `--output FILE` / `-o FILE` | Write output to a file instead of stdout |
| `--stats` | Print left / right / matched / output counts to stderr |

Exit codes: `0` on success, `1` on a join error (missing key column,
unreadable file, unknown column), `2` on a command-line usage error.

## Library usage

The library is usable without the CLI:

```python
from csvjoin import join_tables, read_csv
import io

left = read_csv(io.StringIO("id,name\n1,Alice\n2,Bob\n"), "left")
right = read_csv(io.StringIO("id,score\n1,92\n"), "right")

fields, rows, stats = join_tables(left, right, ["id"], how="left")
assert fields == ["id", "name", "score"]
assert rows[1]["score"] is None  # Bob has no score
assert stats.output == 2
```

## Project Structure

```
csvjoin/
├── csvjoin/
│   ├── __init__.py      # Public API: join_tables, read_csv, write_csv
│   ├── __main__.py      # Enables `python -m csvjoin`
│   ├── cli.py           # argparse CLI
│   └── join.py          # CSV reading, join logic, stats
├── tests/
│   ├── test_join.py     # Unit tests: join types, keys, collisions, stats
│   └── test_cli.py      # End-to-end CLI tests via `python -m csvjoin`
├── examples/
│   ├── students.csv     # Student roster used in the quickstart
│   └── scores.csv       # Scores used in the quickstart
├── LICENSE
├── pyproject.toml
└── README.md
```

## Development

```bash
python3 -m unittest discover -s tests -v
```

## Roadmap

- [ ] Multi-file joins (`csvjoin --on id a.csv b.csv c.csv`)
- [ ] `--how cross` (cartesian product) for generating test grids
- [ ] `--filter` to keep only rows matching a simple expression
- [ ] Type-aware sorting (numeric sort when all values parse as numbers)
- [ ] `--format json` for JSON output alongside CSV

## License

MIT — see [LICENSE](LICENSE).
