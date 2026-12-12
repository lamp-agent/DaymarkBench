"""Synthetic end-to-end checks for the offline trainer submission interface."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from benchmarks.recheck import analysis, evaluate
from benchmarks.recheck.policies import TRAINERS

AGENT = __name__ + ":train"


def _rows():
    # All eight offers tie under surprise. Four participants change the last
    # item, two change the first, and four change nothing.
    rows = []
    for person in range(10):
        old = int(person >= 5)
        for product in range(8):
            changed = (person < 4 and product == 7) or (4 <= person < 6 and product == 0)
            rows.append(
                {
                    "person": 972100 + person,
                    "product": 834900 + product,
                    "cents": 5600,
                    "earlier": old,
                    "later": old ^ changed,
                    "predictions": {"private": [person]},
                }
            )
    return rows[::-1]


def train(training_rows):
    """A minimal external trainer, checking its earlier-only view before ranking."""
    fields = {"product", "cents", "earlier"}
    if any(set(r) != fields for r in training_rows):
        raise AssertionError("unexpected training fields")
    triples = [(r["product"], r["cents"], r["earlier"]) for r in training_rows]
    if triples != sorted(triples):
        raise AssertionError("unexpected training order")

    def create(history):
        if any(set(r) != fields for r in history):
            raise AssertionError("unexpected history fields")
        products = [r["product"] for r in reversed(history)]

        def choose(receipts):
            if any(set(r) != {"product", "later"} for r in receipts):
                raise AssertionError("unexpected receipt fields")
            return products[len(receipts)]

        return SimpleNamespace(choose=choose)

    return create


class RecheckEvaluateTests(unittest.TestCase):
    def test_external_trainer_cost_prefixes_and_paired_difference(self):
        rows = _rows()
        report = evaluate.evaluate(rows, AGENT)
        self.assertEqual(report, evaluate.evaluate(rows[::-1], AGENT))
        self.assertEqual(report["training"], "earlier")
        self.assertEqual(report["primary_budget"], 4)
        self.assertEqual(report["changes"], 6)
        self.assertEqual(set(report["budgets"]), {"1", "2", "4", "8"})
        for k in (1, 2, 4, 8):
            result = report["budgets"][str(k)]
            self.assertEqual(result["reviews"], k * 10)
            self.assertEqual(result["agent"]["hits"], 4 if k < 8 else 6)
            self.assertEqual(result["surprise"]["hits"], 2 if k < 8 else 6)
        main = report["budgets"]["4"]
        self.assertEqual(main["agent"]["reviews_per_hit"], 10)
        self.assertEqual(main["surprise"]["yes_to_no"], 1)
        delta = main["agent_minus_surprise"]
        self.assertEqual([delta[k] for k in ("total", "gained", "lost", "tied")], [2, 4, 2, 4])
        self.assertEqual(delta["mean"], 0.2)
        expected = [0.2 + sign * 1.96 * sqrt(5.6 / 90) for sign in (-1, 1)]
        self.assertEqual(delta["ci95"], [round(v, 9) for v in expected])
        self.assertEqual(len(delta["folds"]), 5)

    def test_paired_training_must_be_explicit_and_reference_stays_blind(self):
        seen = []

        def paired(rows):
            seen.append({r["person"] for r in rows})
            self.assertEqual(len(rows), 64)
            for r in rows:
                self.assertEqual(set(r), {"product", "cents", "earlier", "person", "later"})
            return train([])

        def reference(rows):
            train(rows)  # Checks absence of person and later, and canonical ordering.
            return TRAINERS["surprise"](rows)

        with patch.object(evaluate, "import_module", return_value=SimpleNamespace(train=paired)):
            with self.assertRaises(KeyError):
                evaluate.evaluate(_rows(), "example:train")
            builtins = {**TRAINERS, "surprise": reference}
            with patch.object(evaluate, "TRAINERS", builtins):
                report = evaluate.evaluate(_rows(), "example:train", "paired")
        self.assertEqual(report["training"], "paired")
        self.assertEqual(report["surprise_training"], "earlier")
        self.assertEqual(len(seen), 5)
        for held, people in enumerate(seen):
            self.assertEqual(people, {972100 + i for i in range(10) if i % 5 != held})

    def test_bundled_agents_match_existing_summaries(self):
        rows = _rows()
        with self.assertRaisesRegex(ValueError, "paired"):
            evaluate.evaluate(rows, "adaptive")
        reference = evaluate.evaluate(rows, "surprise")
        adaptive = evaluate.evaluate(rows, "adaptive", "paired")
        planned = analysis.analyze(rows)
        for key, stats in adaptive["budgets"].items():
            self.assertEqual(stats["agent"], planned["budgets"][key]["policies"]["adaptive"])
            self.assertEqual(stats["surprise"], reference["budgets"][key]["agent"])
            self.assertEqual(reference["budgets"][key]["agent_minus_surprise"]["tied"], 10)
        no_changes = [dict(row, later=row["earlier"]) for row in rows]
        empty = evaluate.evaluate(no_changes, "surprise")["budgets"]["4"]
        self.assertIsNone(empty["agent"]["reviews_per_hit"])
        self.assertIsNone(empty["agent"]["fraction_of_changes_found"])

    def test_cli_refits_and_never_writes_participant_data_or_overwrites(self):
        trainer = Mock(wraps=train)
        with (
            TemporaryDirectory() as tmp,
            patch.object(evaluate, "load", return_value=_rows()) as loader,
            patch(__name__ + ".train", trainer),
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()),
        ):
            cli = ["--cache", tmp, "--agent", AGENT]
            path = Path(tmp) / "summary.json"
            evaluate.main([*cli, "--out", str(path)])
            self.assertEqual(trainer.call_count, 5)
            loader.assert_called_once_with(Path(tmp))
            original = path.read_text(encoding="utf-8")
            for token in ('"paths"', '"person"', '"product"', "972100", "834900", "private"):
                self.assertNotIn(token, original + output.getvalue())
            with self.assertRaises(SystemExit):
                evaluate.main([*cli, "--out", str(path)])
            self.assertEqual(loader.call_count, 1)
            evaluate.main([*cli, "--verify", str(path)])
            self.assertEqual(trainer.call_count, 10)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            altered = json.loads(original)
            altered["budgets"]["4"]["agent"]["hits"] = 4.0
            path.write_text(json.dumps(altered), encoding="utf-8")
            with self.assertRaises(SystemExit):
                evaluate.main([*cli, "--verify", str(path)])
            self.assertEqual(trainer.call_count, 15)

    def test_cli_rejects_bad_options_before_loading_and_redacts_callback_errors(self):
        def broken(rows):
            print("private row", rows[0])
            raise RuntimeError(f"private row {rows[0]}")

        with (
            TemporaryDirectory() as tmp,
            patch.object(evaluate, "load", return_value=_rows()) as loader,
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as errors,
        ):
            path = Path(tmp) / "report.json"
            cli = ["--cache", tmp, "--out", str(path), "--agent"]
            for agent in ("adaptive", "not-a-module:train", "pkg:run", "pkg", "pkg:train:extra"):
                with self.subTest(agent=agent), self.assertRaises(SystemExit):
                    evaluate.main([*cli, agent])
            loader.assert_not_called()
            with (
                patch.object(evaluate, "import_module", return_value=SimpleNamespace(train=broken)),
                self.assertRaises(SystemExit),
            ):
                evaluate.main([*cli, "example:train", "--training", "paired"])
            self.assertNotIn("private row", output.getvalue() + errors.getvalue())
            self.assertIn("RuntimeError", errors.getvalue())
            self.assertFalse(path.exists())
