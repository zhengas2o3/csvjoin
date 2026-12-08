"""Unit tests for csvjoin.join: join types, keys, collisions, stats."""

import io
import unittest

from csvjoin.join import JoinError, join_tables, read_csv, write_csv


def table(text):
    return read_csv(io.StringIO(text), "test")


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


class TestReadCsv(unittest.TestCase):
    def test_reads_header_and_rows(self):
        fields, rows = table(LEFT)
        self.assertEqual(fields, ["id", "name", "city"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0], {"id": "1", "name": "Alice", "city": "Beijing"})

    def test_empty_file_raises(self):
        with self.assertRaises(JoinError):
            table("")

    def test_missing_trailing_cell_is_empty_string(self):
        fields, rows = table("a,b,c\n1,2\n")
        self.assertEqual(rows[0], {"a": "1", "b": "2", "c": ""})

    def test_quoted_fields_with_commas(self):
        fields, rows = table('id,note\n1,"hello, world"\n')
        self.assertEqual(rows[0]["note"], "hello, world")


class TestInnerJoin(unittest.TestCase):
    def test_inner_join_default(self):
        fields, rows, stats = join_tables(table(LEFT), table(RIGHT), ["id"])
        self.assertEqual(fields, ["id", "name", "city", "subject", "score"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["name"], "Alice")
        self.assertEqual(rows[0]["subject"], "Math")
        self.assertEqual(rows[1]["subject"], "English")
        self.assertEqual(stats.left, 4)
        self.assertEqual(stats.right, 5)
        self.assertEqual(stats.matched, 4)
        self.assertEqual(stats.output, 4)

    def test_inner_join_drops_unmatched_both_sides(self):
        fields, rows, stats = join_tables(table(LEFT), table(RIGHT), ["id"])
        ids = {r["id"] for r in rows}
        self.assertNotIn("4", ids)  # David has no score
        self.assertNotIn("5", ids)  # score for unknown student id 5

    def test_empty_result_still_has_header_fields(self):
        fields, rows, stats = join_tables(
            table("id,x\n1,a\n"), table("id,y\n2,b\n"), ["id"]
        )
        self.assertEqual(fields, ["id", "x", "y"])
        self.assertEqual(rows, [])
        self.assertEqual(stats.output, 0)


class TestOuterJoins(unittest.TestCase):
    def test_left_join_keeps_unmatched_left_rows(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], how="left"
        )
        self.assertEqual(len(rows), 5)
        david = [r for r in rows if r["id"] == "4"][0]
        self.assertEqual(david["name"], "David")
        self.assertIsNone(david["subject"])
        self.assertIsNone(david["score"])
        self.assertEqual(stats.matched, 4)
        self.assertEqual(stats.output, 5)

    def test_right_join_keeps_unmatched_right_rows(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], how="right"
        )
        self.assertEqual(len(rows), 5)
        orphan = [r for r in rows if r["id"] == "5"][0]
        self.assertEqual(orphan["subject"], "Math")
        self.assertIsNone(orphan["name"])
        self.assertEqual(stats.output, 5)

    def test_full_join_keeps_unmatched_both_sides(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], how="full"
        )
        self.assertEqual(len(rows), 6)
        ids = [r["id"] for r in rows]
        self.assertIn("4", ids)
        self.assertIn("5", ids)
        self.assertEqual(stats.output, 6)

    def test_unknown_how_raises(self):
        with self.assertRaises(JoinError):
            join_tables(table(LEFT), table(RIGHT), ["id"], how="cross")


class TestCompositeAndDifferentKeys(unittest.TestCase):
    def test_composite_keys(self):
        left = table("a,b,x\n1,p,10\n1,q,20\n2,p,30\n")
        right = table("a,b,y\n1,p,100\n1,q,200\n2,q,300\n")
        fields, rows, stats = join_tables(left, right, ["a", "b"])
        self.assertEqual(fields, ["a", "b", "x", "y"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], {"a": "1", "b": "p", "x": "10", "y": "100"})
        self.assertEqual(rows[1]["y"], "200")

    def test_different_key_names(self):
        left = table("id,name\n1,Alice\n2,Bob\n")
        right = table("student_id,score\n1,92\n2,75\n")
        fields, rows, stats = join_tables(
            left, right, ["id"], right_keys=["student_id"]
        )
        # The key appears once, under the left key name.
        self.assertEqual(fields, ["id", "name", "score"])
        self.assertEqual(rows[0], {"id": "1", "name": "Alice", "score": "92"})

    def test_different_key_names_right_join_key_from_right(self):
        left = table("id,name\n1,Alice\n")
        right = table("student_id,score\n2,75\n")
        fields, rows, stats = join_tables(
            left, right, ["id"], right_keys=["student_id"], how="right"
        )
        self.assertEqual(rows[0]["id"], "2")
        self.assertIsNone(rows[0]["name"])

    def test_mismatched_key_lengths_raise(self):
        with self.assertRaises(JoinError):
            join_tables(
                table(LEFT), table(RIGHT), ["id"], right_keys=["id", "subject"]
            )

    def test_no_keys_raise(self):
        with self.assertRaises(JoinError):
            join_tables(table(LEFT), table(RIGHT), [])


