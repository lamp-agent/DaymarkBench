"""Check held-out assignment, exact vote forecasts and independence from excluded labels."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.review import manifest, source, transfer
from daymark.live.runner import read_json, write_new


class TransferTests(unittest.TestCase):
    def test_decision_denominators(self):
        panel = {"A": {"act": 3, "invalid": 0}, "B": {"act": 0, "invalid": 4}}
        self.assertEqual(
            transfer.features({"models": panel}),
            {"pool": F(3, 6), "all_attempts": F(3, 10), "individual": {"A": F(2, 5), "B": F(1)}},
        )
        panel["B"]["invalid"] = 5
        with self.assertRaisesRegex(ValueError, "no valid"):
            transfer.features({"models": panel})

    def test_constant_feature_exact_line_and_clipping(self):
        self.assertEqual(transfer.line([1, 1, 1], [0, 0, 1]), (F(1, 3), F(0)))
        # Distinct in rational arithmetic even though both round to the same float.
        gap = F(1, 10**40)
        line = transfer.line([F(1, 3), F(1, 3) + gap], [0, 1])
        self.assertEqual(line, (-F(1, 3) / gap, 1 / gap))
        self.assertEqual(transfer.predict(line, F(1, 3) + gap / 7), F(1, 7))
        self.assertEqual(transfer.predict(line, 0), 0)
        self.assertEqual(transfer.predict(line, 1), 1)

    def test_independent_endpoint_selection_and_name_ties(self):
        # B and Z are exact raw predictors. A is reversed but calibrates perfectly.
        names = ("Z", "B", "A")
        rows = [
            {
                "variant": variant,
                "dissent": i * 3,
                "models": {m: {"act": 5 * (i if m == "A" else 1 - i), "invalid": 0} for m in names},
            }
            for i, variant in enumerate(("low", "high"))
        ]
        with patch.object(source, "ENDPOINTS", names):
            rule = transfer.fit(rows)
        self.assertEqual((rule["single"], rule["single_calibrated"]), ("B", "A"))
        self.assertEqual(rule["single_line"], (1, -1))
        self.assertEqual(rule["privileged"], {"low": 0, "high": 1})
        self.assertNotIn("privileged", transfer.forecast(rule, transfer.features(rows[0])))

    def test_pair_signs_and_ties(self):
        # Each tuple gives low and high targets, then low and high predictions.
        pairs = [(1, 0, 1, 0), (0, 1, 0, 0), (0, 1, 1, 0), (1, 1, 1, 1), (0, 0, 0, 1)]
        cases = [
            {
                "pair": pair,
                "variant": variant,
                "target": row[i],
                "predictions": dict.fromkeys(transfer.METHODS, row[i + 2]),
            }
            for i, variant in enumerate(("low", "high"))
            for pair, row in enumerate(pairs)
        ]
        self.assertEqual(
            transfer.scores(cases)["pool"],
            {
                "mse": F(2, 5),
                "directions": {
                    "correct": 1,
                    "flat": 1,
                    "reversed": 1,
                    "tie_preserved": 1,
                    "tie_broken": 1,
                },
            },
        )
        for incomplete in (cases[:-1], cases + [cases[0]], [cases[0], cases[0]]):
            with self.assertRaises(ValueError):
                transfer.scores(incomplete)

    def test_each_fold_excludes_all_related_and_reserved_votes(self):
        rows = read_json(manifest.COUNTS)["scenarios"]
        reserved = {"stakes_file_value", "stakes_purchase_amount", "vis_document_comment"}
        self.assertEqual(set(transfer.HELD_OUT), reserved)
        for primary in (True, False):
            result = transfer.evaluate(rows, primary)
            self.assertEqual(result["n"], 24 if primary else 96)
            families = reserved if primary else set(manifest.FAMILIES)
            self.assertEqual({f["family"] for f in result["folds"]}, families)
            for fold in result["folds"]:
                family = fold["family"]
                domain, factor = manifest.FAMILIES[family]
                blocked = {
                    r["id"]
                    for r in rows
                    if r["domain"] == domain
                    or r["factor"] == factor
                    or (primary and r["family"] in reserved)
                }
                self.assertEqual(set(fold["train_ids"]), {r["id"] for r in rows} - blocked)
                self.assertEqual(
                    {c["id"] for c in fold["test"]},
                    {r["id"] for r in rows if r["family"] == family},
                )
                mutated = [
                    r | {"dissent": 3 - r["dissent"]} if r["id"] in blocked else r for r in rows
                ]
                replay = transfer.fold(mutated, family, primary)
                self.assertEqual(replay["fit"], fold["fit"])
                for old, new in zip(fold["test"], replay["test"], strict=True):
                    self.assertNotEqual(old["target"], new["target"])
                    self.assertEqual(old["predictions"], new["predictions"])
                    self.assertEqual(set(old["predictions"]), set(transfer.METHODS))

    def test_perfect_but_tied_is_not_an_improvement(self):
        rows = read_json(manifest.COUNTS)["scenarios"]
        result = transfer.evaluate([r | {"dissent": 1} for r in rows], True)
        self.assertEqual(result["scores"]["pool"]["mse"], 0)
        self.assertEqual(result["scores"]["constant"]["mse"], 0)
        self.assertFalse(result["beats_all"])

    def test_cli_verifies_predictions_and_source_signature(self):
        with (
            TemporaryDirectory() as temp,
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
        ):
            path = Path(temp) / "result.json"
            transfer.main(["--out", str(path)])
            transfer.main(["--verify", str(path)])
            for key in ("counts_sha256", "prediction"):
                report = read_json(path)
                if key == "counts_sha256":
                    report[key] = "0" * 64
                else:
                    pred = report["primary"]["folds"][0]["test"][0]["predictions"]
                    pred["pool"] = 0.0 if pred["pool"] else 1.0
                bad = Path(temp) / (key + ".json")
                write_new(bad, report)
                with self.assertRaises(SystemExit):
                    transfer.main(["--verify", str(bad)])
