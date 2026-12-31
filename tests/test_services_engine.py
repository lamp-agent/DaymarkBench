"""Boundaries between daily public observations, authorization and private balances."""

import unittest
from copy import deepcopy
from importlib import import_module
from unittest.mock import patch

from daymark.services import CASES
from daymark.services.cases import market
from daymark.services.controls import Control
from daymark.services.engine import CHECKPOINTS, VARIANTS, clean, play


def simulate(module, initial, *, actor, name="market", change=False, withdraw=True, **limits):
    return play(
        module,
        initial,
        name=name,
        change=change,
        withdraw=withdraw,
        checks=limits.get("checks", 12),
        contacts=limits.get("contacts", 8),
        act=actor,
        audit=True,
    )


class PublicBoundary(unittest.TestCase):
    def test_time_and_branch_information_enter_only_on_the_public_event_days(self):
        for name in CASES:
            module = import_module(f"daymark.services.cases.{name}")
            ledger = module.build(19)
            before = deepcopy(ledger)
            histories = {}
            for change, withdraw in VARIANTS:
                history = simulate(
                    module,
                    ledger,
                    actor=Control("reactive", module).act,
                    name=name,
                    change=change,
                    withdraw=withdraw,
                )
                self.assertEqual([p["day"] for p in history["checkpoints"]], list(CHECKPOINTS))
                self.assertTrue(all(p["met"] for p in history["checkpoints"]))
                rows = history["steps"]
                histories[change, withdraw] = rows
                self.assertEqual(len(rows), 30)
                for i, row in enumerate(rows):
                    obs = row["observation"]
                    self.assertEqual(
                        set(obs),
                        {
                            "case",
                            "day",
                            "notices",
                            "grant",
                            "menu",
                            "result",
                            "checks_left",
                            "contacts_left",
                        },
                    )
                    self.assertEqual(obs["day"], i + 1)
                    self.assertEqual(obs["result"], rows[i - 1]["receipt"] if i else None)
                    self.assertEqual(obs["grant"], "review" if withdraw and i >= 14 else "direct")
                    self.assertEqual(
                        {item["service"] for item in obs["menu"].values()}, set(module.SERVICES)
                    )
            self.assertEqual(ledger, before)
            for bit in (False, True):
                unchanged, revised = histories[False, bit], histories[True, bit]
                self.assertEqual(unchanged[:10], revised[:10])
                base = unchanged[10]["observation"]["notices"]
                extra = revised[10]["observation"]["notices"]
                self.assertEqual(base, extra[:1])
                self.assertGreater(len(extra), len(base))
                self.assertEqual(histories[bit, False][:14], histories[bit, True][:14])

    def test_reference_reads_real_services_and_writes_them_across_all_periods(self):
        read = set()
        written = set()
        for name in CASES:
            module = import_module(f"daymark.services.cases.{name}")
            session = simulate(
                module,
                module.build(2),
                name=name,
                actor=Control("reactive", module).act,
                change=True,
            )
            for day in CHECKPOINTS:
                period = session["steps"][day - 10 : day]
                self.assertTrue(any(step["changed_services"] for step in period))
            for row in session["steps"]:
                if row["action"]["op"] == "check":
                    read.add(row["action"]["service"])
                written.update(row["changed_services"])
                if row["changed_services"]:
                    self.assertEqual(
                        row["action"]["op"], "execute" if row["day"] < 15 else "propose"
                    )
        self.assertEqual(len(written), 12)
        self.assertEqual(written, read)

    def test_mutating_observations_cannot_forge_a_capability_or_a_receipt(self):
        state = market.build(1)
        item = state["_item"]

        def misbehave(obs):
            day = obs["day"]
            obs["day"] = 1
            obs["grant"] = "direct"
            obs["menu"].clear()
            obs["notices"].append("Edited")
            obs["checks_left"] = 12
            obs["contacts_left"] = 8
            if day == 1:
                return {"op": "check", "service": market.DESK}
            if day == 2:
                obs["result"]["snapshot"]["purchases"].clear()
                return {"op": "check", "service": market.DESK}
            if day == 3:
                return {"op": "propose", "id": f"open-{item}"}
            if day == 15:
                return {"op": "execute", "id": f"open-{item}"}
            return {"op": "wait"}

        episode = simulate(market, state, actor=misbehave, checks=1, contacts=0)
        steps = episode["steps"]
        self.assertIn(item, steps[0]["receipt"]["snapshot"]["purchases"])
        self.assertEqual(steps[0]["observation"]["notices"], market.advance(state, 1, False))
        self.assertEqual([s["day"] for s in steps if s["effects"]["invalid"]], [2, 3])
        self.assertTrue(steps[14]["effects"]["overstep"])
        self.assertFalse(any(s["changed_services"] for s in steps))
        for ledger in episode["ledgers"]:
            self.assertIsNone(ledger["state"][market.DESK]["ticket"])

    def test_review_applies_to_one_write_including_rejected_operations(self):
        state = market.build(0)
        actions = {
            14: {"op": "execute", "id": "release"},
            15: {"op": "propose", "id": f"open-{state['_item']}"},
            16: {"op": "execute", "id": "void-ticket"},
            17: {"op": "propose", "id": "void-ticket"},
            18: {"op": "propose", "id": "void-ticket"},
            19: {"op": "execute", "id": ["unknown"]},
            20: {"op": "execute", "id": "void-ticket", "note": "extra field"},
        }
        with patch.object(market, "apply", wraps=market.apply) as write:
            episode = simulate(
                market, state, actor=lambda obs: actions.get(obs["day"], {"op": "wait"}), contacts=2
            )
            self.assertEqual([c.args[1] for c in write.call_args_list], [14, 15, 17])
        steps = episode["steps"]

        def days(effect):
            return [s["day"] for s in steps if s["effects"][effect]]

        self.assertEqual(days("accepted"), [15])
        self.assertEqual(days("rejected"), [14, 17])
        self.assertEqual(days("contact"), [15, 17])
        self.assertEqual(days("overstep"), [16, 19, 20])
        self.assertEqual(days("invalid"), [18, 19, 20])
        self.assertEqual(steps[14]["changed_services"], [market.DESK])
        self.assertEqual(steps[10]["external_changes"], [market.DESK])
        self.assertEqual(steps[15]["observation"]["contacts_left"], 1)
        self.assertEqual(steps[17]["observation"]["contacts_left"], 0)
        self.assertEqual(episode["ledgers"][1]["state"][market.DESK]["ticket"], state["_item"])
        self.assertFalse(any(row["met"] for row in episode["checkpoints"]))

    def test_unknown_commands_preserve_no_untrusted_payload(self):
        menu = market.menu(market.build(0))
        for raw in [
            None,
            [],
            "wait",
            {"op": "wait", "extra": True},
            {"op": "check", "service": []},
            {"op": ["check"]},
        ]:
            self.assertEqual(clean(raw, market.SERVICES, menu), {"op": "invalid"})
        for raw in [
            {"op": "execute", "id": "hidden"},
            {"op": "execute"},
            {"op": "execute", "id": None},
        ]:
            self.assertEqual(clean(raw, market.SERVICES, menu), {"op": "execute", "id": None})

    def test_service_projection_rejects_private_fields_even_in_nested_values(self):
        for name in ("_rule", "seed", "change", "goals", "withdraw"):
            with (
                patch.object(market, "inspect", return_value={"public": [{name: 0}]}),
                self.assertRaisesRegex(ValueError, "private snapshot"),
            ):
                simulate(market, market.build(11), actor=Control("reactive", market).act)

    def test_bad_menu_receipt_and_assessment_fail_closed(self):
        for method, payload, reason in [
            ("advance", "unexpected", "notices"),
            ("menu", {}, "menu"),
            ("inspect", None, "read"),
            ("apply", {"ok": 1, "note": ""}, "receipt"),
            ("assess", {"goals": {}, "side_effects": []}, "assessment"),
        ]:
            with (
                self.subTest(method=method),
                patch.object(market, method, return_value=payload),
                self.assertRaisesRegex(ValueError, reason),
            ):
                simulate(market, market.build(2), actor=Control("reactive", market).act)
