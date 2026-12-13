"""Synthetic fixtures only. Do not use or log original learner-level data."""

import csv
import io
import unittest
from dataclasses import FrozenInstanceError
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.withdraw import source

_FIELDS = [
    "Problem",
    "Score",
    "Year",
    "Class",
    "Session",
    "Student ID",
    "GPTTutor",
    "GPTBase",
    "Honors",
    "Treatment arm",
    "Ignored",
]


def encode(fields, rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def matrix():
    rows = []
    for year in (9, 10, 11):
        for session in (1, 2, 3, 4):
            prefix = f"s{session}_{year}_"
            order = (4, 2, 1, 3) if session == 1 else (4, None, 1, 3, 2)
            rows.extend(
                {"part2": prefix + str(i), "part3": prefix + str(j) if j else ""}
                for i, j in enumerate(order, 1)
            )
    return rows


def lesson(practice, session=3, learner="demo-user", room="demo-room"):
    if practice:
        scores = ("1", "1", "0", "0", "1") if session > 1 else ("1", "0", "1", "1")
    else:
        scores = ("0.3333333333333333", "0", "1", "0.125")
    return [
        {
            "Problem": f"s{session}_9_{i}",
            "Score": score,
            "Year": "9",
            "Session": str(session),
            "Student ID": learner,
            "Class": room,
            "GPTBase": "1",
            "GPTTutor": "0",
            "Honors": "0",
            "Treatment arm": "vanilla",
            "Ignored": "not, used\\n",
        }
        for i, score in enumerate(scores, 1)
    ]


def join(links=None, practice=None, test=None):
    return source._join(
        encode(("part2", "part3"), links if links is not None else matrix()),
        encode(_FIELDS, practice if practice is not None else lesson(True)),
        encode(_FIELDS, test if test is not None else lesson(False)),
    )


class FileTests(unittest.TestCase):
    def test_hash_checked_in_both_modes_without_network(self):
        data = b"fixture"
        key = "problem_part2.csv"
        with (
            patch.dict(source.HASHES, {key: sha256(data).hexdigest()}),
            TemporaryDirectory() as tmp,
            patch.object(source, "urlopen") as request,
        ):
            f = Path(tmp) / key
            f.write_bytes(data)
            self.assertEqual(source._read(tmp, key), data)
            f.write_bytes(data + b"x")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                source._read(tmp, key)
            request.assert_not_called()
            request.side_effect = [io.BytesIO(data), io.BytesIO(data + b"x")]
            self.assertEqual(source._read(None, key), data)
            self.assertIn(source.REVISION, request.call_args.args[0])
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                source._read(None, key)

    def test_strict_csv_shape(self):
        for invalid in (b"B\nx\n", b"A,A\nx,y\n", b"A\nx,y\n", b'A\n"x\n', b"A\n\xff\n"):
            with self.subTest(file=invalid), self.assertRaises(ValueError):
                list(source._columns(invalid, ("A",)))

    def test_public_counts_are_separate_from_fixture_validation(self):
        with (
            patch.object(
                source,
                "_read",
                side_effect=[
                    encode(("part2", "part3"), matrix()),
                    encode(_FIELDS, lesson(True)),
                    encode(_FIELDS, lesson(False)),
                ],
            ),
            self.assertRaisesRegex(ValueError, "session totals"),
        ):
            source.load()


class LessonTests(unittest.TestCase):
    def test_align_by_mapping_not_row_or_problem_index(self):
        (r,) = join(matrix()[::-1], lesson(True)[::-1], lesson(False)[::-1])
        self.assertEqual(
            (r.learner, r.classroom, r.year, r.session, r.arm, r.honors),
            ("demo-user", "demo-room", 9, 3, "vanilla", False),
        )
        self.assertEqual(r.practice, (1, 0, 0, 1))
        self.assertEqual(
            r.credit, (Fraction(1, 8), Fraction("0.3333333333333333"), Fraction(1), Fraction(0))
        )
        self.assertNotEqual(r.credit[1], Fraction(1, 3))
        self.assertTrue(all(type(v) is int for v in r.practice))
        self.assertTrue(all(type(v) is Fraction for v in r.credit))
        self.assertNotIn(r.learner, repr(r))
        with self.assertRaises(FrozenInstanceError):
            r.session = 4

    def test_absent_lessons_allowed_no_filled_scores(self):
        def rows(p):
            return lesson(p, 4) + lesson(p, 1, "other") + lesson(p, 1)

        results = join(practice=rows(True), test=rows(False))
        self.assertEqual(
            [(r.learner, r.session) for r in results],
            [("demo-user", 1), ("demo-user", 4), ("other", 1)],
        )
        self.assertEqual(results[0].credit[1], 0)

    def test_mapping_must_be_total_injective_and_session_specific(self):
        ref = matrix()
        for edit in (
            ref[:-1],
            ref + [ref[0]],
            [{"part2": "s1_9_9", "part3": ""}] + ref,
            [ref[0] | {"part3": ""}] + ref[1:],
            [ref[0] | {"part3": ref[1]["part3"]}] + ref[1:],
            [ref[0] | {"part3": "s1_10_4"}] + ref[1:],
            [ref[0] | {"part3": "s2_9_4"}] + ref[1:],
        ):
            with self.assertRaises(ValueError):
                join(links=edit)

    def test_validate_even_the_practice_item_without_a_test_match(self):
        for val in ("2", "1.0", "0.1", "", "0 "):
            rows = lesson(True)
            rows[1]["Score"] = val
            with self.assertRaisesRegex(ValueError, "binary"):
                join(practice=rows)
        rows = lesson(True)
        del rows[1]
        with self.assertRaisesRegex(ValueError, "missing item"):
            join(practice=rows)

    def test_scores_are_decimal_in_unit_interval(self):
        for val in ("", "2", "1.0001", "-0.1", "nan", "Infinity", "1/2", "5e-1", " 1"):
            rows = lesson(False)
            rows[0]["Score"] = val
            with self.assertRaisesRegex(ValueError, "test credit"):
                join(test=rows)

    def test_duplicate_missing_and_foreign_items(self):
        for field, p in (("practice", True), ("test", False)):
            rows = lesson(p)
            changes = [rows[:-1], rows + [rows[0]], [], lesson(p, 1)]
            for foreign in ("s3_10_1", "s1_9_1", "s3_9_99", "s3_9_2"):
                changes.append([rows[0] | {"Problem": foreign}] + rows[1:])
            for changed in changes:
                with self.assertRaises(ValueError):
                    join(**{field: changed})

    def test_group_membership_stable_within_and_across_files(self):
        for change in (
            {"Student ID": ""},
            {"Class": " "},
            {"Year": "9.0"},
            {"Session": "5"},
            {"Year": "11"},
            {"Honors": "yes"},
            {"Treatment arm": "tutor"},
            {"GPTBase": "0"},
            {"GPTTutor": "1"},
            {"Honors": "1"},
            {"Class": "other"},
            {"Treatment arm": "augmented", "GPTBase": "0", "GPTTutor": "1"},
        ):
            altered = [row | change for row in lesson(False)]
            with self.assertRaises(ValueError) as err:
                join(test=altered)
            self.assertNotIn("demo-user", str(err.exception))
            self.assertNotIn("demo-room", str(err.exception))

        with self.assertRaisesRegex(ValueError, "learner changed class"):
            join(practice=lesson(True) + lesson(True, 4, room="another"))
        with self.assertRaisesRegex(ValueError, "class changed"):
            join(practice=lesson(True) + [r | {"Honors": "1"} for r in lesson(True, 4, "other")])

    def test_all_arms_with_honors(self):
        for arm, base, tutor in (
            ("vanilla", "1", "0"),
            ("augmented", "0", "1"),
            ("control", "0", "0"),
        ):
            flags = {"Treatment arm": arm, "GPTBase": base, "GPTTutor": tutor, "Honors": "1"}
            (r,) = join(
                practice=[row | flags for row in lesson(True)],
                test=[row | flags for row in lesson(False)],
            )
            self.assertTrue(r.honors)
            self.assertEqual(r.arm, arm)
