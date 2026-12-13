"""Synthetic tests for the local-only writing experiment reader."""

import csv
import io
import unittest
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.joint import source


def quality(rows, id_col="E"):
    def text(col, i, value):
        return f'<c r="{col}{i}" t="inlineStr"><is><t>{value}</t></is></c>'

    body = ["<row>" + text("C", 1, "qcheck") + text(id_col, 1, "prolific_pid") + "</row>"]
    for i, (pid, flag) in enumerate(rows, 2):
        body.append(f'<row><c r="C{i}"><v>{flag}</v></c>{text(id_col, i, pid)}</row>')
    sheet = (
        f'<worksheet xmlns="{source._NS[1:-1]}"><sheetData>'
        + "".join(body)
        + "</sheetData></worksheet>"
    )
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return stream.getvalue()


def survey(**changed):
    return {
        "prolific_pid": "writer",
        "startdate": "2023-03-10 14:00:00",
        "finished": "1",
        "consent": "1",
        "consent_exact": "",
        "occupation": "manager",
        "incentive_arm": "convex",
        "a_first": "1",
        "treatment": "0",
        "time2_4": "0.5",
        "time2_5": "2",
        "time2_6": "3",
        "time2_7": "0",
        "task_a_timespent_pagesubmit": "120",
        "task_b_timespent_pagesubmit": "270.6",
        **changed,
    }


def rating(**changed):
    return {
        "grader_id": "grader",
        "prolific_pid": "writer",
        "startdate": "2023-03-10 15:00:00",
        "essaynum": "B",
        "retry": "",
        "overall": "5.0",
        **changed,
    }


def csv_bytes(rows):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