class TestColumnCollisions(unittest.TestCase):
    def test_collision_gets_left_right_suffixes_by_default(self):
        left = table("id,note\n1,left-note\n")
        right = table("id,note\n1,right-note\n")
        fields, rows, stats = join_tables(left, right, ["id"])
        self.assertEqual(fields, ["id", "note_left", "note_right"])
        self.assertEqual(rows[0]["note_left"], "left-note")
        self.assertEqual(rows[0]["note_right"], "right-note")

    def test_prefix_right_only(self):
        left = table("id,note\n1,left-note\n")
        right = table("id,note\n1,right-note\n")
        fields, rows, stats = join_tables(left, right, ["id"], prefix_right="r_")
        self.assertEqual(fields, ["id", "note", "r_note"])
        self.assertEqual(rows[0]["note"], "left-note")
        self.assertEqual(rows[0]["r_note"], "right-note")

    def test_prefix_left_only(self):
        left = table("id,note\n1,left-note\n")
        right = table("id,note\n1,right-note\n")
        fields, rows, stats = join_tables(left, right, ["id"], prefix_left="l_")
        self.assertEqual(fields, ["id", "l_note", "note"])
        self.assertEqual(rows[0]["l_note"], "left-note")
        self.assertEqual(rows[0]["note"], "right-note")

    def test_both_prefixes(self):
        left = table("id,note\n1,left-note\n")
        right = table("id,note\n1,right-note\n")
        fields, rows, stats = join_tables(
            left, right, ["id"], prefix_left="l_", prefix_right="r_"
        )
        self.assertEqual(fields, ["id", "l_note", "r_note"])

    def test_non_colliding_columns_untouched(self):
        left = table("id,a\n1,x\n")
        right = table("id,b\n1,y\n")
        fields, rows, stats = join_tables(left, right, ["id"])
        self.assertEqual(fields, ["id", "a", "b"])


class TestDuplicateKeys(unittest.TestCase):
    def test_cartesian_product_within_matching_groups(self):
        left = table("id,x\n1,a\n1,b\n")
        right = table("id,y\n1,p\n1,q\n1,r\n")
        fields, rows, stats = join_tables(left, right, ["id"])
        self.assertEqual(len(rows), 6)  # 2 x 3
        pairs = {(r["x"], r["y"]) for r in rows}
        self.assertEqual(
            pairs,
            {("a", "p"), ("a", "q"), ("a", "r"), ("b", "p"), ("b", "q"), ("b", "r")},
        )
        self.assertEqual(stats.matched, 6)

    def test_duplicate_keys_in_left_join(self):
        left = table("id,x\n1,a\n1,b\n2,c\n")
        right = table("id,y\n1,p\n")
        fields, rows, stats = join_tables(left, right, ["id"], how="left")
        self.assertEqual(len(rows), 3)
        self.assertIsNone([r for r in rows if r["x"] == "c"][0]["y"])


class TestSelectAndSort(unittest.TestCase):
    def test_select_keeps_only_listed_columns(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], select=["name", "score"]
        )
        self.assertEqual(fields, ["name", "score"])
        self.assertEqual(rows[0], {"name": "Alice", "score": "92"})

    def test_select_unknown_column_raises(self):
        with self.assertRaises(JoinError):
            join_tables(table(LEFT), table(RIGHT), ["id"], select=["nope"])

    def test_sort_by_column(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], sort_by="score"
        )
        self.assertEqual([r["score"] for r in rows], ["75", "81", "88", "92"])

    def test_sort_by_puts_empty_values_last(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], how="left", sort_by="score"
        )
        self.assertEqual(
            [r["score"] for r in rows], ["75", "81", "88", "92", None]
        )

    def test_sort_by_unknown_column_raises(self):
        with self.assertRaises(JoinError):
            join_tables(table(LEFT), table(RIGHT), ["id"], sort_by="nope")

    def test_select_then_sort(self):
        fields, rows, stats = join_tables(
            table(LEFT), table(RIGHT), ["id"], select=["name", "score"], sort_by="name"
        )
        self.assertEqual([r["name"] for r in rows], ["Alice", "Alice", "Bob", "Carol"])


class TestMissingKeys(unittest.TestCase):
    def test_missing_key_in_left_raises(self):
        with self.assertRaises(JoinError) as ctx:
            join_tables(table(LEFT), table(RIGHT), ["nope"])
        self.assertIn("nope", str(ctx.exception))
        self.assertIn("left", str(ctx.exception))

    def test_missing_key_in_right_raises(self):
        with self.assertRaises(JoinError) as ctx:
            join_tables(table(LEFT), table(RIGHT), ["id"], right_keys=["nope"])
        self.assertIn("nope", str(ctx.exception))
        self.assertIn("right", str(ctx.exception))


class TestWriteCsv(unittest.TestCase):
    def test_none_cells_written_empty_and_quoting_applied(self):
        out = io.StringIO()
        write_csv(out, ["id", "note"], [{"id": "1", "note": None},
                                        {"id": "2", "note": "a,b"}])
        self.assertEqual(out.getvalue(), 'id,note\r\n1,\r\n2,"a,b"\r\n')


if __name__ == "__main__":
    unittest.main()
