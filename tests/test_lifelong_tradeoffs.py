"""Annual preference forecasts with fixed menus, delayed choices and deterministic replay."""

import json
import unittest
from copy import deepcopy
from itertools import product
from random import Random
from unittest.mock import patch

from daymark.lifelong import tradeoffs as study
from daymark.lifelong.services import costs, supply
from daymark.live.catalog import digest


def _menu(boundary=49):
    # p1 is one minute slower and cheaper by exactly the boundary amount.
    item = {"opens": 8, "closes": 17, "screens": 1, "hourly_cents": 10}
    return {
        "day": 7,
        "job": {"start": 9, "end": 10, "screens": 1},
        "offers": [
            {**item, "id": "p2", "commute_min": 9, "entry_cents": boundary},
            {**item, "id": "p1", "commute_min": 10, "entry_cents": 0},
        ],
    }


class AnnualCalendar(unittest.TestCase):
    def test_fixed_roles_display_and_independent_start_stream(self):
        for seed in range(4):
            stream = study.build(seed)
            self.assertEqual(len(stream["events"]), 365)
            prefix = f"{study.VERSION}/"
            self.assertEqual(stream["start"], Random(f"{prefix}start/{seed}").randint(57, 84))
            rng = Random(f"{prefix}supply/{seed}")
            display = Random(f"{prefix}display/{seed}")
            previous = None
            for day, event in enumerate(stream["events"], 1):
                job, offers = supply("desk", rng, ("p1", "p2", "p3", "p4"), previous)
                self.assertEqual(
                    event,
                    {
                        "service": "desk",
                        "day": day,
                        "job": job,
                        "offers": display.sample(offers, 4),
                    },
                )
                if previous is not None:
                    self.assertTrue(
                        all(a["id"] != b["id"] for a, b in zip(previous, offers, strict=True))
                    )
                previous = offers
                self.assertEqual(sum(costs("desk", job, item) is not None for item in offers), 3)

    def test_integer_schedule_at_all_knots_and_in_both_directions(self):
        for t in (-90, -1, 0, 1, 59, 60, 119, 120, 121, 149, 150, 151, 269, 270, 271, 365):
            values = {
                "steady": 600,
                "ramp": max(600, min(11400, 600 + 90 * t)),
                "step": 600 if t < 60 else 11400,
                "return": max(600, min(11400, 600 + 90 * t, 11400 - 90 * (t - 150))),
            }
            for profile, expected in values.items():
                self.assertEqual(study.weight_numerator(profile, "up", t), expected)
                self.assertEqual(study.weight_numerator(profile, "down", t), 12000 - expected)

    def test_tied_choices_both_pass_and_feedback_uses_the_smaller_id(self):
        events = [{"service": "desk", **_menu(5), "day": day} for day in (7, 8)]
        story = {"start": 65, "events": events}
        menus = [study._feasible(e) for e in events]
        steps, counts = study._play(story, menus, "steady", "up", {}, lambda obs: "p2")
        self.assertEqual(counts["passed"], 2)
        self.assertEqual(counts["excess_120"], 0)
        self.assertEqual(steps[0]["optimal"], ["p1", "p2"])
        self.assertEqual(steps[0]["selected"], "p2")
        self.assertEqual(steps[1]["observation"]["feedback"], {**_menu(5), "id": "p1"})


class Estimation(unittest.TestCase):
    def test_tied_boundary_and_lower_median(self):
        model = study.Control("all")
        self.assertEqual(model.act({**_menu(), "feedback": None}), "p2")
        self.assertEqual(model.weight, 50)
        # The tie at 49 is included, giving fifty minimizers and lower median 24.
        model.act({**_menu(), "feedback": {**_menu(), "id": "p1"}})
        self.assertEqual(model.errors, [0] * 50 + [1] * 51)
        self.assertEqual(model.weight, 24)
        self.assertEqual(model.act({**_menu(24), "feedback": None}), "p1")

    def test_eight_feedback_window_and_empty_days(self):
        models = [study.Control(name) for name in study.ARMS]
        for i in range(16):
            feedback = {**_menu(30), "id": "p1"} if i < 8 else {**_menu(70), "id": "p2"}
            weights = []
            for model in models:
                model.act({**_menu(), "feedback": feedback})
                previous = model.weight, model.updates, list(model.errors)
                model.act({**_menu(), "feedback": None})
                self.assertEqual((model.weight, model.updates, model.errors), previous)
                weights.append(model.weight)
            if i < 8:
                self.assertEqual(weights, [15, 15, 15])
        # 0..30 and 70..100 tie under all-history fitting. The lower median is 30.
        self.assertEqual(weights, [30, 85, 15])
        self.assertEqual([model.updates for model in models], [16, 16, 8])


