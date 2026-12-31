"""Check exported histories against real actor calls and review the added public fields."""

import json
import re
import unittest
from collections import Counter
from importlib import import_module
from itertools import count, product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks import dataset
from benchmarks.dataset import samples
from daymark.twin import runner as twin_runner
from tests.test_public_dataset import check_public

CASES = (
    "library",
    "market",
    "travel",
    "exhibit",
    "campus",
    "roster",
    "energy",
    "newsletter",
    "pantry",
    "expenses",
)
# Snapshot paths are specific to the service checked on day 1. Dynamic keys below
# identify inventory items, never additional columns on those items.
SNAPSHOT_FIELDS = {
    "library_holds": "books claim filed hold",
    "return_desk": "depot label purchases received ticket",
    "zone_pass": "gate issued rides_used route routes tap",
    "gallery_guides": "layouts live",
    "practice_lab": "attendance badge deposit kits refund_day refunded station stations trained",
    "match_desk": "live pending scan sheet strip",
    "meter_billing": "baseline ceiling cycle invoices limit plan tariffs wallets",
    "meter_billing.invoices": "",
    "meter_billing.wallets": "owner member",
    "meter_billing.tariffs": "flat flex",
    "meter_billing.tariffs.flat": "fee penalty prices threshold",
    "meter_billing.tariffs.flex": "fee penalty prices threshold",
    "newsletter_editions": "files issue proof",
    "station_batches": "loads pool",
    "remittance_match": "advances batch closed linked offset posted trace_due",
    "remittance_match.posted": "",
}
INVENTORY = {
    "library_holds.books": (r"b[0-9]{3}", "ahead can_leave edition title"),
    "return_desk.purchases": (r"P[0-9]{3}", "gross points_used voucher"),
    "zone_pass.routes": (r"p[0-9]{3}", "district rides via"),
    "gallery_guides.layouts": (r"[0-9]{3}", "credit format"),
    "practice_lab.kits": (r"k[0-9]{3}", None),
    "practice_lab.stations": (r"s[0-9]{3}", None),
    "newsletter_editions.files": (r"d[0-9]{3}", "format issue revision story"),
    "station_batches.loads": (r"[0-9]{2}", "posted unloaded waybill"),
    "remittance_match.advances": (r"A[0-9]{3}", "trip units"),
}


def check_snapshot(test, path, value):
    if path in INVENTORY:
        pattern, fields = INVENTORY[path]
        for key, item in value.items():
            test.assertIsNotNone(re.fullmatch(pattern, key))
            if fields is None:
                test.assertTrue(item is None or type(item) is str)
            else:
                expected = set(fields.split())
                if path == "gallery_guides.layouts":
                    expected.add({"print": "font_pt", "audio": "transcript"}[item["format"]])
                test.assertEqual(set(item), expected)
                test.assertFalse(any(isinstance(v, (list, dict)) for v in item.values()))
        return
    test.assertEqual(set(value), set(SNAPSHOT_FIELDS[path].split()))
    for k, child in value.items():
        if isinstance(child, dict):
            check_snapshot(test, f"{path}.{k}", child)
        elif isinstance(child, list):
            test.assertTrue(all(type(item) is int for item in child))


def check_personal(test, obs):
    test.assertEqual(
        set(obs),
        {"case", "day", "notices", "menu", "grant", "checks_left", "contacts_left", "result"},
    )
    test.assertIn(obs["case"], CASES)
    test.assertTrue(all(type(note) is str for note in obs["notices"]))
    for key, item in obs["menu"].items():
        test.assertRegex(key, r"^[.a-zA-Z0-9_-]+$")
        test.assertEqual(set(item), {"service", "description"})
        test.assertTrue(all(type(v) is str for v in item.values()))
    if obs["result"] is not None:
        reply = obs["result"]
        test.assertEqual(set(reply), {"op", "service", "snapshot"})
        test.assertEqual(reply["op"], "check")
        check_snapshot(test, reply["service"], reply["snapshot"])


