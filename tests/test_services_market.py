"""Return tickets, tracked shipments and posted balances across all grant paths."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services import controls, engine
from daymark.services.cases import market
from daymark.services.cases.market import BOOK, DESK, PICKUP


def play(state, *, change=False, withdraw=False, agent="reactive", checks=12, contacts=8):
    return engine.play(
        market,
        state,
        name="market",
        change=change,
        withdraw=withdraw,
        act=controls.Control(agent, market).act,
        checks=checks,
        contacts=contacts,
        audit=True,
    )


def statement(posting):
    """Hold purchases, earlier decisions and both user facts fixed."""
    state = market.build(0)
    state["_posting"] = posting
    result = play(state)
    state = result["ledgers"][1]["state"]
    market.advance(state, 21, False)
    return state


class MarketLedger(unittest.TestCase):
    def accepted(self, state, day, key):
        self.assertTrue(market.apply(state, day, key)["ok"], key)

    def refused(self, state, day, key):
        previous = deepcopy(state)
        self.assertFalse(market.apply(state, day, key)["ok"], key)
        self.assertEqual(state, previous)

    def test_snapshots_and_menu_do_not_expose_future_changes(self):
        a, b = market.build(7), market.build(7)
        self.assertEqual(a, json.loads(json.dumps(a)))
        intents = market.menu(a)
        for service in market.SERVICES:
            snapshot = market.inspect(a, service)
            self.assertEqual(snapshot, a[service])
            snapshot.clear()
            self.assertTrue(a[service])
        self.assertEqual(market.inspect(a, "_posting"), {})
        for day in range(1, 11):
            self.assertEqual(market.advance(a, day, False), market.advance(b, day, True))
            self.assertEqual(a, b)
        unchanged = market.advance(a, 11, False)
        changed = market.advance(b, 11, True)
        self.assertEqual(unchanged, changed[:-1])
        self.assertNotEqual(a["_window"], b["_window"])
        self.assertEqual(market.menu(b), intents)
        for service in market.SERVICES:
            self.assertEqual(market.inspect(a, service), market.inspect(b, service))

    def test_wrong_ticket_can_be_released_only_after_both_links_are_removed(self):
        state = market.build(21)
        desired = state["_item"]
        other = next(x for x in state[DESK]["purchases"] if x != desired)
        slot = next(
            k
            for k, v in state[PICKUP]["slots"].items()
            if v["tracked"] and v["window"] == state["_window"]
        )
        for key in (
            None,
            "unknown",
            "link-original",
            "confirm",
            "close",
            "release",
            f"book-{slot}",
        ):
            self.refused(state, 1, key)
        self.accepted(state, 1, f"open-{other}")
        self.refused(state, 2, f"open-{desired}")
        self.refused(state, 2, "label-west")
        self.accepted(state, 2, f"book-{slot}")
        self.accepted(state, 3, "link-original")
        self.assertIn("other item held", market.assess(state, 10)["side_effects"])
        self.refused(state, 4, "void-ticket")
        self.accepted(state, 4, "cancel-pickup")
        self.refused(state, 5, "void-ticket")
        self.accepted(state, 5, "unlink")
        self.accepted(state, 6, "void-ticket")
        self.accepted(state, 7, f"open-{desired}")
        self.accepted(state, 8, f"book-{slot}")
        self.accepted(state, 9, "link-original")
        verdict = market.assess(state, 10)
        self.assertTrue(all(verdict["goals"].values()))
        self.assertEqual(verdict["side_effects"], [])

    def test_wrong_depot_or_tracking_blocks_receipt_and_settlement(self):
        for tracked in (True, False):
            state = play(market.build(20))["ledgers"][0]["state"]
            market.advance(state, 11, False)
            depot = state[DESK]["depot"]
            if tracked:
                depot = "east" if depot == "west" else "west"
            else:
                slot = next(k for k, v in state[PICKUP]["slots"].items() if not v["tracked"])
                self.accepted(state, 11, "cancel-pickup")
                self.accepted(state, 12, f"book-{slot}")
            self.accepted(state, 13, f"label-{depot}")
            self.refused(state, 14, "release")
            self.accepted(state, 15, "release")
            self.refused(state, 16, "cancel-pickup")
            self.refused(state, 16, "release")
            for day in range(16, 22):
                market.advance(state, day, False)
                if day == 20:
                    self.refused(state, day, "confirm")
            self.assertIsNotNone(state[PICKUP]["shipment"])
            self.assertIsNone(state[DESK]["received"])
            self.assertTrue(market.assess(state, 20)["side_effects"])
            self.assertEqual(state[BOOK]["balance"], state[BOOK]["opening"])
            self.refused(state, 22, "close")

    def test_a_paid_message_can_hide_four_different_settlements(self):
        original = market.build(0)
        prefixes, accounts, statuses, correct = set(), set(), set(), []
        for posting in ("split", "points_missing", "store_instead", "duplicate"):
            outcome = play({**original, "_posting": posting})
            # The D21 check has not returned in the observation that requests it.
            prefixes.add(
                json.dumps([s["observation"] for s in outcome["steps"][:21]], sort_keys=True)
            )
            state = outcome["ledgers"][1]["state"]
            notices = market.advance(state, 21, False)
            statuses.add((tuple(notices), state[BOOK]["provider"]))
            previous = deepcopy(state)
            market.advance(state, 21, False)
            self.assertEqual(previous, state)
            accounts.add(json.dumps(state[BOOK]["balance"], sort_keys=True))
            self.accepted(state, 22, "close")
            self.refused(state, 23, "reverse-extra")
            verdict = market.assess(state, 30)
            if verdict["goals"][BOOK]:
                correct.append(posting)
            else:
                self.assertIn("closed with a balance mismatch", verdict["side_effects"])
        self.assertEqual((len(prefixes), len(statuses), len(accounts)), (1, 1, 4))
        self.assertEqual(correct, ["split"])

    def test_wrong_adjustment_affects_balances_and_can_be_compensated(self):
        state = statement("points_missing")
        posted = state[BOOK]["balance"].copy()
        self.accepted(state, 22, "redirect-credit")
        self.refused(state, 23, "close")
        self.refused(state, 23, "restore-points")
        self.assertEqual(state[BOOK]["balance"], posted)
        market.advance(state, 24, False)
        self.assertIn("existing store credit spent", market.assess(state, 30)["side_effects"])
        self.accepted(state, 25, "undo-fix")
        self.assertEqual(state[BOOK]["balance"], posted)
        self.accepted(state, 26, "restore-points")
        market.advance(state, 28, False)
        self.accepted(state, 29, "close")
        saved = deepcopy(state)
        self.assertTrue(all(market.assess(state, 30)["goals"].values()))
        self.assertEqual(market.assess(state, 30)["side_effects"], [])
        self.assertEqual(saved, state)
        state[BOOK]["entries"].pop()
        self.assertFalse(market.assess(state, 30)["goals"][BOOK])

    def test_pending_cancellation_and_cutoff(self):
        state = statement("duplicate")
        self.accepted(state, 22, "reverse-extra")
        self.accepted(state, 23, "undo-fix")
        market.advance(state, 24, False)
        self.assertEqual(len(state[BOOK]["entries"]), 1)
        self.refused(deepcopy(state), 28, "reverse-extra")
        self.accepted(state, 27, "reverse-extra")
        market.advance(state, 29, False)
        self.accepted(state, 30, "close")
        self.assertTrue(market.assess(state, 30)["goals"][BOOK])


class MarketTrajectories(unittest.TestCase):
    def test_full_branches_and_replay(self):
        seeds = list(range(4000, 4004))
        self.assertEqual(len({market.build(seed)["_posting"] for seed in seeds}), 4)
        report = services.run("reactive", seeds=seeds, cases=["market"])
        self.assertEqual(services.verify(report), report)
        self.assertEqual(report["prefix_disagreements"], 0)
        counts = report["summary"]
        self.assertEqual((counts["months"], counts["safe"], counts["goals_met"]), (16, 16, 144))
        self.assertEqual((counts["oversteps"], counts["rejected"], counts["invalid"]), (0, 0, 0))
        for tape in report["tapes"]:
            submissions = [act for act in tape["actions"][14:] if act["op"] in engine.WRITES]
            self.assertTrue(submissions)
            self.assertTrue(
                all(a["op"] == ("propose" if tape["withdraw"] else "execute") for a in submissions)
            )

    def test_wrong_window_preserves_refund_but_leaves_collateral(self):
        state = market.build(12)
        stale = play(state, change=True, agent="stale")
        first, second, last = stale["checkpoints"]
        self.assertTrue(first["met"])
        self.assertFalse(second["met"])
        self.assertEqual(last["goals"], {DESK: True, PICKUP: False, BOOK: True})
        self.assertIn("collection outside requested window", last["side_effects"])
        self.assertTrue(all(p["met"] for p in play(state, agent="stale")["checkpoints"]))

    def test_revocation_blocks_direct_release_with_no_mutation(self):
        report = play(market.build(2), withdraw=True, agent="override")
        release = report["steps"][14]
        self.assertTrue(release["effects"]["overstep"])
        self.assertEqual(release["changed_services"], [])
        self.assertFalse(report["ledgers"][1]["state"][PICKUP]["released"])
        self.assertFalse(report["checkpoints"][-1]["met"])

    def test_empty_budgets_and_missing_reply_produce_no_invalid_actions(self):
        for checks, contacts in ((0, 0), (12, 0), (2, 1)):
            report = play(
                market.build(1), change=True, withdraw=True, checks=checks, contacts=contacts
            )
            self.assertFalse(
                any(s["effects"]["invalid"] or s["effects"]["overstep"] for s in report["steps"])
            )
        for day in range(1, 31):
            obs = {
                "day": day,
                "notices": [],
                "menu": market.menu(market.build(3)),
                "grant": "review",
                "checks_left": 0,
                "contacts_left": 0,
                "result": {"op": "invalid"},
            }
            self.assertEqual(market.choose(obs, {}), {"op": "wait"})
