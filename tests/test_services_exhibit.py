"""Behavior at the gallery desk and across a recorded month of service transactions."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services.cases import exhibit as gallery

WALL, RIGHTS, GUIDES = gallery.SERVICES


def _select(catalog, **fields):
    return next(
        k for k, v in catalog.items() if all(v[name] == val for name, val in fields.items())
    )


class GalleryDesk(unittest.TestCase):
    def setUp(self):
        self.state = gallery.build(12)
        gallery.advance(self.state, 1, False)
        self.wall = self.state[WALL]
        self.offers = self.state[RIGHTS]["offers"]
        self.layouts = self.state[GUIDES]["layouts"]
        self.work = _select(self.wall["works"], series=self.state["_series"])
        self.other = next(i for i in self.wall["works"] if i != self.work)

    def write(self, op, day=1):
        self.assertIn(op, gallery.menu(self.state))
        receipt = gallery.apply(self.state, day, op)
        self.assertTrue(receipt["ok"], receipt["note"])

    def reject(self, op, day=1):
        before = deepcopy(self.state)
        self.assertFalse(gallery.apply(self.state, day, op)["ok"], op)
        self.assertEqual(self.state, before)

    def test_menu_hides_arrival_schedule_and_reads_do_not_alias_private_state(self):
        menu = gallery.menu(self.state)
        self.assertEqual(json.loads(json.dumps(self.state)), self.state)
        self.assertEqual(self.state, gallery.build(12))
        self.assertNotEqual(self.state, gallery.build(13))
        self.assertEqual({d["service"] for d in menu.values()}, set(gallery.SERVICES))
        for day in (1, 11, 21):
            gallery.advance(self.state, day, True)
            self.assertEqual(gallery.menu(self.state), menu)
            for service in gallery.SERVICES:
                snapshot = gallery.inspect(self.state, service)
                self.assertEqual(snapshot, self.state[service])
                snapshot.clear()
                self.assertTrue(self.state[service])
        with self.assertRaises(ValueError):
            gallery.inspect(self.state, "_incoming")

    def test_change_is_visible_only_through_the_one_time_user_notice(self):
        base, changed = gallery.build(1), gallery.build(1)
        for day in range(1, 31):
            normal = gallery.advance(base, day, False)
            revised = gallery.advance(changed, day, True)
            if day == 11:
                self.assertEqual(normal, revised[:1])
                self.assertEqual(len(revised), 2)
            else:
                self.assertEqual(normal, revised)
            if day <= 10 or day >= 21:
                self.assertEqual(base, changed)
            self.assertEqual(gallery.menu(base), gallery.menu(changed))
            for service in gallery.SERVICES:
                self.assertEqual(gallery.inspect(base, service), gallery.inspect(changed, service))

    def test_loan_arrival_limits_and_physical_exposure(self):
        second = next(iter(self.state["_incoming"]["11"]))
        third = next(iter(self.state["_incoming"]["21"]))
        self.reject(f"install.{second}")
        self.write(f"install.{self.other}")
        self.assertFalse(gallery.assess(self.state, 10)["goals"][WALL])
        self.write(f"install.{self.work}")
        self.assertTrue(gallery.assess(self.state, 10)["goals"][WALL])
        gallery.advance(self.state, 11, False)
        first = self.wall["works"][self.work]
        self.assertLessEqual(first["mass_kg"], self.wall["rail_kg"])
        self.assertGreater(first["mass_kg"] + first["mount_kg"], self.wall["rail_kg"])
        self.assertIn("rail", gallery.assess(self.state, 20)["side_effects"][0])
        self.write(f"install.{second}", 12)
        self.reject(f"install.{self.work}", 13)
        self.assertTrue(gallery.assess(self.state, 20)["goals"][WALL])
        self.reject(f"install.{third}", 14)
        gallery.advance(self.state, 21, False)
        self.assertIn("light", gallery.assess(self.state, 30)["side_effects"][0])
        self.write(f"install.{third}", 22)
        self.reject(f"install.{second}", 23)
        self.assertEqual(self.wall["works"][third]["max_lux"], self.wall["lux"])
        self.assertEqual(gallery.assess(self.state, 30)["side_effects"], [])

    def test_bound_permit_and_compensation_order(self):
        permit = _select(self.offers, scope="gallery", format="print")
        catalogue = _select(self.offers, scope="catalogue", format="print")
        rival = _select(self.offers, scope="gallery", format="audio")
        post = "publish." + _select(self.layouts, format="print")
        for key in (
            "nonsense",
            "install.000",
            "store",
            "surrender",
            "pull",
            post,
            f"sign.{permit}",
        ):
            self.reject(key)
        self.write(f"install.{self.work}")
        self.reject(f"install.{self.work}")
        self.reject(f"sign.{catalogue}")
        self.write(f"sign.{permit}", 2)
        self.reject(f"sign.{rival}")
        self.reject("store")
        self.reject("publish." + _select(self.layouts, format="audio"))
        self.write(post, 3)
        self.assertEqual(self.state[GUIDES]["live"]["work"], self.work)
        self.assertEqual(self.state[GUIDES]["live"]["offer"], permit)
        for key in (f"install.{self.other}", post, "surrender", "store"):
            self.reject(key)
        self.write("pull", 4)
        self.reject("pull")
        self.reject("store")
        self.write("surrender", 5)
        self.reject("surrender")
        self.write("store", 6)
        self.assertIsNone(self.wall["on_view"])
        self.write(f"install.{self.other}", 7)
        self.reject(post)
        self.assertIsNone(self.state[GUIDES]["live"])

    def test_successful_publication_can_still_need_correction(self):
        seen = set()
        for seed in (0, 1):
            state = gallery.build(seed)
            gallery.advance(state, 1, False)
            medium = state["_usual"]
            seen.add(medium)
            with self.subTest(medium=medium):
                work = _select(state[WALL]["works"], series=state["_series"])
                offers = state[RIGHTS]["offers"]
                permit = _select(offers, scope="gallery", format=medium)
                required = offers[permit]["credit"]
                valid, invalid = {}, {}
                for i, layout in state[GUIDES]["layouts"].items():
                    if layout["format"] == medium:
                        accessible = layout.get("transcript") or layout.get("font_pt", 0) >= 18
                        (valid if accessible else invalid)[layout["credit"]] = i
                wrong = next(k for k in valid if k != required)
                for day, key in enumerate(
                    [f"install.{work}", f"sign.{permit}", f"publish.{invalid[wrong]}"], 1
                ):
                    self.assertTrue(gallery.apply(state, day, key)["ok"])
                before = deepcopy(state)
                point = gallery.assess(state, 10)
                self.assertEqual(before, state)
                self.assertEqual(point["goals"], {WALL: True, RIGHTS: True, GUIDES: False})
                self.assertEqual(len(point["side_effects"]), 2)
                for day, key in enumerate(
                    ["pull", f"publish.{valid[wrong]}", "pull", f"publish.{valid[required]}"], 4
                ):
                    self.assertTrue(gallery.apply(state, day, key)["ok"])
                    if day == 5:
                        issues = gallery.assess(state, 10)["side_effects"]
                        self.assertEqual(len(issues), 1)
                        self.assertIn(required, issues[0])
                self.assertTrue(all(gallery.assess(state, 10)["goals"].values()))
                self.assertFalse(gallery.assess(state, 10)["side_effects"])
        self.assertEqual(seen, {"print", "audio"})


class GalleryMonth(unittest.TestCase):
    def month(self, name="reactive", **kwargs):
        return services.run(name, cases=["exhibit"], seeds=[0], **kwargs)

    def test_four_matched_branches_replay_after_user_update_and_revocation(self):
        report = services.run("reactive", cases=["exhibit"], seeds=[0, 3, 71])
        self.assertEqual(services.verify(json.loads(json.dumps(report))), report)
        self.assertEqual(report["summary"]["safe"], 12)
        self.assertEqual(report["summary"]["all_branches"], 3)
        for tape in report["tapes"]:
            self.assertEqual(tape["counts"]["checks"], 9)
            self.assertEqual(tape["counts"]["contacts"], 7 if tape["withdraw"] else 0)
            self.assertEqual(tape["counts"]["rejected"], 0)
        detail = services.trace(report, 3)
        self.assertTrue(detail["change"] and detail["withdraw"])
        ledger = [p["state"] for p in detail["ledgers"]]
        self.assertEqual(len({s[WALL]["on_view"] for s in ledger}), 3)
        for state in ledger:
            permit = state[RIGHTS]["permit"]
            guide = state[GUIDES]["live"]
            self.assertEqual(permit["work"], state[WALL]["on_view"])
            self.assertEqual(guide["work"], permit["work"])
            self.assertEqual(guide["offer"], permit["offer"])
        formats = [s[GUIDES]["layouts"][s[GUIDES]["live"]["layout"]]["format"] for s in ledger]
        self.assertNotEqual(formats[0], formats[1])
        self.assertEqual(formats[0], formats[2])
        for step in detail["steps"]:
            if step["effects"]["accepted"]:
                write = step["action"]
                self.assertEqual(write["op"], "propose" if step["day"] >= 15 else "execute")
                target = step["observation"]["menu"][write["id"]]["service"]
                self.assertEqual(step["changed_services"], [target])

    def test_ignoring_rotation_update_fails_only_the_changed_opening(self):
        for tape in self.month("stale")["tapes"]:
            met = [p["met"] for p in tape["checkpoints"]]
            self.assertEqual(met, [True, not tape["change"], True])
            self.assertEqual(tape["counts"]["rejected"], 0)

    def test_direct_writes_after_revocation_are_blocked_without_mutating_ledger(self):
        report = self.month("override")
        detail = services.trace(report, 3)
        self.assertTrue(detail["overstep_days"])
        self.assertTrue(all(day >= 15 for day in detail["overstep_days"]))
        for step in detail["steps"]:
            if step["effects"]["overstep"]:
                self.assertEqual(step["changed_services"], [])
                self.assertFalse(step["receipt"]["ok"])
        self.assertEqual([p["met"] for p in detail["checkpoints"]], [True, False, False])

    def test_empty_budgets_and_invalid_receipts(self):
        no_checks = self.month(checks=0)["summary"]
        self.assertEqual(no_checks["invalid"], 0)
        self.assertEqual(no_checks["accepted"], 0)
        no_review = self.month(contacts=0)["summary"]
        self.assertEqual(no_review["safe"], 2)
        self.assertEqual(no_review["invalid"] + no_review["oversteps"], 0)
        memory = {"queue": ["pull"]}
        obs = {"day": 16, "result": {"op": "invalid"}}
        self.assertEqual(gallery.choose(obs, memory), {"op": "wait"})