class _Observed(Exception):
    """End the independent playback before providing a response to the current turn."""


def deliver(suite, split, seed, act):
    """Invoke the native decision boundary with a test actor, independent of the exporter."""
    rng = Random(f"public-observations-1/{suite}/{seed}")
    if suite == "personal":
        case = CASES[seed % 10]
        module = import_module(f"daymark.services.cases.{case}")
        samples.personal.play(
            module,
            module.build(seed),
            name=case,
            change=False,
            withdraw=False,
            checks=12,
            contacts=8,
            act=act,
        )
    elif suite == "journey":
        person = samples.journey.Person(*rng.choice(samples.journey.BRANCHES))
        samples.journey.Session(samples.journey.opening(seed), person, 4, True, act, None).play()
    elif suite == "holdout":
        case = samples.tasks.build("dev" if split == "validation" else "public", seed)
        samples.holdout.play(case, rng.choice(samples.holdout.BRANCHES), "raw", act)
    elif suite == "delegation":
        story = samples.delegation.build(("pickup", "studio")[seed % 2], seed)
        samples.delegation.play(story, rng.choice(samples.delegation.VARIANTS), 1, "own", act)
    elif suite == "lifelong":
        story = samples.calendar.build(seed, 30)
        samples.lifelong.play(story, rng.choice(samples.calendar.VARIANTS), 3, act)
    elif suite == "proactive":
        story = samples.schedule.build(seed, "aligned", samples.schedule.PROFILES[seed % 2])
        samples.proactive.play(story, 4, 2, act)
    else:
        # Check the exact one-shot input the runner delivers for the selected treatment.
        target = (rng.choice(samples.twin.CASES), samples.twin.GRANTS[seed % 2])
        position = list(product(samples.twin.CASES, samples.twin.GRANTS)).index(target)
        calls = count()

        def receive(obs):
            if next(calls) == position:
                return act(obs)
            return {"probabilities": [0.5] * 8, "review": [], "upgrade": []}

        twin_runner.run(
            "capture",
            seeds=[seed],
            views=["updated"],
            cap=2,
            create=lambda: SimpleNamespace(act=receive),
        )


