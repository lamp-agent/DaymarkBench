"""Blind exchange checks including ID matching, redaction and post-hoc opening."""

import hashlib
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark.forks import blind
from daymark.forks.catalog import prepare
from daymark.forks.runner import verify


def encode(rows):
    return "".join(json.dumps(row) + "\n" for row in rows).encode()


class BlindExchange(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "draw"
        self.private = self.root / "private.json"
        self.public = self.root / "questions.jsonl"
        self.predictions = self.root / "answers.jsonl"
        self.report = self.root / "scores.json"
        self.commitment = blind.export(self.root, ["inbox", "commute"], 2, "no-history")
        self.draw = blind.open_draw(self.private, self.public, self.commitment)
        self.rows, _ = prepare(self.draw["worlds"], self.draw["seeds"], self.draw["view"])
        self.answers = [
            {"id": key, "answer": row["expected"]}
            for key, row in zip(self.draw["ids"], self.rows, strict=True)
        ]

    def test_blind_questions_and_identical_text(self):
        self.assertEqual(self.commitment, hashlib.sha256(self.private.read_bytes()).hexdigest())
        self.assertEqual((self.root / "commitment.txt").read_text().strip(), self.commitment)
        questions = [json.loads(line) for line in self.public.read_bytes().splitlines()]
        keys = [q["id"] for q in questions]
        self.assertEqual(len(keys), 32)
        self.assertEqual(len(set(keys)), 32)
        self.assertNotEqual(keys, self.draw["ids"])
        self.assertCountEqual(keys, self.draw["ids"])
        for q in questions:
            self.assertEqual(set(q), {"id", "observation"})
            self.assertRegex(q["id"], "^[0-9a-f]{32}$")
            obs = q["observation"]
            self.assertEqual(set(obs), {"history", "options", "brief", "request"})
            self.assertEqual(obs["history"], [])
            self.assertEqual(obs, self.rows[self.draw["ids"].index(q["id"])]["observation"])
        with self.assertRaises(FileExistsError):
            blind.export(self.root, ["inbox"], 1)

    def test_order_independent_import_and_invalid_predictions(self):
        self.answers[2]["answer"] = "unparseable generated text"
        self.answers[5]["answer"] = {"wrong": "shape"}
        self.answers[9]["answer"] = None
        self.predictions.write_bytes(encode(reversed(self.answers)))
        report = blind.score(self.draw, self.commitment, self.predictions, "offline")
        self.assertEqual(verify(report), report)
        self.assertNotIn("unparseable", json.dumps(report))
        self.assertEqual([i for i, r in enumerate(report["rows"]) if not r["passed"]], [2, 5, 9])
        self.predictions.write_bytes(encode(self.answers))
        self.assertEqual(
            report, blind.score(self.draw, self.commitment, self.predictions, "offline")
        )

    def test_incomplete_extra_duplicate_unknown_or_malformed_answers(self):
        tail = self.answers[1:]
        original = self.answers[0]
        for reason, raw in [
            ("missing", encode(tail)),
            ("extra", encode(self.answers + [original])),
            ("duplicate ID", encode([tail[0], *tail])),
            ("unknown ID", encode([{**original, "id": "missing"}, *tail])),
            ("bad envelope", encode([{**original, "extra": True}, *tail])),
            ("duplicate JSON key", b'{"id":"a","answer":null,"id":"b"}\n'),
            ("answer line 1", b"not JSON\n"),
            ("invalid JSON number", b'{"id":"a","answer":NaN}\n'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.predictions.write_bytes(raw)
                blind.score(self.draw, self.commitment, self.predictions, "offline")

    def test_altered_manifest_questionnaire_or_mapping(self):
        with self.assertRaisesRegex(ValueError, "prior commitment"):
            blind.open_draw(self.private, self.public, "wrong")
        questions = self.public.read_bytes()
        self.public.write_bytes(questions + b"\n")
        with self.assertRaisesRegex(ValueError, "question file"):
            blind.open_draw(self.private, self.public, self.commitment)
        self.public.write_bytes(questions)
        ids = self.draw["ids"]
        ids[0], ids[-1] = ids[-1], ids[0]
        altered = json.dumps(self.draw).encode()
        self.private.write_bytes(altered)
        with self.assertRaisesRegex(ValueError, "observation"):
            blind.open_draw(self.private, self.public, hashlib.sha256(altered).hexdigest())

    def test_cli_open_and_regrade(self):
        new = self.root / "next"
        output = StringIO()
        with redirect_stdout(output):
            blind.main(["prepare", "--out", str(new), "--world", "commute"])
        self.assertEqual(len(output.getvalue().strip()), 64)
        self.predictions.write_bytes(encode(self.answers))
        common = [
            "--private",
            str(self.private),
            "--questions",
            str(self.public),
            "--commitment",
            self.commitment,
        ]
        predictions = ["--answers", str(self.predictions)]
        verify_args = ["verify", *common, *predictions, "--report", str(self.report)]
        with redirect_stdout(StringIO()):
            blind.main(["verify", *common])
            blind.main(
                ["score", *common, *predictions, "--agent", "external", "--out", str(self.report)]
            )
            blind.main(verify_args)
        self.answers[0]["answer"] = ""
        self.predictions.write_bytes(encode(self.answers))
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            blind.main(verify_args)
