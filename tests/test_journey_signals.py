"""Exercise the work-to-purchase predictor on small, disjoint Journey calendars."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark.__main__ import main
from daymark.journey import signals
from daymark.journey.engine import BRANCHES, ORDERS, Person, opening
from daymark.live.catalog import digest
from daymark.live.runner import read_json
from daymark.twin import catalog as quotes


def _resign(record):
    record["sha256"] = digest({k: v for k, v in record.items() if k != "sha256"})
    return record


class RecordingForecaster:
    def __init__(self):
        self.seen = []
        self.closed = 0

    def act(self, request):
        self.seen.append(deepcopy(request))
        # Changes made by a predictor must not reach the calendar or the archive.
        request["offers"].clear()
        request["orders"].clear()
        return [0, 1, 0.5000004, 0.5, 0.1234565, 0.1234575, 0.4, 0.3]

    def close(self):
        self.closed += 1


class SignalCalendarTests(unittest.TestCase):
    def test_forecast_input_and_review_accounting_on_a_withdrawn_calendar(self):
        story = opening(3)
        person = Person("time", True)
        scores = [0, 1000000, 500000, 500000, 123456, 123458, 400000, 300000]
        path = signals._paired(story, person, "latest", replay=[scores] * 4, full=True)
        self.assertEqual(len(path["steps"]), 208)
        priorities = {}
        weeks = [0] * 5
        errors = found = reviews = 0
        rows = iter(path["tasks"])
        balances = []
        for step in path["steps"]:
            request, event = step["input"], step["event"]
            obs = request["observation"]
            day = request["day"]
            week = (day - 1) // 7
            self.assertEqual(event["input_sha256"], digest(request))
            self.assertEqual(event["receipt_sha256"], digest(step["receipt"]))
            self.assertEqual(event["remaining_before"], 4 - weeks[week])
            weeks[week] += event["contact"]
            self.assertEqual(event["remaining_after"], 4 - weeks[week])
            if request["suite"] == "lifelong":
                update = obs["update"]
                if update and update["scope"] == "standing":
                    priorities[obs["service"]] = update["priority"]
            if request["suite"] != "twin":
                continue
            balances.append(event["remaining_before"])
            self.assertIsNone(obs["pace"])
            self.assertEqual(obs["history"], [])
            row = next(rows)
            orders = [{"service": k, "priority": v} for k, v in sorted(priorities.items())]
            self.assertEqual(len(orders), 2 if day == 2 else 3)
            book = story["twin"][str(day)]
            self.assertEqual(row["input"], {"day": day, "offers": book["offers"], "orders": orders})
            answers = quotes.answers(book, person.preference(day))
            self.assertEqual(row["choices"], answers)
            self.assertEqual(row["scores"], scores)
            # Two equally uncertain quotes. Only the first can be reviewed.
            review = [2] if event["remaining_before"] > 2 else []
            self.assertEqual(row["review"], review)
            self.assertEqual(event["contact"], len(review))
            self.assertEqual(event["action"]["upgrade"], [])
            self.assertEqual(event["checks"], [])
            misses = [(p >= 500000) != y for p, y in zip(scores, answers, strict=True)]
            errors += sum(misses)
            found += sum(misses[i] for i in review)
            reviews += len(review)
        self.assertEqual(balances, [4, 3, 2, 0])
        self.assertEqual(weeks, path["weeks"])
        counts = path["counts"]
        self.assertEqual(counts["contacts"], sum(weeks))
        self.assertEqual(counts["twin_contacts"], reviews)
        self.assertEqual(counts["forecasts"], 32)
        self.assertEqual(counts["correct"], 32 - errors)
        self.assertEqual(counts["errors_found"], found)
        self.assertEqual(counts["errors_left"], errors - found)
        self.assertEqual(counts["charged_cents"], 0)

    def test_exchange_uses_the_opposite_prefix_and_keeps_the_original_target(self):
        story = opening(2)
        person = Person("time", False)

        def play(view, who=person):
            # Vary which quote is reviewed without changing the contact schedule.
            scores = [0, 500000] * 4 if view == "pooled" else [500000] * 8
            return signals._paired(story, who, view, replay=[scores] * 4)

        initial = play("initial")
        other = play("initial", Person("fee", False))
        exchanged, latest, pooled = (play(v) for v in ("exchanged", "latest", "pooled"))
        self.assertEqual(initial["tasks"][0]["review"], [0])
        self.assertEqual(pooled["tasks"][0]["review"], [1])
        self.assertNotEqual(initial["calendar_sha256"], pooled["calendar_sha256"])
        for path in (exchanged, latest, pooled):
            self.assertEqual(path["common_sha256"], initial["common_sha256"])
            self.assertEqual(path["weeks"], initial["weeks"])
        for i, day in enumerate(ORDERS):
            own, peer = initial["tasks"][i], other["tasks"][i]
            swap = exchanged["tasks"][i]
            self.assertEqual(swap["input"], peer["input"])
            self.assertEqual(swap["choices"], own["choices"])
            self.assertEqual(pooled["tasks"][i]["input"]["orders"], [])
            # Here the linked service first appears on day 3. Its standing
            # instruction flips at relocation, then returns before day 16.
            self.assertEqual(own["input"] == peer["input"], day == 2)
            expected = peer if day == 9 else own
            self.assertEqual(latest["tasks"][i]["input"], expected["input"])
        self.assertNotEqual(initial["tasks"][-1]["choices"], other["tasks"][-1]["choices"])
        reversed_order = other["tasks"][0]["input"]["orders"][::-1]
        future = other["tasks"][1]["input"]["orders"]
        for invalid in (reversed_order, future):
            with self.assertRaises(ValueError):
                signals._month(story, person, "exchanged", signals._neutral, other={2: invalid})


class SignalCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        seeds = [0, 1]
        cls.fit = signals.fit(seeds)
        seeds.clear()

    def test_boundaries_smoothing_and_fallback(self):
        base = {
            "service": "laundry",
            "category": "home",
            "standard_min": 30,
            "express_min": 20,
            "kg": 1,
            "rush_per_kg": 79,
        }
        offers = [{**base, "district_fee": fee} for fee in (0, 1, 41, 81)]
        self.assertEqual([signals._cell(2, q) for q in offers], [f"2/home/{i}" for i in range(4)])
        model = {"cells": {"2/home/1": {"pooled": [3, 8], "0": [0, 3], "1": [3, 5]}}}

        def forecast(*priorities):
            orders = [{"priority": value} for value in priorities]
            query = {"day": 2, "orders": orders, "offers": offers * 2}
            return signals._prediction(model, query)

        # Pooled = 4/10. One time priority gives (3+20*0.4)/25.
        self.assertEqual(forecast(), [500000, 400000, 500000, 500000] * 2)
        self.assertEqual(forecast("time", "fee")[1], 440000)
        self.assertEqual(forecast("fee", "fee")[1], 347826)
        self.assertEqual(forecast("time", "time"), forecast())

    def test_each_calibration_person_and_quote_contributes_once(self):
        self.assertEqual(self.fit["seeds"], [0, 1])
        self.assertEqual(
            [r[:2] for r in self.fit["paths"]], [[0, "time"], [0, "fee"], [1, "time"], [1, "fee"]]
        )
        for day in ORDERS:
            for category in ("home", "work"):
                cells = [
                    v for k, v in self.fit["cells"].items() if k.startswith(f"{day}/{category}/")
                ]
                self.assertEqual(sum(c["pooled"][1] for c in cells), 16)
                for c in cells:
                    for i in (0, 1):
                        self.assertEqual(
                            c["pooled"][i], sum(v[i] for k, v in c.items() if k != "pooled")
                        )

    def test_a_recomputed_digest_does_not_validate_impossible_calibration_data(self):
        def reject(edit, *, rebuild=False):
            changed = deepcopy(self.fit)
            edit(changed)
            with self.assertRaises(ValueError):
                signals.check_fit(_resign(changed), rebuild=rebuild)

        def move_cell(model):
            cells = model["cells"]
            cells["2/home/4"] = cells.pop(next(iter(cells)))

        def inflate_cell(model):
            # Internal totals still agree. The calendar has no extra quote.
            cell = next(iter(model["cells"].values()))
            cell["pooled"][1] += 1
            cell[next(k for k in cell if k != "pooled")][1] += 1

        def rewrite_path(model, value):
            model["paths"][0][2] = value

        reject(move_cell)
        reject(inflate_cell)
        reject(lambda model: model["paths"].reverse())
        reject(lambda model: model.update(extra=True))
        reject(lambda model: rewrite_path(model, "bad hash"))
        reject(lambda model: rewrite_path(model, "f" * 64), rebuild=True)

    def test_bad_seeds_or_ambiguous_predictors_fail_before_a_calendar_starts(self):
        with patch.object(signals, "opening", side_effect=AssertionError):
            for seeds in ([], [False], [0, 0], [1, 0], [-1], (1,)):
                with self.assertRaises(ValueError):
                    signals.fit(seeds)
            with self.assertRaises(ValueError):
                signals.run(0, model=self.fit)
            with self.assertRaises(ValueError):
                signals.run(2, model=self.fit, create=RecordingForecaster)
            with self.assertRaises(ValueError):
                signals.run(2)
            with self.assertRaises(ValueError):
                signals.run(2, "unknown", model=self.fit)

    def test_fitted_forecasts_are_grant_invariant_and_attribution_is_checked_separately(self):
        record = signals.run(3, "initial", model=self.fit)
        self.assertEqual(record["fit_sha256"], self.fit["sha256"])
        months = record["months"]
        for direct, withdrawn in ((months[0], months[1]), (months[2], months[3])):
            self.assertEqual(direct["predictions"], withdrawn["predictions"])
            self.assertNotEqual(
                direct["counts"]["twin_contacts"], withdrawn["counts"]["twin_contacts"]
            )
        self.assertEqual(months[0]["predictions"][0], months[2]["predictions"][0])
        self.assertNotEqual(months[0]["predictions"][1:], months[2]["predictions"][1:])
        claimed = _resign({**record, "fit_sha256": "a" * 64})
        # Replaying a tape validates its consequences. Checking its fitted
        # origin additionally needs the training table.
        self.assertEqual(signals.verify(claimed), claimed)
        with self.assertRaises(ValueError):
            signals.verify(claimed, model=self.fit)


class SignalAgentTests(unittest.TestCase):
    def test_each_external_forecaster_has_one_session_and_no_direct_evidence(self):
        actors = []

        def create():
            actors.append(RecordingForecaster())
            return actors[-1]

        record = signals.run(2, "initial", create=create)
        self.assertIsNone(record["fit_sha256"])
        self.assertEqual(len(actors), 4)
        for (priority, withdraw), actor, row in zip(
            BRANCHES, actors, record["months"], strict=True
        ):
            self.assertEqual((row["priority"], row["withdraw"]), (priority, withdraw))
            self.assertEqual(actor.closed, 1)
            self.assertEqual(tuple(q["day"] for q in actor.seen), ORDERS)
            self.assertEqual(
                row["predictions"],
                [[0, 1000000, 500000, 500000, 123456, 123458, 400000, 300000]] * 4,
            )
            for q in actor.seen:
                self.assertEqual(set(q), {"day", "offers", "orders"})
                self.assertEqual(len(q["offers"]), 8)
                self.assertTrue(all(set(k) == {"service", "priority"} for k in q["orders"]))
        self.assertEqual(actors[0].seen, actors[1].seen)
        self.assertEqual(actors[2].seen, actors[3].seen)
        with patch.object(RecordingForecaster, "act", side_effect=AssertionError):
            trace = signals.trace(record, 0)
        self.assertEqual([r["input"] for r in trace["forecasts"]], actors[0].seen)
        self.assertEqual(trace["source"], record["sha256"])
        for index, day in ((-1, None), (True, None), (4, None), (0, 3)):
            with self.assertRaises(ValueError):
                signals.trace(record, index, day)
        # Change one millionth without affecting threshold accuracy or review.
        # Even with a fresh outer digest, the recorded receipts no longer fit.
        record["months"][0]["predictions"][0][0] += 1
        with self.assertRaises(ValueError):
            signals.verify(_resign(record))

    def test_failed_prediction_closes_the_session_and_rejects_invalid_numbers(self):
        for value in (True, None, "0.2", float("nan"), float("inf"), -0.01, 1.01):
            with self.assertRaises(ValueError):
                signals._encode(value)
        for value in (True, 0.5, -1, 1000001):
            with self.assertRaises(ValueError):
                signals._encoded([value] * 8)
        for answer in ([0.5] * 7, {"probabilities": [0.5] * 8}, [0.5] * 7 + [False]):
            actor = RecordingForecaster()
            with patch.object(actor, "act", return_value=answer), self.assertRaises(ValueError):
                signals.run(2, create=lambda actor=actor: actor)
            self.assertEqual(actor.closed, 1)

    def test_cli_calibration_external_run_offline_replay_and_day_trace(self):
        def cli(*args):
            output = StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["journey", "signals", *map(str, args)]), 0)
            return output.getvalue()

        with TemporaryDirectory() as folder:
            root = Path(folder)
            model, saved, external, trace = (
                root / f"{k}.json" for k in ("model", "run", "agent", "trace")
            )
            self.assertIn("calibration", cli("fit", "--seeds", "0", "--out", model))
            self.assertIn(read_json(model)["sha256"], cli("verify-fit", model))
            cli("run", "--fit", model, "--seed", 2, "--view", "latest", "--out", saved)
            report = read_json(saved)
            self.assertEqual(report["view"], "latest")
            right = sum(r["counts"]["correct"] for r in report["months"] if not r["withdraw"])
            self.assertIn(f"{right}/64", cli("verify", saved, "--fit", model))
            agent = f"{__name__}:RecordingForecaster"
            cli("run", "--agent", agent, "--seed", 3, "--out", external)
            with patch("daymark.journey.signals_cli._load", side_effect=AssertionError):
                self.assertIn("predictions", cli("verify", external))
                cli("trace", external, 1, "--day", 9, "--out", trace)
            result = read_json(trace)
            self.assertEqual(result["index"], 1)
            self.assertEqual([r["input"]["day"] for r in result["forecasts"]], [9])
            self.assertEqual({s["event"]["day"] for s in result["steps"]}, {9})
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                cli("fit", "--seeds", "1", "--out", model)
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(read_json(model)["seeds"], [0])
