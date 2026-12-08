"""End-to-end CLI tests for csvjoin, run via ``python -m csvjoin``."""

import csv
import io
import os
import subprocess
import sys
import tempfile
import unittest

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LEFT = """id,name,city
1,Alice,Beijing
2,Bob,Shanghai
3,Carol,Guangzhou
4,David,Shenzhen
"""

RIGHT = """id,subject,score
1,Math,92
1,English,88
2,Math,75
3,Physics,81
5,Math,90
"""


def run_cli(args, stdin=None, cwd=PROJECT_DIR):
    return subprocess.run(
        [sys.executable, "-m", "csvjoin"] + args,
        input=stdin,
        capture_output=True,
        text=True,
        cwd=cwd,
    )


def parse_csv(text):
    return list(csv.DictReader(io.StringIO(text)))


class CliTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.left_path = os.path.join(self.tmp.name, "left.csv")
        self.right_path = os.path.join(self.tmp.name, "right.csv")
        with open(self.left_path, "w", encoding="utf-8") as f:
            f.write(LEFT)
        with open(self.right_path, "w", encoding="utf-8") as f:
            f.write(RIGHT)

    def tearDown(self):
        self.tmp.cleanup()


class TestCliJoins(CliTestBase):
    def test_inner_join_stdout(self):
        result = run_cli(["--on", "id", self.left_path, self.right_path])
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0], {
            "id": "1", "name": "Alice", "city": "Beijing",
            "subject": "Math", "score": "92",
        })

    def test_left_join_flag(self):
        result = run_cli(
            ["--on", "id", "--how", "left", self.left_path, self.right_path]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual(len(rows), 5)
        david = [r for r in rows if r["id"] == "4"][0]
        self.assertEqual(david["subject"], "")

    def test_right_join_flag(self):
        result = run_cli(
            ["--on", "id", "--how", "right", self.left_path, self.right_path]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1]["id"], "5")

    def test_full_join_flag(self):
        result = run_cli(
            ["--on", "id", "--how", "full", self.left_path, self.right_path]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(parse_csv(result.stdout)), 6)

    def test_composite_keys_repeatable_on(self):
        left = os.path.join(self.tmp.name, "cl.csv")
        right = os.path.join(self.tmp.name, "cr.csv")
        with open(left, "w", encoding="utf-8") as f:
            f.write("a,b,x\n1,p,10\n1,q,20\n")
        with open(right, "w", encoding="utf-8") as f:
            f.write("a,b,y\n1,p,100\n1,q,200\n")
        result = run_cli(["--on", "a", "--on", "b", left, right])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(parse_csv(result.stdout)), 2)

    def test_different_key_names(self):
        right = os.path.join(self.tmp.name, "r2.csv")
        with open(right, "w", encoding="utf-8") as f:
            f.write("student_id,score\n1,92\n2,75\n")
        result = run_cli(
            ["--left-on", "id", "--right-on", "student_id",
             self.left_path, right]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual(rows[0], {"id": "1", "name": "Alice",
                                   "city": "Beijing", "score": "92"})

    def test_prefix_flags(self):
        left = os.path.join(self.tmp.name, "pl.csv")
        right = os.path.join(self.tmp.name, "pr.csv")
        with open(left, "w", encoding="utf-8") as f:
            f.write("id,note\n1,left-note\n")
        with open(right, "w", encoding="utf-8") as f:
            f.write("id,note\n1,right-note\n")
        result = run_cli(
            ["--on", "id", "--prefix-left", "l_", "--prefix-right", "r_",
             left, right]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual(rows[0], {"id": "1", "l_note": "left-note",
                                   "r_note": "right-note"})

    def test_default_collision_suffixes(self):
        left = os.path.join(self.tmp.name, "sl.csv")
        right = os.path.join(self.tmp.name, "sr.csv")
        with open(left, "w", encoding="utf-8") as f:
            f.write("id,note\n1,left-note\n")
        with open(right, "w", encoding="utf-8") as f:
            f.write("id,note\n1,right-note\n")
        result = run_cli(["--on", "id", left, right])
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual(rows[0]["note_left"], "left-note")
        self.assertEqual(rows[0]["note_right"], "right-note")

    def test_select_and_sort(self):
        result = run_cli([
            "--on", "id", "--select", "name,score", "--sort-by", "score",
            self.left_path, self.right_path,
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = parse_csv(result.stdout)
        self.assertEqual([r["score"] for r in rows], ["75", "81", "88", "92"])
        self.assertEqual(list(rows[0].keys()), ["name", "score"])

    def test_stats_flag_writes_counts_to_stderr(self):
        result = run_cli(
            ["--on", "id", "--stats", self.left_path, self.right_path]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("left: 4 rows", result.stderr)
        self.assertIn("right: 5 rows", result.stderr)
        self.assertIn("matched: 4 pairs", result.stderr)
        self.assertIn("output: 4 rows", result.stderr)

    def test_output_file(self):
        out_path = os.path.join(self.tmp.name, "out.csv")
        result = run_cli(
            ["--on", "id", "--output", out_path, self.left_path, self.right_path]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        with open(out_path, encoding="utf-8") as f:
            self.assertEqual(len(parse_csv(f.read())), 4)

    def test_stdin_as_left_file(self):
        result = run_cli(["--on", "id", "-", self.right_path], stdin=LEFT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(parse_csv(result.stdout)), 4)

    def test_stdin_with_left_join(self):
        result = run_cli(
            ["--on", "id", "--how", "left", "-", self.right_path], stdin=LEFT
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(parse_csv(result.stdout)), 5)


class TestCliErrors(CliTestBase):
    def test_missing_key_column_fails(self):
        result = run_cli(["--on", "nope", self.left_path, self.right_path])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("nope", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_missing_file_fails(self):
        result = run_cli(["--on", "id", "does-not-exist.csv", self.right_path])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot read", result.stderr)

    def test_no_key_fails(self):
        result = run_cli([self.left_path, self.right_path])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--on", result.stderr)

    def test_mismatched_left_right_on_fails(self):
        result = run_cli(["--left-on", "id", self.left_path, self.right_path])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--left-on", result.stderr)

    def test_bad_how_rejected_by_argparse(self):
        result = run_cli(
            ["--on", "id", "--how", "cross", self.left_path, self.right_path]
        )
        self.assertEqual(result.returncode, 2)

    def test_unwritable_output_fails(self):
        result = run_cli([
            "--on", "id", "--output", "/nonexistent-dir/out.csv",
            self.left_path, self.right_path,
        ])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("cannot write", result.stderr)


class TestCliExamples(unittest.TestCase):
    def test_bundled_examples_join(self):
        students = os.path.join(PROJECT_DIR, "examples", "students.csv")
        scores = os.path.join(PROJECT_DIR, "examples", "scores.csv")
        result = run_cli(["--on", "id", students, scores])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(parse_csv(result.stdout)), 4)


if __name__ == "__main__":
    unittest.main()
