"""Repeated acquisitions preserve month boundaries and never execute an agent at replay."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark.delegation import batch, runner
from daymark.live.runner import read_json

DESIGN = {"worlds": ["studio"], "seeds": [200], "caps": [1], "views": ["own"], "feedback": True}


class Measured:
    def __init__(self):
        self.usage = []

    def act(self, obs):
        self.usage.append(
            {
                "requests": 1,
                "input_tokens": obs["day"],
                "output_tokens": 2,
                "elapsed_ms": 3,
                "private": "no",
            }
        )
        return {"op": "keep"}


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "acquisition"

    def run_batch(self, **opts):
        return batch.collect(self.path, "test:agent", revision="config-1", design=DESIGN, **opts)

    def test_repeats_and_portable_files(self):
        got = self.run_batch(create=Measured, repeats=2, sampled=True)
        self.assertEqual([r["run"] for r in got["results"]], [1, 2])
        totals = got["results"][0]["totals"]
        self.assertEqual(
            (totals["requests"], totals["output_tokens"], totals["elapsed_ms"]), (256, 512, 768)
        )
        self.assertEqual(totals["input_tokens"], 16 * sum(batch.DAYS))
        self.assertNotIn("private", (self.path / "usage-001.json").read_text())
        (self.path / "sessions").rename(self.path / "detached")
        with patch.object(runner, "factory", side_effect=AssertionError):
            self.assertEqual(batch.verify(self.path), got)
        with self.assertRaises(FileExistsError):
            self.run_batch(create=Measured)

    def test_resuming_restarts_only_partial_month(self):
        created = []
        closed = []

        class Sometimes(Measured):
            def __init__(self):
                super().__init__()
                created.append(1)

            def act(self, obs):
                if len(created) == 3 and obs["day"] == 17:
                    raise RuntimeError("provider unavailable")
                return super().act(obs)

            def close(self):
                closed.append(1)

        with self.assertRaisesRegex(RuntimeError, "provider"):
            self.run_batch(create=Sometimes)
        self.assertEqual(len(closed), 3)
        self.assertEqual(len(list((self.path / "sessions" / "001").glob("*.json"))), 2)
        with self.assertRaisesRegex(ValueError, "settings"):
            self.run_batch(create=Sometimes, sampled=True, resume=True)
        self.run_batch(create=Sometimes, resume=True)
        self.assertEqual(len(created), 17)
        self.assertEqual(closed, created)
        self.run_batch(create=lambda: self.fail("ran a finished month"), resume=True)
        with self.assertRaisesRegex(ValueError, "different cached"):
            batch.collect(
                self.path,
                "other:agent",
                label="test:agent",
                revision="config-1",
                design=DESIGN,
                create=Measured,
                resume=True,
            )

    def test_bad_last_usage_leaves_no_partial_checkpoint(self):
        class BadLast(Measured):
            def act(self, obs):
                action = super().act(obs)
                if obs["day"] == 30:
                    self.usage[-1]["elapsed_ms"] = -1
                return action

        with self.assertRaisesRegex(ValueError, "invalid usage"):
            self.run_batch(create=BadLast)
        self.assertFalse((self.path / "sessions" / "001" / "000000.json").exists())
        got = self.run_batch(create=Measured, resume=True)
        self.assertEqual(got["results"][0]["totals"]["requests"], 256)

    def test_whole_month_is_validated_before_publication(self):
        with (
            patch.object(batch, "_measurement", side_effect=ValueError("bad timing row")),
            self.assertRaisesRegex(ValueError, "bad timing row"),
        ):
            self.run_batch(create=Measured)
        self.assertFalse((self.path / "sessions" / "001" / "000000.json").exists())

    def test_wrong_metric_refused_even_with_fresh_summary_hash(self):
        self.run_batch(create=Measured)
        path = self.path / "usage-001.json"
        obj = read_json(path)
        obj["months"][0][0]["output_tokens"] = False
        path.write_text(batch.json.dumps(obj), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "invalid usage"):
            batch.verify(self.path)

    def test_costs_missing_not_zero(self):
        archive = batch.collect(self.path, "idle", revision="r1", design=DESIGN)
        row = archive["results"][0]["totals"]
        self.assertIsNone(row["requests"])
        self.assertEqual(row["missing_usage"], 256)
        run = read_json(self.path / "run-001.json")
        self.assertEqual(run, runner.run("idle", **DESIGN))