class SourceTests(unittest.TestCase):
    def test_pins_checked_before_parsing(self):
        self.assertEqual(set(source.HASHES), set(source.URLS))
        with TemporaryDirectory() as d:
            path = Path(d) / "8e9ca.txt"
            path.write_bytes(b"unexpected")
            with (
                patch.object(source, "urlopen", side_effect=AssertionError("tried to fetch")),
                self.assertRaisesRegex(ValueError, "hash mismatch"),
            ):
                source._read(Path(d), path.name)
        with (
            patch.object(source, "urlopen", return_value=io.BytesIO(b"unexpected")),
            self.assertRaisesRegex(ValueError, "hash mismatch"),
        ):
            source._read(None, "grading.xlsx")

    def test_local_projection_discards_text_and_checks_shape(self):
        table = b'VaLuE,Essay\r\n4,"private\\xff,\r\ntext"\r\n'.replace(b"\\xff", b"\xff")
        self.assertEqual(list(source._columns(table, ("value",))), [{"value": "4"}])
        for table in (b"id,id\n1,2\n", b"id\n1,2\n", b"other\n1\n"):
            with self.assertRaises(ValueError):
                list(source._columns(table, ("id",)))

    def test_quality_uses_named_columns_and_checks_both_extremes(self):
        rows = [("x", 1), ("x", 0), ("y", 2), ("y", 1), ("z", 3), ("4", 0)]
        for col in ("E", "F"):
            self.assertEqual(
                source._quality(quality(rows, col)), {"x": False, "y": False, "z": True}
            )

    def test_first_finished_with_consent(self):
        first = survey()
        later = survey(startdate="2023-03-11 14:00:00")
        records = [
            later,
            first,
            survey(prolific_pid="unfinished", finished="0"),
            survey(prolific_pid="decline", consent="2"),
            survey(prolific_pid="decline2", consent_exact="2"),
        ]
        self.assertEqual(source._first(records), {"writer": first})

    def test_calendar_dates_and_rating_exclusions(self):
        rows = [
            rating(),  # same calendar day as own task
            rating(startdate="2023-03-11 02:00:00"),
            rating(retry="1.0", grader_id="early", startdate="2023-03-09 15:00:00"),
            rating(overall=""),
            rating(grader_id="manual"),
            rating(prolific_pid="chatGPT"),
            rating(prolific_pid="ChatGPT"),
        ]
        days, scores = source._ratings(rows, {"grader": survey()}, "manual")
        self.assertEqual(days["early"], "2023-03-09")
        self.assertEqual(scores, {("writer", "B"): [("grader", 5)]})
        for overall in ("0", "1.5", "8"):
            with self.assertRaisesRegex(ValueError, "overall score"):
                source._ratings([rating(overall=overall)], {}, "manual")

    def test_only_retry_one_is_excluded(self):
        rows = [rating(retry=v, grader_id=v) for v in ("1.0", "1", "3.0", "8.0")]
        _, scores = source._ratings(rows, {}, "manual")
        self.assertEqual(scores[("writer", "B")], [("3.0", 5), ("8.0", 5)])

    def test_grader_slope_uses_peers_as_predictor_and_intercept(self):
        # The owner's slope is 1/12. Reverse regression or correlation would retain them.
        def pairset(jump):
            return {
                0: [("owner", 5), ("peer", 1)],
                1: [("owner", 6), ("peer", 1 + jump)],
                2: [("owner", 5), ("peer", 1 + jump)],
            }

        self.assertEqual(source._low_agreement(pairset(6)), {"owner"})
        self.assertEqual(source._low_agreement(pairset(5)), set())  # exactly 1/10
        self.assertEqual(
            source._low_agreement({0: [("owner", 1), ("peer", 7)], 1: [("peer", 1), ("owner", 6)]}),
            {"owner", "peer"},
        )

    def test_task_alignment_and_exact_page_minutes(self):
        scores = {("writer", "A"): [("a", 2)], ("writer", "B"): [("b", 4), ("c", 5)]}
        common = {"minutes": Fraction(11, 2), "pay": "convex"}
        self.assertEqual(
            source._observation(survey(), scores, set()),
            dict(
                common,
                task="manager-B",
                treated=False,
                grade=Fraction(9, 2),
                baseline=2,
                page=Fraction(451, 100),
            ),
        )
        self.assertEqual(
            source._observation(survey(a_first="0", treatment="1"), scores, {"c"}),
            dict(common, task="manager-A", treated=True, grade=2, baseline=4, page=2),
        )

    def test_zero_is_distinct_from_missing(self):
        row = survey(time2_4="0", time2_5="0", time2_6="0")
        self.assertEqual(source._observation(row, {}, set())["minutes"], 0)
        record = source._observation(
            dict(row, time2_7="", task_b_timespent_pagesubmit="."), {}, set()
        )
        for field in ("grade", "baseline", "page", "minutes"):
            self.assertIsNone(record[field])

    def test_whole_reader_on_synthetic_files(self):
        codes = [str(i) * 64 for i in range(7)]
        clean = "\n".join(f'prolific_pid=="{code}"' for code in codes[:6])
        clean += '\n* dropping bad responses\nprolific_pid=="' + codes[6] + '"'
        records = [survey(prolific_pid=f"w{i}") for i in range(359)] + [
            survey(prolific_pid=f"x{i}", incentive_arm="exact", consent="", consent_exact="1")
            for i in range(94)
        ]
        records.extend(survey(prolific_pid=pid) for pid in ["early", "quality", "retry", codes[0]])
        grades = [rating(grader_id="early", startdate="2023-01-01 12:00:00", retry="1")]
        for i, (owner, peer) in enumerate([(5, 1), (6, 7), (5, 7)]):
            grades.extend(
                [
                    rating(prolific_pid=f"w{i}", grader_id="owner", overall=str(owner)),
                    rating(prolific_pid=f"w{i}", grader_id="peer", overall=str(peer)),
                ]
            )
        files = {
            "8e9ca.txt": clean.encode(),
            "xvfg5.txt": f'grader_id=="{codes[6]}"'.encode(),
            "grading.xlsx": quality([("quality", 0)]),
            "grading_retry.xlsx": quality([("retry", 2)], "F"),
            "fullsurvey.csv": csv_bytes(records),
            "grading_long_complete.csv": csv_bytes(grades),
        }
        hashes = {name: sha256(data).hexdigest() for name, data in files.items()}
        with TemporaryDirectory() as d, patch.object(source, "HASHES", hashes):
            root = Path(d)
            for name, data in files.items():
                (root / name).write_bytes(data)
            rows = source.load(root)
            self.assertEqual(len(rows), 359)
            self.assertEqual(rows[0]["grade"], 1)
            self.assertEqual(source.load(root, include_all_graders=True)[0]["grade"], 3)
            with patch.object(source, "_read", wraps=source._read) as read:
                primary, alternate = source.paired(root)
                self.assertEqual(read.call_count, len(files))
                self.assertEqual(primary, rows)
                self.assertEqual(alternate[0]["grade"], 3)
            self.assertEqual({p.name for p in root.iterdir()}, set(files))
            self.assertEqual(
                set(rows[0]), {"treated", "minutes", "grade", "baseline", "page", "task", "pay"}
            )
