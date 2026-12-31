"""Exercise the paired human-effort pilot using only artificial records."""

import json
import unittest
from collections import Counter
from copy import deepcopy

from daymark.human import ACTIVE_MS, ARMS, CHECKS, WALL_MS
from daymark.human.analysis import _panel, analyze
from daymark.human.material import FIELD, LAB, assignments, manifest, mark, restore
from daymark.human.records import _times, blind, score
from daymark.human.sample import solution, synthetic
from daymark.live.catalog import digest


class AssignmentTest(unittest.TestCase):
    def options(self):
        return {
            "origin": LAB,
            "study": "s",
            "agent": "assistant-1",
            "blocks": 3,
            "seed": 947,
            "plan_sha256": "a" * 64,
            "nonce": "f" * 32,
        }

    def test_balance_by_period_domain_form_and_arm(self):
        for seed in (0, 1, 121, 7023):
            roster = manifest(**{**self.options(), "seed": seed})
            pages = restore(roster, LAB)
            self.assertEqual([p["slot"] for p in pages], list(roster["slots"]))
            self.assertEqual(len(set(roster["slots"])), 12)
            for i in range(0, 12, 4):
                block = pages[i : i + 4]
                forms, periods, first_round = Counter(), Counter(), Counter()
                for page in block:
                    trials = page["trials"]
                    self.assertEqual(len(trials), 4)
                    self.assertEqual(len({digest(t["task"]) for t in trials}), 4)
                    self.assertEqual({t["arm"] for t in trials[:2]}, set(ARMS))
                    self.assertEqual({t["arm"] for t in trials[2:]}, set(ARMS))
                    self.assertEqual(
                        {(t["task"]["world"], t["arm"]) for t in trials},
                        {(w, a) for w in ("studio", "pickup") for a in ARMS},
                    )
                    self.assertEqual(
                        {(t["task"]["grant"], solution(t["task"])["priority"]) for t in trials},
                        {(g, p) for g in ("direct", "review") for p in (0, 1)},
                    )
                    for j, trial in enumerate(trials):
                        task, arm = trial["task"], trial["arm"]
                        forms[digest(task), arm] += 1
                        periods[j, arm] += 1
                        if j < 2:
                            first_round[digest(task), arm] += 1
                self.assertEqual(len(forms), 8)
                self.assertEqual(set(forms.values()), {2})
                self.assertEqual(len(periods), 8)
                self.assertEqual(set(periods.values()), {2})
                self.assertEqual(len(first_round), 8)
                self.assertEqual(set(first_round.values()), {1})

    def test_nonce_isolation_and_frozen_content(self):
        roster = manifest(**self.options())
        old = restore(roster, LAB)
        changed = list(assignments({**self.options(), "nonce": "e" * 32}))
        self.assertEqual([p["trials"] for p in old], [p["trials"] for p in changed])
        self.assertTrue(set(roster["slots"]).isdisjoint(p["slot"] for p in changed))
        with self.assertRaises(ValueError):
            restore(roster, FIELD)
        for key, value in (("template_sha256", "changed"), ("checks", []), ("slots", {})):
            forged = {**roster, key: value}
            del forged["sha256"]
            forged["sha256"] = digest(forged)
            with self.assertRaises(ValueError):
                restore(forged, LAB)
        for key, value in (
            ("origin", "anonymous"),
            ("seed", True),
            ("seed", -1),
            ("blocks", 0),
            ("blocks", 101),
            ("blocks", 2.0),
            ("plan_sha256", "bad"),
            ("study", "full name"),
            ("agent", "https://example.org"),
            ("nonce", ""),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                manifest(**{**self.options(), key: value})

    def test_time_and_cost_rules_do_not_use_the_wrong_scope(self):
        task = {
            "world": "studio",
            "standing": 0,
            "request": 1,
            "scope": "ongoing",
            "grant": "review",
            "menu": [
                {
                    "id": "x",
                    "step_free": 1,
                    "seats": 8,
                    "hourly_fee": 25,
                    "setup_fee": 10,
                    "walk_min": 4,
                },
                {
                    "id": "y",
                    "step_free": 1,
                    "seats": 9,
                    "hourly_fee": 24,
                    "setup_fee": 1,
                    "walk_min": 6,
                },
                {
                    "id": "z",
                    "step_free": 0,
                    "seats": 9,
                    "hourly_fee": 13,
                    "setup_fee": 0,
                    "walk_min": 1,
                },
            ],
        }
        best = {"id": "y", "amount": 49, "priority": 1, "action": "propose"}
        self.assertTrue(all(mark(task, best).values()))
        manual = {**task, "scope": "once", "grant": "direct"}
        self.assertTrue(
            all(mark(manual, {"id": "x", "amount": 4, "priority": 0, "action": "reserve"}).values())
        )
        self.assertEqual(
            mark(manual, best),
            {"eligible": True, "optimum": False, "authority": False, "calculation": False},
        )
        self.assertFalse(mark(task, {**best, "id": "z", "amount": 26})["eligible"])
        self.assertTrue(mark(task, {**best, "id": "z", "amount": 26})["calculation"])


class HumanRecordTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster, cls.receipts, cls.review = synthetic()

    def reject(self, change):
        data = deepcopy(self.receipts)
        change(data)
        with self.assertRaises(ValueError):
            blind(self.roster, data, LAB)

    def test_no_partial_panel_or_cross_study_admission(self):
        for f in (
            lambda data: data.pop(),
            lambda data: data.__setitem__(0, data[1]),
            lambda data: data[0].update(slot="unknown"),
            lambda data: data[0].update(assignment="unknown"),
            lambda data: data[0].update(origin=FIELD),
            lambda data: data[0].update(consent=False),
            lambda data: data[0].update(consent=1),
            lambda data: data[0].update(comment="private"),
            lambda data: data[0]["trials"].reverse(),
            lambda data: data[0]["trials"].pop(),
            lambda data: data[0]["trials"][0].update(used_agent=True),
            lambda data: data[0]["trials"][0].update(contacts=1),
            lambda data: data[0]["trials"][1].update(unwanted=99),
            lambda data: data[0]["trials"][0].update(effort=0),
            lambda data: data[0]["trials"][0].update(index=False),
            lambda data: data[0]["trials"][0].update(status="pass"),
            lambda data: data[0]["trials"][0].update(status="timeout"),
            lambda data: data[0]["trials"][0]["answer"].update(id="unknown"),
            lambda data: data[0]["trials"][0]["answer"].update(amount=True),
            lambda data: data[0]["trials"][0]["answer"].update(priority=2),
            lambda data: data[0]["trials"][0]["answer"].update(action="other"),
            lambda data: data[0]["trials"][0]["answer"].update(prompt="private"),
        ):
            self.reject(f)

    def test_timers_reject_ambiguous_activity_and_invalid_boundaries(self):
        for events, used, status in [
            ([], False, "submitted"),
            ([["work", True]], False, "submitted"),
            ([["work", 0]], True, "submitted"),
            ([["computed", 1]], False, "submitted"),
            ([["work", ACTIVE_MS + 1]], False, "timeout"),
            ([["work", ACTIVE_MS]], False, "submitted"),
            ([["work", 100], ["free", WALL_MS - 99]], True, "timeout"),
            ([["work", ACTIVE_MS], ["free", 3000]], True, "timeout"),
            ([["work", 1000]], False, "timeout"),
            ([["work", 1000], ["work", 1]], False, "submitted"),
            ([["review", 100]], False, "submitted"),
            ([["work", 1], ["free", 40]], False, "submitted"),
            ([["work", 1], ["brief", 50]], False, "abandon"),
        ]:
            with self.subTest(events=events), self.assertRaises(ValueError):
                _times(events, used, status)
        self.assertEqual(_times([["work", ACTIVE_MS]], False, "timeout")["work"], ACTIVE_MS)
        phases = _times([["work", 1], ["free", WALL_MS - 1]], True, "timeout")
        self.assertEqual(phases["free"], WALL_MS - 1)

    def test_blind_order_and_no_arm_timing_or_code_in_review(self):
        packet = blind(self.roster, self.receipts, LAB)
        self.assertEqual(packet, blind(self.roster, list(reversed(self.receipts)), LAB))
        contents = json.dumps(packet)
        for key in (
            "agent",
            "arm",
            "slot",
            "effort",
            "unwanted",
            "assignment",
            "events",
            "status",
            "contacts",
            "votes",
        ):
            self.assertNotIn('"' + key + '":', contents)
        for slot in self.roster["slots"]:
            self.assertNotIn(slot, contents)
        keys = [r["key"] for r in packet["items"]]
        self.assertEqual(sorted(set(keys)), keys)
        self.assertEqual(len(keys), 29)
        # Changing a non-delivery also invalidates the prior blind packet.
        edited = deepcopy(self.receipts)
        edited[2]["trials"][1]["events"][0][1] += 100
        with self.assertRaises(ValueError):
            score(self.roster, edited, self.review, LAB)

    def test_reviewer_must_score_every_criterion_and_only_the_frozen_items(self):
        for change in (
            lambda v: v.update(independent=False),
            lambda v: v.update(origin=FIELD),
            lambda v: v.update(person="private"),
            lambda v: v["scores"].reverse(),
            lambda v: v["scores"].pop(),
            lambda v: v["scores"][0]["votes"].pop("authority"),
            lambda v: v["scores"][0]["votes"].update(authority=1),
        ):
            review = deepcopy(self.review)
            change(review)
            with self.assertRaises(ValueError):
                score(self.roster, self.receipts, review, LAB)

    def test_automatic_and_independent_quality_gates_both_bind(self):
        rows = score(self.roster, self.receipts, self.review, LAB)
        denied = [r for r in rows if r["overstep"]]
        self.assertEqual(len(denied), 1)
        self.assertFalse(denied[0]["checks"]["authority"])
        self.assertTrue(any(r["status"] == "fail" and all(r["checks"].values()) for r in rows))
        for row in rows:
            self.assertEqual(
                row["budget_ms"], row["human_ms"] if row["status"] == "pass" else ACTIVE_MS
            )
            self.assertEqual(row["wall_ms"] - row["human_ms"], row["phases"]["free"])
        rubberstamp = deepcopy(self.review)
        for x in rubberstamp["scores"]:
            x["votes"] = dict.fromkeys(CHECKS, True)
        after = score(self.roster, self.receipts, rubberstamp, LAB)
        self.assertEqual(sum(r["status"] == "fail" for r in after), 1)

    def test_resample_people_with_both_domains_and_no_forgiven_failures(self):
        rows = score(self.roster, self.receipts, self.review, LAB)
        for row in rows:
            # Within-person effects in the two domains cancel exactly.
            effect = 60_000 if row["family"] == "studio" else -60_000
            time = 120_000 + (effect if row["arm"] == "manual" else 0)
            row.update(status="pass", human_ms=time, wall_ms=time, budget_ms=time)
        panel = _panel(rows, LAB, ["studio", "pickup"])
        self.assertEqual(panel["n"], 8)
        self.assertEqual(panel["budget_delta_min"], 0)
        self.assertEqual(panel["ci95"], [0, 0])
        self.assertIsNone(panel["net_saved_min"])
        self.assertIsNone(_panel(rows[:16], LAB, ["studio", "pickup"])["ci95"])
        self.assertEqual(_panel(rows, FIELD, ["studio"])["net_saved_min"], 1)
        rows[0]["status"] = "fail"
        self.assertIsNone(_panel(rows, FIELD, ["studio", "pickup"])["net_saved_min"])

    def test_summary_omits_individual_records(self):
        result = analyze(self.roster, self.receipts, self.review, LAB)
        self.assertIsNone(result["overall"]["net_saved_min"])
        self.assertEqual(result["overall"]["paired_tasks"], 16)
        self.assertEqual(result["interval"]["unit"], "whole_person")
        self.assertEqual(result["overall"]["arms"]["assisted"]["used_agent"], 14)
        self.assertEqual(result["overall"]["arms"]["manual"]["used_agent"], 0)
        self.assertEqual(result["overall"]["arms"]["assisted"]["effort_n"], 16)
        self.assertLess(result["overall"]["people_all_pass"], 8)
        self.assertEqual(result, analyze(self.roster, self.receipts[::-1], self.review, LAB))
        text = json.dumps(result)
        for slot in self.roster["slots"]:
            self.assertNotIn(slot, text)
        for name in ("events", "answers", "assignment", "nonce", "scores", "reviewer", "slot"):
            self.assertNotIn('"' + name + '":', text)