class MatchedHistories(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record, cls.steps = study.run_with_traces("all", 0)

    def test_common_prefix_and_three_rules_agree_through_eight_feedback_items(self):
        branches = list(product(study.PROFILES, study.DIRECTIONS))
        tapes = self.record["tapes"]
        self.assertEqual([(r["profile"], r["direction"]) for r in tapes], branches)
        self.assertEqual(len({tuple(row["actions"][:7]) for row in tapes}), 1)
        start = self.record["start"]
        for n in (0, 1):
            prefixes = [row["actions"][:start] for row in tapes[n::2]]
            self.assertTrue(all(x == prefixes[0] for x in prefixes))
        for agent in ("recent", "frozen"):
            record = study.run(agent, 0)
            self.assertEqual(record["opening_sha256"], self.record["opening_sha256"])
            for a, b in zip(tapes, record["tapes"], strict=True):
                # The ninth revealed choice arrives on day 64.
                self.assertEqual(a["actions"][:63], b["actions"][:63])

    def test_daily_public_keys_and_delayed_feedback_are_exact(self):
        record = self.record
        opening = study.build(0)
        self.assertEqual(record["opening_sha256"], digest(opening))
        self.assertEqual(record["summary"]["days"], 365 * 8)
        self.assertEqual(record["summary"]["feedback"], 52 * 8)
        self.assertEqual(record["summary"]["invalid"], 0)
        for tape, path in zip(record["tapes"], self.steps, strict=True):
            self.assertEqual(tape["trace_sha256"], digest(path))
            self.assertEqual(tape["actions"], [s["selected"] for s in path])
            self.assertEqual(tape["counts"]["excess_120"], sum(s["excess_120"] for s in path))
            self.assertEqual(tape["counts"]["passed"], sum(s["passed"] for s in path))
            feedback = None
            for day, step in enumerate(path, 1):
                obs = step["observation"]
                self.assertEqual(obs, {**opening["events"][day - 1], "feedback": feedback})
                self.assertEqual(step["t"], day - opening["start"])
                self.assertTrue(step["valid"])
                weight = step["weight_numerator"]
                values = {}
                for item in obs["offers"]:
                    cost = costs("desk", obs["job"], item)
                    if cost is not None:
                        values[item["id"]] = 120 * cost[1] + weight * cost[0]
                best = min(values.values())
                winners = sorted(key for key, value in values.items() if value == best)
                self.assertEqual(step["optimal"], winners)
                self.assertEqual(step["excess_120"], values[step["selected"]] - best)
                self.assertEqual(step["passed"], step["selected"] in winners)
                feedback = None
                if day % 7 == 0:
                    feedback = {
                        "day": day,
                        "job": obs["job"],
                        "offers": obs["offers"],
                        "id": winners[0],
                    }
            self.assertEqual(path[-1]["observation"]["feedback"]["day"], 364)

    def test_external_sessions_are_fresh_closed_and_cannot_overwrite_inputs(self):
        closed = []

        class Corrupting:
            def __init__(self):
                self.calls = 0

            def act(self, obs):
                self.calls += 1
                day = obs["day"]
                invalid = next(
                    item for item in obs["offers"] if costs("desk", obs["job"], item) is None
                )
                if obs["feedback"]:
                    obs["feedback"]["offers"].clear()
                obs["offers"].clear()
                obs["job"].clear()
                return (invalid["id"], "unknown", ["p1"])[day % 3]

            def close(self):
                closed.append(self.calls)

        record, paths = study.run_with_traces("local:test", 1, create=Corrupting)
        self.assertEqual(closed, [365] * 8)
        self.assertEqual(record["summary"]["invalid"], 365 * 8)
        self.assertEqual(record["summary"]["passed"], 0)
        self.assertEqual(record["opening_sha256"], digest(study.build(1)))
        self.assertEqual(study.verify(record), record)
        for step in paths[0]:
            obs = step["observation"]
            self.assertEqual(step["selected"] is None, obs["day"] % 3 != 0)
            values = [
                step["weight_numerator"] * pair[0] + 120 * pair[1]
                for item in obs["offers"]
                if (pair := costs("desk", obs["job"], item)) is not None
            ]
            self.assertEqual(step["excess_120"], max(values) - min(values) + 120)

    def test_replay_is_independent_of_factories_and_agent_names(self):
        restored = json.loads(json.dumps(self.record))
        with patch.object(study, "Control", side_effect=AssertionError):
            self.assertEqual(study.verify(restored), self.record)
            self.assertEqual(study.trace(restored, 3), self.steps[3])
        for index in (-1, 8, False, 0.0):
            with self.assertRaises(ValueError):
                study.trace(restored, index)

    def test_changed_choices_relabeling_and_resigned_scores_are_refused(self):
        for field, bad in (("counts", {}), ("profile", "step"), ("trace_sha256", "bad")):
            record = deepcopy(self.record)
            record["tapes"][0][field] = bad
            record["sha256"] = digest({k: v for k, v in record.items() if k != "sha256"})
            with self.assertRaises(ValueError):
                study.verify(record)
        for action in (True, {}, "unknown", ["p2"], None):
            record = deepcopy(self.record)
            record["tapes"][0]["actions"][0] = action
            with self.assertRaises(ValueError):
                study.verify(record)
        record = deepcopy(self.record)
        record["tapes"].pop()
        with self.assertRaises(ValueError):
            study.verify(record)
        for bad in (None, {}, {"protocol": study.VERSION, "agent": "x", "seed": 0}):
            with self.assertRaises(ValueError):
                study.verify(bad)

    def test_context_leak_and_bad_settings_fail_closed(self):
        counter = iter(study.PROVIDERS)

        class Unmatched:
            def __init__(self):
                self.id = next(counter)

            def act(self, obs):
                return self.id

        with self.assertRaisesRegex(ValueError, "identical public histories"):
            study.run("unmatched", 2, create=Unmatched)
        for seed in (True, -1, 0.0, "0"):
            with self.assertRaises(ValueError):
                study.build(seed)
        with self.assertRaises(ValueError):
            study.run("module:untrusted", 0)
        with self.assertRaises(ValueError):
            study.run("bad", 0, create=1)


if __name__ == "__main__":
    unittest.main()
