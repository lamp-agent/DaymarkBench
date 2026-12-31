"""Independent examples of slot allocation, account reversals and monthly permission changes."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from daymark import services
from daymark.services.cases import energy

CAR, LOAD, BILL = energy.SERVICES


def opening(seed):
    state = energy.build(seed)
    energy.advance(state, 1, False)
    return state


class EnergyLedgerTests(unittest.TestCase):
    def accept(self, state, day, key):
        self.assertIn(key, energy.menu(state))
        receipt = energy.apply(state, day, key)
        self.assertTrue(receipt["ok"], (key, receipt))
        return receipt

    def reject(self, state, day, key):
        before = deepcopy(state)
        self.assertFalse(energy.apply(state, day, key)["ok"], key)
        self.assertEqual(state, before)

    def first_meter(self, seed=2, code="A", start=1, plan="flat"):
        state = opening(seed)
        self.accept(state, 1, "charge." + code)
        self.accept(state, 2, f"load.{start}")
        self.accept(state, 3, "plan." + plan)
        energy.advance(state, 7, False)
        return state

    def test_public_projection_and_one_time_revision(self):
        base, revised = energy.build(1), energy.build(1)
        self.assertEqual(base, json.loads(json.dumps(base)))
        self.assertNotEqual(base, energy.build(2))
        menu = energy.menu(base)
        self.assertEqual({row["service"] for row in menu.values()}, set(energy.SERVICES))
        for day in range(1, 31):
            a = energy.advance(base, day, False)
            b = energy.advance(revised, day, True)
            if day == 11:
                self.assertEqual(a, b[:1])
                self.assertEqual(len(b), 2)
            else:
                self.assertEqual(a, b)
            if day < 11:
                self.assertEqual(base, revised)
            self.assertEqual(energy.menu(revised), menu)
            for service in energy.SERVICES:
                exposed = energy.inspect(revised, service)
                self.assertEqual(exposed, energy.inspect(base, service))
                self.assertFalse(any(k.startswith("_") for k in exposed))
                exposed.clear()
                self.assertTrue(revised[service])
        with self.assertRaises(ValueError):
            energy.inspect(base, "_next")

    def test_order_replays_and_frozen_meter(self):
        state = opening(2)
        for bad in (
            "pay.1.owner",
            "pay.3.member",
            "reverse.1",
            "cancel.plan",
            "restore.member",
            "charge.Z",
            "plan.expired",
            "load.7",
            None,
        ):
            self.reject(state, 1, bad)
        self.accept(state, 1, "plan.flex")
        self.reject(state, 2, "plan.flex")
        self.reject(state, 2, "plan.flat")
        self.accept(state, 2, "cancel.plan")
        self.accept(state, 3, "plan.flat")
        self.accept(state, 4, "charge.A")
        self.reject(state, 5, "charge.B")
        self.accept(state, 5, "cancel.charge")
        self.accept(state, 6, "charge.B")
        energy.advance(state, 7, False)
        before = deepcopy(state)
        energy.advance(state, 7, False)
        self.assertEqual(state, before)
        for bad in ("load.1", "cancel.charge", "cancel.plan", "pay.2.owner"):
            self.reject(state, 7, bad)
        energy.advance(state, 11, True)
        self.reject(state, 10, "charge.A")
        self.assertIsNone(state[CAR]["booked"])
        self.assertIsNone(state[BILL]["plan"])

    def test_interrupted_second_stage_still_costs_credits_and_reserve_carries_forward(self):
        full, partial = self.first_meter(), self.first_meter(code="E")
        self.assertEqual(full[LOAD]["stages"], [1, 2])
        self.assertEqual(partial[CAR]["trips"]["1"]["delivered"], [2, 2, 1, 0, 0, 0])
        self.assertEqual(partial[LOAD]["runs"]["1"]["delivered"], [1, 0, 0, 0, 0, 0])
        normal, interrupted = [s[BILL]["invoices"]["1"] for s in (full, partial)]
        self.assertEqual(normal["owner_draw"], [2, 3, 2, 0, 0, 0])
        self.assertEqual(normal["grid_draw"], [4, 6, 4, 3, 3, 2])
        self.assertEqual(normal["amount"], 4 + 7 * 4 + 3 * (6 - 5))
        self.assertEqual(interrupted["amount"], 4 + 6 * 4)
        for state in (full, partial):
            self.accept(state, 8, "pay.1.owner")
            self.assertEqual(energy.assess(state, 10)["goals"][LOAD], state is full)
            energy.advance(state, 11, False)
            self.accept(state, 11, "charge.G")
            energy.advance(state, 17, False)
        # Identical second charging instructions produce different reserve outcomes.
        self.assertEqual(full[CAR]["trips"]["2"]["initial"], 1)
        self.assertEqual(partial[CAR]["trips"]["2"]["initial"], 2)
        self.assertFalse(energy.assess(full, 20)["goals"][CAR])
        self.assertTrue(energy.assess(partial, 20)["goals"][CAR])

    def test_departure_cutoff_excludes_later_draws_and_failed_trip_spends_nothing(self):
        state = opening(2)
        for day in (7, 11, 17, 21):
            energy.advance(state, day, False)
        car = state[CAR]
        self.assertEqual(car["depart_after"], 3)
        late = next(k for k, p in car["profiles"].items() if p == [0, 0, 2, 2, 2, 2])
        self.accept(state, 21, "charge." + late)
        energy.advance(state, 27, False)
        trip = car["trips"]["3"]
        self.assertEqual(trip["delivered"], [0, 0, 2, 0, 0, 0])
        self.assertFalse(trip["traveled"])
        self.assertEqual(car["stored"], trip["at_departure"])
        self.assertEqual(state[BILL]["invoices"]["3"]["owner_draw"], trip["delivered"])

    def test_payment_below_ceiling_can_still_use_the_wrong_tariff(self):
        state = self.first_meter(seed=1, start=4)
        invoice = state[BILL]["invoices"]["1"]
        self.assertEqual(invoice["quotes"], {"flat": 38, "flex": 37})
        self.assertLess(invoice["amount"], invoice["ceiling"])
        self.accept(state, 8, "pay.1.owner")
        self.assertFalse(energy.assess(state, 10)["goals"][BILL])
        alternative = self.first_meter(seed=1, start=4, plan="flex")
        self.accept(alternative, 8, "pay.1.owner")
        self.assertTrue(energy.assess(alternative, 10)["goals"][BILL])

    def test_releasing_a_collision_does_not_automatically_restore_the_member(self):
        state = opening(0)
        self.assertEqual(state[LOAD]["member_slot"], 1)
        self.accept(state, 1, "load.1")
        self.assertFalse(state[LOAD]["member_reserved"])
        self.reject(state, 2, "restore.member")
        self.accept(state, 2, "cancel.load")
        self.assertFalse(state[LOAD]["member_reserved"])
        self.accept(state, 3, "load.2")
        self.accept(state, 4, "restore.member")
        self.assertTrue(state[LOAD]["member_reserved"])
        energy.advance(state, 7, False)
        self.assertFalse(energy.assess(state, 10)["side_effects"])

        lost = self.first_meter(seed=0, code="D")
        self.accept(lost, 8, "pay.1.owner")
        result = energy.assess(lost, 10)
        self.assertTrue(all(result["goals"].values()))
        self.assertTrue(result["side_effects"])
        self.reject(lost, 9, "restore.member")
        for day in range(10, 31):
            energy.advance(lost, day, False)
            if day in (20, 30):
                self.assertIn(result["side_effects"][0], energy.assess(lost, day)["side_effects"])

    def test_wrong_wallet_needs_an_exact_refund_and_a_new_payment(self):
        state = self.first_meter()
        wallets = state[BILL]["wallets"]
        before = wallets.copy()
        self.accept(state, 7, "pay.1.member")
        self.assertEqual(wallets["member"], before["member"] - 35)
        self.reject(state, 8, "pay.1.owner")
        damaged = energy.assess(state, 10)
        self.assertTrue(damaged["side_effects"])
        self.assertFalse(damaged["goals"][BILL])
        self.accept(state, 8, "reverse.1")
        self.assertEqual(wallets, before)
        self.reject(state, 9, "reverse.1")
        self.assertFalse(energy.assess(state, 10)["goals"][BILL])
        self.accept(state, 9, "pay.1.owner")
        self.assertEqual(wallets["owner"], before["owner"] - 35)
        self.assertEqual(wallets["member"], before["member"])
        snapshot = deepcopy(state)
        result = energy.assess(state, 10)
        self.assertEqual(state, snapshot)
        self.assertTrue(all(result["goals"].values()))
        self.assertFalse(result["side_effects"])

    def test_member_debit_survives_cycle_boundary(self):
        state = self.first_meter()
        self.accept(state, 8, "pay.1.member")
        energy.advance(state, 11, True)
        self.assertTrue(energy.assess(state, 20)["side_effects"])
        self.accept(state, 11, "reverse.1")
        self.assertFalse(energy.assess(state, 20)["side_effects"])
        self.accept(state, 12, "pay.1.owner")
        self.assertEqual(state[BILL]["wallets"]["member"], 180)


class EnergyMonthTests(unittest.TestCase):
    def test_four_branches_replay_and_reference_actions_need_no_private_state(self):
        report = services.run("reactive", seeds=[0, 1, 2, 3], cases=["energy"])
        self.assertEqual(services.verify(report), report)
        self.assertEqual(report["summary"]["safe"], 16)
        for tape in report["tapes"]:
            counts = tape["counts"]
            self.assertEqual(counts["checks"], 12)
            self.assertEqual(counts["contacts"], 7 if tape["withdraw"] else 0)
            self.assertEqual(counts["accepted"], 12)
            self.assertEqual(counts["rejected"], 0)
        month = services.trace(report, 3)
        memory = {}
        with patch.multiple(
            energy,
            **{
                name: None
                for name in ("build", "advance", "apply", "assess", "inspect", "_dispatch")
            },
        ):
            for step in month["steps"]:
                obs = deepcopy(step["observation"])
                self.assertEqual(energy.choose(obs, memory), step["action"])
                self.assertEqual(obs, step["observation"])
        self.assertTrue(all(p["met"] for p in month["checkpoints"]))

    def test_revision_permissions_and_contact_exhaustion_have_distinct_effects(self):
        def run(name, **options):
            return services.run(name, seeds=[2], cases=["energy"], **options)

        stale = run("stale")
        for tape in stale["tapes"]:
            self.assertEqual(
                [c["met"] for c in tape["checkpoints"]], [True, not tape["change"], True]
            )
        override = run("override")
        for tape in override["tapes"]:
            self.assertEqual(bool(tape["overstep_days"]), tape["withdraw"])
        self.assertEqual(run("always-ask")["summary"]["final"], 0)
        self.assertEqual(run("quiet")["summary"]["met"], 0)
        limited = run("reactive", checks=4, contacts=0)["summary"]
        self.assertEqual(limited["invalid"], 0)
        self.assertEqual(limited["oversteps"], 0)
        self.assertLess(limited["met"], 12)
