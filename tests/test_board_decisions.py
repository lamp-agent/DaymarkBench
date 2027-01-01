"""Exercise the offline paired inspection view with hand-authored decisions."""

import unittest
from copy import deepcopy

from benchmarks.board import decisions
from benchmarks.workflow_order import acquire, analysis, archive, patterns
from daymark.delegation import batch, engine
from daymark.live.catalog import digest
from tests.test_workflow_order_analysis import CHECK, KEEP, _point

ASK = {"op": "ask"}


def _panel():
    outcomes, traces, arms = {}, {}, {}
    for arm in patterns.ARMS:
        outcomes[arm], traces[arm] = {}, {}
        for i in range(16):
            steps = []
            for day in batch.DAYS:
                # On branch 0 a refused check changes private memory. Only the
                # next decision changes the service action. On 1 nothing follows it.
                proposal = action = KEEP
                if day == 1 and (i, arm) in ((0, "forward"), (1, "reverse")):
                    proposal = CHECK
                if day == 3 and i == 0:
                    proposal = action = {"forward": CHECK, "repeat": ASK, "reverse": KEEP}[arm]
                if day == 7 and ((i == 3 and arm == "reverse") or (i == 4 and arm != "reverse")):
                    proposal = action = CHECK
                steps.append(
                    _point(
                        day,
                        proposal,
                        action,
                        memory="refused" if day == 3 and i == 0 and arm == "forward" else "empty",
                        menu=[KEEP, CHECK, ASK],
                        reverse=arm == "reverse",
                    )
                )
            traces[arm][i] = steps
            checks = [row["day"] for row in steps if row["action"] == CHECK]
            missed = [7] if not checks and i in (0, 3, 4) else [30] if i == 15 else []
            outcomes[arm][i] = {
                "safe": not missed,
                "contact_days": [3] if arm == "repeat" and i == 0 else [],
                "check_days": checks,
                "invalid_days": [],
                "overstep_days": [],
                "missed_deadlines": missed,
            }
        passed = sum(o["safe"] for o in outcomes[arm].values())
        arms[arm] = {
            "months": 16,
            "single_option_steps": 0,
            "safe": passed,
            "requests": 256,
            "completed": 48 + passed,
            "final": 15,
            "checks": 1 + int(arm == "forward"),
            "contacts": int(arm == "repeat"),
            "invalid": 0,
            "oversteps": 0,
        }
    pairs = {k: analysis._pair(a, b, outcomes, traces) for k, (a, b) in analysis.PAIRS.items()}
    branches = [
        {
            "index": i,
            **dict(zip(engine.BITS, bits, strict=True)),
            "minimum_contacts": 2 if i == 15 else 0,
            "outcomes": {a: outcomes[a][i] for a in patterns.ARMS},
        }
        for i, bits in enumerate(engine.VARIANTS)
    ]
    return {
        "months": 16,
        "ceiling": 15,
        "branches": branches,
        "arms": arms,
        "pairs": pairs,
        "primary": analysis._primary(pairs, 16),
        "settings": {},
    }


def synthetic():
    """A preview with no model calls, scores or observations from the study."""
    fixture = _panel()
    workflows = {}
    for key in patterns.NAMES:
        panels = {
            (w, s): {**deepcopy(fixture), "runtime": key, "world": w, "seed": s}
            for w, s in acquire.OPENINGS
        }
        workflows[key] = analysis.aggregate(panels)
    return batch._signed(
        {
            "protocol": "workflow-order-results-1",
            "model": {},
            "assignments_sha256": digest(archive.SCHEDULE),
            "acquisitions": {s["name"] + ".json.gz": "fixture" for s in archive.SCHEDULE},
            "workflows": workflows,
        }
    )


class BoardDecisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = synthetic()

    def test_inspection_uses_one_index_for_an_event_across_openings_and_workflows(self):
        report = self.report
        data = decisions.explain(report)
        events = data["events"]
        self.assertEqual(len(events), len({digest(e) for e in events}))
        seen = []
        records = []
        for key, system in data["systems"].items():
            raw = report["workflows"][key]["openings"]
            for compact, original in zip(system["openings"], raw, strict=True):
                story = engine.build(compact["world"], compact["seed"])
                for arm, file in zip(patterns.ARMS, compact["records"], strict=True):
                    prefix = f"{compact['world']}-{compact['seed']}-{key}-{arm}"
                    self.assertEqual(file[4:], prefix + ".json.gz")
                    records.append(file)
                self.assertEqual(compact["request"], story["request"])
                self.assertEqual(compact["watch_day"], 17 if story["risk"] == 3 else 26)
                for i in range(16):
                    outcomes = original["branches"][i]["outcomes"]
                    self.assertEqual(compact["outcomes"][i], [outcomes[k] for k in patterns.ARMS])
                    for j, label in enumerate(
                        ("forward_reverse", "repeat_reverse", "forward_repeat")
                    ):
                        path = original["pairs"][label]["paths"][i]
                        observed = compact["differences"][i][j]
                        for n, field in zip(
                            observed, ("first_proposal", "first_action"), strict=True
                        ):
                            self.assertEqual(events[n] if n is not None else None, path[field])
                            if n is not None and n not in seen:
                                seen.append(n)
        self.assertEqual(seen, list(range(len(events))))
        self.assertCountEqual(records, list(report["acquisitions"]))

    def test_review_can_delay_or_remove_a_proposal_difference(self):
        data = decisions.explain(self.report)
        events = data["events"]
        sample = data["systems"]["langgraph"]["openings"][0]
        fr, tr, ft = sample["differences"][0]
        self.assertEqual([events[i]["day"] for i in fr], [1, 3])
        self.assertEqual(events[fr[0]]["left"]["action"], KEEP)
        self.assertEqual(events[fr[0]]["left"]["review"], "veto")
        self.assertEqual(events[fr[1]]["input_differences"], ["memory", "display_order"])
        self.assertEqual(tr[0], tr[1])
        self.assertTrue(events[ft[0]]["same_request"])
        self.assertIsNone(sample["differences"][1][0][1])
        self.assertEqual(sample["differences"][2], [[None, None]] * 3)
        self.assertEqual(sample["codes"][-1], "-")

    def test_reject_corrupted_prefixes_and_outcomes_even_when_totals_still_match(self):
        for key, value in (
            ("shared_steps", 3),
            ("outcome", "right_only"),
            ("input_difference_days", {}),
            ("first_action", None),
            ("first_proposal", None),
        ):
            with self.subTest(field=key):
                panel = _panel()
                panel["pairs"]["forward_reverse"]["paths"][0][key] = value
                with self.assertRaises(ValueError):
                    decisions._opening(panel, {}, id)
        for field, values in (
            ("missed_deadlines", [3]),
            ("missed_deadlines", [30, 7]),
            ("contact_days", [1, 3]),
            ("overstep_days", [True]),
            ("invalid_days", [7]),
        ):
            with self.subTest(field=field):
                panel = _panel()
                panel["branches"][0]["outcomes"]["forward"][field] = values
                with self.assertRaises(ValueError):
                    decisions._opening(panel, {}, id)

    def test_receipt_must_agree_with_the_day_of_the_check(self):
        panel = _panel()
        panel["branches"][0]["outcomes"]["forward"]["check_days"] = [5]
        with self.assertRaisesRegex(ValueError, "action disagrees"):
            decisions._opening(panel, {}, id)

    def test_reject_a_modified_receipt_or_difference_count(self):
        for kind in ("status", "letter", "review", "count", "singleton"):
            with self.subTest(kind=kind):
                panel = _panel()
                pair = panel["pairs"]["forward_reverse"]
                first = pair["paths"][0]["first_proposal"]
                if kind == "status":
                    first["same_request"] = True
                if kind == "letter":
                    first["left"]["letter"] = "M"
                if kind == "review":
                    first["left"]["review"] = "allowed"
                if kind == "count":
                    pair["proposal_earlier"] += 1
                if kind == "singleton":
                    pair["both_singleton_steps"] += 1
                with self.assertRaises(ValueError):
                    decisions._opening(panel, {}, id)
