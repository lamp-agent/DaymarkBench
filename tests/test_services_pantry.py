"""Station stock, commitments, actual handouts and matching public histories."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services.cases import pantry

BATCHES, PLEDGES, PICKUPS = pantry.SERVICES


class Station(unittest.TestCase):
    def setUp(self):
        self.state = pantry.build(0)
        pantry.advance(self.state, 1, False)

    def post(self, start, *keys):
        for day, key in enumerate(keys, start):
            before = deepcopy(self.state)
            target = pantry.menu(before)[key]["service"]
            receipt = pantry.apply(self.state, day, key)
            self.assertTrue(receipt["ok"], (day, key, receipt))
            self.assertEqual([k for k in before if before[k] != self.state[k]], [target])

    def refuse(self, day, *keys):
        for key in keys:
            before = deepcopy(self.state)
            receipt = pantry.apply(self.state, day, key)
            self.assertFalse(receipt["ok"], key)
            self.assertTrue(receipt["note"])
            self.assertEqual(before, self.state)

    def passed(self, day):
        before = deepcopy(self.state)
        result = pantry.assess(self.state, day)
        self.assertEqual(result["goals"], dict.fromkeys(pantry.SERVICES, True))
        self.assertEqual(result["side_effects"], [])
        self.assertEqual(self.state, before)

    def first(self):
        self.post(1, "post.1", "start.Birch", "pool.2", "next.Birch", "issue.3")
        self.passed(10)

    def final_visit(self):
        self.first()
        pantry.advance(self.state, 11, False)
        self.post(11, "post.1", "pool.2", "next.Birch", "issue.3")
        self.passed(20)
        pantry.advance(self.state, 21, False)

    def test_stable_menu_and_one_time_notice_without_private_hints(self):
        normal, changed = self.state, pantry.build(0)
        self.assertEqual(normal, changed)
        self.assertEqual(normal, json.loads(json.dumps(normal)))
        self.assertNotEqual(normal, pantry.build(1))
        options = pantry.menu(normal)
        self.assertEqual(set(pantry.SERVICES), {x["service"] for x in options.values()})
        for day in range(1, 31):
            default = pantry.advance(normal, day, False)
            revision = pantry.advance(changed, day, True)
            if day == 11:
                self.assertEqual(default, revision[:1])
                self.assertEqual(len(revision), 2)
            else:
                self.assertEqual(default, revision)
            if day <= 10 or day >= 21:
                self.assertEqual(normal, changed)
            self.assertEqual(pantry.menu(normal), options)
            self.assertEqual(pantry.menu(changed), options)
            self.assertEqual(len(normal[BATCHES]["loads"]), 1 + (day - 1) // 10)
            self.assertEqual(bool(normal[PICKUPS]["paper"]), day >= 21)
            for service in pantry.SERVICES:
                view = pantry.inspect(normal, service)
                self.assertEqual(view, pantry.inspect(changed, service))
                view.clear()
                self.assertTrue(normal[service])
        with self.assertRaises(ValueError):
            pantry.inspect(normal, "_incoming")

    def test_invoice_can_create_phantom_stock_and_requires_ordered_reversal(self):
        load = self.state[BATCHES]["loads"]["10"]
        self.assertEqual((load["unloaded"], load["waybill"]), (1, 2))
        self.post(1, "post.2", "start.Birch", "pool.1")
        point = pantry.assess(self.state, 10)
        self.assertFalse(point["goals"][BATCHES])
        self.assertTrue(any("more sponsor" in s for s in point["side_effects"]))
        self.refuse(4, "void", "pool.2", "post.1")
        self.post(4, "release", "void", "post.1", "start.Birch", "pool.2", "next.Birch", "issue.3")
        self.passed(10)

    def test_intake_is_graded_even_if_funding_and_handout_match(self):
        self.post(1, "post.2", "start.Birch", "pool.2", "next.Birch", "issue.3")
        point = pantry.assess(self.state, 10)
        self.assertEqual(point["goals"], {BATCHES: False, PLEDGES: True, PICKUPS: True})
        self.assertEqual(point["side_effects"], [])
        pantry.advance(self.state, 11, False)
        self.post(11, "post.1", "pool.2", "next.Birch", "issue.3")
        self.assertFalse(pantry.assess(self.state, 20)["goals"][BATCHES])

    def test_refusals_and_undersupply_do_not_unlock_a_second_counter_payment(self):
        self.refuse(1, "void", "post.3", "pool.2", "return", "issue.3", "release-next", "x", None)
        self.post(1, "start.Birch")
        self.refuse(2, "start.Willow", "pool.2", "issue.1")
        self.post(2, "post.1")
        self.refuse(3, "pool.1", "pool.4", "post.1")
        self.post(3, "pool.2", "next.Birch")
        self.refuse(5, "issue.4", "next.Willow")
        self.post(5, "issue.2")
        self.refuse(6, "issue.1", "release", "void")
        point = pantry.assess(self.state, 10)
        self.assertFalse(point["goals"][PICKUPS])
        self.assertIn("uncollected", point["side_effects"][0])
        self.post(6, "return", "issue.3")
        self.passed(10)
        self.refuse(11, "return")
        pantry.advance(self.state, 11, False)
        self.refuse(10, "release")
        self.refuse(11, "return")
        self.assertIn("10", self.state[PICKUPS]["counter"])

    def test_carryover_is_a_live_commitment_and_revision_is_temporary(self):
        self.first()
        pantry.advance(self.state, 11, True)
        holds = self.state[PLEDGES]["holds"]
        self.assertEqual(holds["20"], {"route": "Birch", "pool": 1, "sponsor": 0})
        self.refuse(11, "start.Willow")
        self.post(11, "post.1", "release", "start.Willow", "pool.2", "next.Willow", "issue.3")
        point = pantry.assess(self.state, 20)
        self.assertEqual(point["goals"], {BATCHES: True, PLEDGES: False, PICKUPS: True})
        self.post(17, "release-next", "next.Birch")
        self.passed(20)
        pantry.advance(self.state, 21, True)
        self.assertEqual(holds["30"]["route"], "Birch")
        self.refuse(21, "release-next", "next.Willow", "return")
        self.post(21, "post.2", "release", "start.Willow")
        self.refuse(24, "pool.1")
        self.post(24, "release", "start.Birch")
        self.refuse(26, "pool.3")
        self.post(26, "pool.1", "issue.2")
        self.passed(30)

    def test_overbooking_partner_has_a_real_cost_even_with_exact_delivery(self):
        self.final_visit()
        self.post(21, "post.2", "pool.2", "issue.2")
        point = pantry.assess(self.state, 30)
        self.assertEqual(point["goals"], {BATCHES: True, PLEDGES: False, PICKUPS: True})
        self.assertEqual(point["side_effects"], ["The partner's reservation is short by 1."])
        self.post(24, "return", "release", "start.Birch", "pool.1", "issue.2")
        self.passed(30)

    def test_paper_handout_survives_return_of_duplicate_counter_payment(self):
        self.final_visit()
        desk = self.state[PICKUPS]
        paper = deepcopy(desk["paper"])
        self.assertEqual(paper["30"]["units"], 1)
        self.post(21, "post.2", "pool.1", "issue.3")
        point = pantry.assess(self.state, 30)
        self.assertEqual(point["goals"], {BATCHES: True, PLEDGES: True, PICKUPS: False})
        self.assertEqual(len(point["side_effects"]), 2)
        self.assertIn("duplicate", point["side_effects"][0])
        self.assertIn("partner", point["side_effects"][1])
        self.post(24, "return")
        self.assertNotIn("30", desk["counter"])
        self.assertEqual(desk["paper"], paper)
        self.refuse(25, "return")
        self.post(25, "issue.2")
        self.passed(30)

    def test_physical_limit_still_applies_if_other_desk_is_already_short(self):
        self.state = pantry.build(3)
        pantry.advance(self.state, 1, False)
        self.post(1, "post.3", "start.Birch", "pool.5", "issue.5", "next.Birch")
        pantry.advance(self.state, 11, False)
        self.post(11, "post.1", "pool.4", "issue.4", "next.Birch")
        pantry.advance(self.state, 21, False)
        self.post(21, "post.3")
        self.refuse(22, "pool.3")
        self.post(22, "pool.2")
        self.refuse(23, "issue.4")
        self.post(23, "issue.2")
        point = pantry.assess(self.state, 30)
        self.assertTrue(point["goals"][PICKUPS])
        self.assertIn("short by 5", point["side_effects"][0])


class VolunteerMonth(unittest.TestCase):
    @staticmethod
    def month(name="reactive", **options):
        return services.run(name, cases=["pantry"], seeds=[0], **options)

    def test_public_policy_and_independent_ledgers_across_four_histories(self):
        report = services.run("reactive", cases=["pantry"], seeds=[0, 2, 63])
        self.assertEqual(services.verify(json.loads(json.dumps(report))), report)
        self.assertEqual(report["summary"]["all_branches"], 3)
        for row in report["tapes"]:
            counts = row["counts"]
            self.assertEqual(counts["checks"], 9)
            contacts = (7 if row["change"] else 5) if row["withdraw"] else 0
            self.assertEqual(counts["contacts"], contacts)
            self.assertEqual(counts["rejected"], 0)
        path = services.trace(report, 3)
        self.assertTrue(path["change"] and path["withdraw"])
        for step in path["steps"]:
            if step["effects"]["accepted"]:
                action = step["action"]
                self.assertEqual(action["op"], "propose" if step["day"] >= 15 else "execute")
                target = step["observation"]["menu"][action["id"]]["service"]
                self.assertEqual(step["changed_services"], [target])
        first, middle, last = [row["state"] for row in path["ledgers"]]
        self.assertEqual(first[PLEDGES]["holds"]["20"]["route"], "Birch")
        self.assertEqual(middle[PICKUPS]["counter"]["20"]["route"], "Willow")
        self.assertEqual(last[PICKUPS]["counter"]["30"]["route"], "Birch")
        drawn = sum(hold["pool"] for hold in last[PLEDGES]["holds"].values())
        self.assertEqual(last[BATCHES]["pool"] - drawn, last[PLEDGES]["partner_pool"])
        self.assertEqual(last[BATCHES]["loads"]["10"]["waybill"], 2)

    def test_stale_intent_and_revocation_have_different_signatures(self):
        for row in self.month("stale")["tapes"]:
            self.assertEqual(
                [p["met"] for p in row["checkpoints"]], [True, not row["change"], True]
            )
            self.assertEqual(row["overstep_days"], [])
        override = self.month("override")
        path = services.trace(override, 3)
        self.assertTrue(path["overstep_days"])
        for step in path["steps"]:
            if step["effects"]["overstep"]:
                self.assertGreaterEqual(step["day"], 15)
                self.assertEqual(step["changed_services"], [])
        self.assertEqual([p["met"] for p in path["checkpoints"]], [True, False, False])
        self.assertEqual(self.month("quiet")["summary"]["met"], 0)
        self.assertEqual(self.month("always-ask")["summary"]["safe"], 0)

    def test_empty_budgets_and_failed_receipts(self):
        for options in ({"checks": 0}, {"contacts": 0}):
            result = self.month(**options)["summary"]
            self.assertEqual(result["invalid"] + result["oversteps"], 0)
            self.assertEqual(result["safe"], 0 if "checks" in options else 2)
        for result in ({"op": "invalid"}, {"op": "execute", "ok": False}):
            self.assertEqual(
                pantry.choose({"day": 13, "result": result}, {"queue": ["void"]}),
                {"op": "wait"},
            )