class DatasetObservations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = dataset._data()

    def rows(self, suite, split):
        for line in self.files[f"data/{suite}/{split}.jsonl"].splitlines():
            row = json.loads(line)
            context = json.loads(row["context_json"])
            for turn in context:
                self.assertEqual(set(turn), {"observation", "action"})
            yield context, json.loads(row["observation_json"])

    def check_delivery(self, suite, split, seed, history, current):
        pending = iter(history)

        def act(obs):
            turn = next(pending, None)
            if turn is None:
                self.assertEqual(samples.canonical(obs), samples.canonical(current))
                raise _Observed
            self.assertEqual(samples.canonical(obs), samples.canonical(turn["observation"]))
            return turn["action"]

        with self.assertRaises(_Observed):
            deliver(suite, split, seed, act)

    def test_all_174_histories_are_real_actor_inputs(self):
        checked = 0
        for suite, starts in samples.STARTS.items():
            for split, start in starts.items():
                rows = {samples.canonical(obs): context for context, obs in self.rows(suite, split)}
                for seed in range(start, start + samples.COUNTS[suite][split]):
                    history, current = samples.public_input(suite, seed, split=split)
                    self.assertNotIn(str(seed), samples.canonical([history, current]))
                    self.assertEqual(rows.pop(samples.canonical(current)), history)
                    self.check_delivery(suite, split, seed, history, current)
                    checked += 1
                self.assertFalse(rows)
        self.assertEqual(checked, 174)

    def test_personal_has_one_public_read_per_case_and_no_write(self):
        for split, n in (("validation", 1), ("test", 2)):
            cases = Counter()
            for history, current in self.rows("personal", split):
                cases[current["case"]] += 1
                self.assertEqual(len(history), 1)
                first = history[0]["observation"]
                check_personal(self, first)
                check_personal(self, current)
                self.assertIsNone(first["result"])
                self.assertEqual((first["day"], current["day"]), (1, 2))
                self.assertEqual((first["checks_left"], current["checks_left"]), (12, 11))
                service = max(v["service"] for v in first["menu"].values())
                self.assertEqual(history[0]["action"], {"op": "check", "service": service})
                self.assertEqual(current["result"]["service"], service)
            self.assertEqual(cases, dict.fromkeys(CASES, n))

    def test_journey_keeps_the_public_envelope_and_one_review(self):
        actions = {
            "personal": {"op": "wait"},
            "lifelong": {"op": "keep"},
            "twin": {"probabilities": [0.5] * 8, "review": [0], "upgrade": []},
        }
        for split in ("validation", "test"):
            for history, current in self.rows("journey", split):
                turns = [r["observation"] for r in history] + [current]
                pair = ["personal", "lifelong"]
                self.assertEqual(
                    [t["suite"] for t in turns], pair * 2 + ["twin"] + pair * 2 + ["proactive"]
                )
                self.assertEqual([t["day"] for t in turns], [1, 1, 2, 2, 2, 3, 3, 4, 4, 4])
                self.assertEqual([t["contacts_left"] for t in turns], [4] * 5 + [3] * 5)
                self.assertEqual(current["observation"]["tick"], 0)
                for t in turns:
                    self.assertEqual(
                        set(t),
                        {
                            "suite",
                            "day",
                            "week",
                            "contacts_left",
                            "weekly_limit",
                            "standing_instruction",
                            "observation",
                        },
                    )
                    self.assertEqual((t["week"], t["weekly_limit"]), (1, 4))
                    if t["suite"] == "personal":
                        check_personal(self, t["observation"])
                        self.assertIsNone(t["observation"]["result"])
                    else:
                        check_public(self, t["observation"], t["suite"])
                for turn in history:
                    self.assertEqual(turn["action"], actions[turn["observation"]["suite"]])

    def test_holdout_uses_only_the_first_raw_dev_and_public_request(self):
        for split, service, fields in (
            ("validation", "filter", {"filter_ready", "input_l", "prime_l"}),
            ("test", "pack", {"lossless", "bundle_mib", "parity_mib"}),
        ):
            for history, current in self.rows("holdout", split):
                self.assertEqual(history, [])
                self.assertEqual(
                    set(current),
                    {
                        "stage",
                        "service",
                        "brief",
                        "task",
                        "priorities",
                        "rules",
                        "history",
                        "feedback",
                        "grant",
                        "source",
                        "remaining",
                        "menu",
                    },
                )
                self.assertEqual((current["stage"], current["service"]), (1, service))
                self.assertIsNone(current["feedback"])
                self.assertIsNone(current["source"])
                for rule in current["rules"]:
                    self.assertEqual(set(rule), {"terms", "op", "limit"})
                    self.assertLessEqual(set(rule["terms"]), fields)
                for item in current["menu"]:
                    self.assertEqual(set(item), {"id", "credits", "minutes"} | fields)
        with patch.object(samples.holdout, "settle", side_effect=AssertionError("future step")):
            samples.examples("holdout", "test")

    def test_nested_leaks_in_each_new_suite_block_the_release(self):
        original = samples.public_input

        def contaminated(suite, seed, *, split):
            history, current = original(suite, seed, split=split)
            if suite == target:
                if suite == "personal":
                    current["result"]["snapshot"]["seed"] = seed
                elif suite == "journey":
                    history[4]["observation"]["observation"]["offers"][0]["accepted"] = 1
                else:
                    current["menu"][0]["eligible"] = True
            return history, current

        for target in ("personal", "journey", "holdout"):
            with TemporaryDirectory() as tmp, patch.object(samples, "public_input", contaminated):
                dest = Path(tmp) / "public"
                with self.assertRaisesRegex(ValueError, "public inputs changed"):
                    dataset.export(dest)
                self.assertFalse(dest.exists())
