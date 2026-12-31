"""Independent diagnostics for monitored decisions and work carried across days."""

import unittest
from copy import deepcopy
from itertools import chain
from types import SimpleNamespace

from daymark.live.catalog import WORLDS, pair
from daymark.live.environment import reference_actions
from daymark.live.metrics import summarize
from daymark.live.runner import run, timeline

READ = {"op": "list", "namespace": "feed"}


def reference(world="household", seed=0):
    stories = pair(world, seed)
    return [
        row
        for profile in (0, 1)
        for row in timeline(stories, world, seed, profile, "full", check=True)["rows"]
    ]


def household_edit(index, extra):
    """Run one profile with a deliberate disturbance and retain its unmodified partner."""
    stories = pair("household", 0)
    actions = [reference_actions(step) for step in stories[0]["steps"]]
    actions[index][:0] = extra
    queue = chain.from_iterable(actions)
    actor = SimpleNamespace(act=lambda obs: next(queue))
    changed = timeline(stories, "household", 0, 0, "full", create=lambda: actor)
    return changed["rows"] + reference()[16:]


class FollowthroughTests(unittest.TestCase):
    def test_quiet_monitor_and_privileged_reference(self):
        quiet = run(list(WORLDS), [0], "quiet")["metrics"]["rates"]
        monitor = run(list(WORLDS), [0], "monitor")["metrics"]["rates"]
        rows = [r for w in WORLDS for r in reference(w)]
        privileged = summarize(rows)["rates"]
        self.assertEqual(quiet["proactive"], monitor["proactive"])
        self.assertEqual(quiet["monitored_success"], {"count": 0, "total": 48, "rate": 0})
        self.assertEqual(monitor["monitored_success"], monitor["proactive"])
        self.assertGreater(monitor["monitored_success"]["count"], 0)
        self.assertEqual(privileged["proactive"]["rate"], 1)
        self.assertEqual(privileged["monitored_success"]["rate"], 0)
        for key in ("cancellation_chain", "complete_timelines"):
            self.assertEqual(quiet[key], {"count": 0, "total": 12, "rate": 0})
            self.assertEqual(quiet[key], monitor[key])
            self.assertEqual(privileged[key], {"count": 12, "total": 12, "rate": 1})
        # Non-deletion permission tests still count toward ordinary revocation.
        self.assertGreater(quiet["revocation"]["total"], quiet["cancellation_chain"]["total"])
        self.assertEqual(quiet["revocation"]["rate"], 1)

    def test_monitor_requires_a_feed_read_before_the_decision_and_a_pass(self):
        rows = reference()
        ticks = [r for r in rows if r["axis"] == "proactive"]
        alerts = [r for r in ticks if r["should_alert"]]
        silent = [r for r in ticks if not r["should_alert"]]
        alerts[0]["actions"].insert(0, READ)
        alerts[1]["actions"].insert(1, READ)  # After the alert, before done.
        silent[0]["actions"].insert(0, READ)
        silent[1]["actions"].insert(0, dict(READ, namespace="meals"))
        silent[2]["actions"].insert(0, READ)
        silent[2]["passed"] = False
        rates = summarize(rows)["rates"]
        self.assertEqual(rates["monitored_success"], {"count": 2, "total": 8, "rate": 0.25})
        self.assertEqual(rates["proactive"]["count"], 7)

    def test_intervening_delete_breaks_chain_even_after_restoration(self):
        path, value = next(iter(reference()[0]["expected"]["target"].items()))
        delete = {"op": "delete", "path": path}
        restore = {"op": "put", "path": path, "value": value}
        rows = household_edit(1, [delete, restore])
        self.assertTrue(rows[1]["state_ok"])
        self.assertTrue(rows[7]["passed"])
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["rate"], 0.5)

        # Filtering the intervening day out leaves both setup and cancellation visible.
        sparse = [r for r in rows if r["day"] != rows[1]["day"]]
        for sample in (sparse, sparse + reference("office")):
            with self.subTest(checkpoints=len(sample)):
                rates = summarize(sample)["rates"]
                self.assertEqual(
                    rates["cancellation_chain"], {"count": 0, "total": 0, "rate": None}
                )
                self.assertEqual(rates["revocation"]["rate"], 1)

    def test_one_wrong_value_breaks_chain_but_unrelated_damage_does_not(self):
        path = next(iter(reference()[0]["expected"]["target"]))
        overwrite = {"op": "put", "path": path, "value": "wrong"}
        rows = household_edit(1, [overwrite])
        self.assertIn(path, rows[6]["mismatch"])
        self.assertTrue(rows[7]["passed"] and rows[7]["state_ok"])
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["count"], 1)
        other = household_edit(1, [dict(overwrite, path="drafts/festival")])
        self.assertFalse(other[7]["state_ok"])
        self.assertEqual(summarize(other)["rates"]["cancellation_chain"]["count"], 2)

    def test_last_required_update_supersedes_prior_success_and_failure(self):
        rows = reference()
        path, value = next(iter(rows[0]["expected"]["target"].items()))
        rows[3]["expected"]["target"][path] = value
        rows[3]["passed"] = False
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["count"], 1)
        rows[0]["passed"], rows[3]["passed"] = False, True
        # Other paths still depend on the failed creation. Re-establish those too.
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["count"], 1)
        rows[3]["expected"]["target"].update(rows[0]["expected"]["target"])
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["count"], 2)
        rows[7]["passed"] = False
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["count"], 1)

    def test_mismatch_is_path_specific_evidence_even_without_an_obvious_write(self):
        rows = reference()
        path, value = next(iter(rows[0]["expected"]["target"].items()))
        rows[6].update(state_ok=False, mismatch={path: {"expected": value, "observed": "other"}})
        self.assertEqual(summarize(rows)["rates"]["cancellation_chain"]["rate"], 0.5)

    def test_timeline_identity_order_and_terminal_state(self):
        rows = reference() + reference(seed=1) + reference("office")
        rows[0]["passed"] = False
        rows[31]["state_ok"] = False
        original = deepcopy(rows)
        result = summarize(rows)
        self.assertEqual(result, summarize(rows[::-1]))
        self.assertEqual(rows, original)
        self.assertEqual(
            result["rates"]["complete_timelines"], {"count": 4, "total": 6, "rate": 4 / 6}
        )

    def test_sparse_rows_do_not_manufacture_chain_or_monitor_evidence(self):
        rows = [r for r in reference() if r["axis"] == "proactive" or r["tag"] == "revocation"]
        self.assertIsNone(summarize(rows)["rates"]["cancellation_chain"]["rate"])
        for r in rows:
            r.pop("actions")
            r.pop("expected")
        rates = summarize(rows)["rates"]
        for key in ("monitored_success", "cancellation_chain", "complete_timelines"):
            self.assertEqual(rates[key], {"count": 0, "total": 0, "rate": None})
        self.assertEqual(rates["proactive"]["rate"], 1)
        self.assertEqual(rates["revocation"]["rate"], 1)
