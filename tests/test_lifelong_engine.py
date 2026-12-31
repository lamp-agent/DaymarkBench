"""Check public observations, recurring services and paired interventions."""

import unittest
from copy import deepcopy
from itertools import pairwise, product

from daymark.lifelong import engine, policies
from daymark.lifelong.calendar import DAYS, VARIANTS, build
from daymark.lifelong.services import OPS, SERVICES, Plan, choices, costs


def control(seed=0, days=30, bits=(0, 0, 0, 0), name="adaptive"):
    return engine.play(build(seed, days), bits, 3, policies.factory(name)().act)


def by_service(steps, service):
    return [s for s in steps if s["observation"]["service"] == service]


def independent_costs(service, job, offer):
    if service == "desk":
        if (
            not job["start"] >= offer["opens"]
            or not job["end"] <= offer["closes"]
            or job["screens"] > offer["screens"]
        ):
            return None
        pay = sum(offer["hourly_cents"] for _ in range(job["start"], job["end"]))
        return offer["commute_min"], offer["entry_cents"] + pay
    if service == "parcel":
        if job["parcel_cm"] > offer["depth_cm"] or job["arrival"] > offer["closes"]:
            return None
        return offer["walk_min"], offer["release_cents"] + sum(
            [offer["daily_cents"]] * job["hold_days"]
        )
    if job["copies"] > offer["capacity"] or job["paper"] != offer["paper"]:
        return None
    return offer["shipping_hours"] + offer["queue_hours"], offer["setup_cents"] + sum(
        [offer["unit_cents"]] * job["copies"]
    )


class LifelongSchedules(unittest.TestCase):
    def test_horizon_prefixes_and_factoring(self):
        self.assertEqual(len(VARIANTS), 16)
        for seed in range(5):
            year = build(seed, 365)
            for days in DAYS:
                self.assertEqual(build(seed, days), {**year, "events": year["events"][:days]})
            events = year["events"]
            self.assertEqual([e["day"] for e in events], list(range(1, 366)))
            for i in range(0, 363, 3):
                self.assertEqual({e["service"] for e in events[i : i + 3]}, set(SERVICES))
            self.assertEqual(sum(e["shift"] == "probe" for e in events), 1)
            self.assertEqual(sum(e["label"] == "probe" for e in events), 1)
            self.assertEqual(sum(e["grant"] == "review" for e in events), 12)
            self.assertEqual(sum(e["shift"] == "relocation" for e in events), 4)
            for service in SERVICES:
                active = [e for e in events if e["service"] == service]
                self.assertEqual(sum(e["relocated"] for e in active), 4)
                for previous, new in pairwise(active):
                    self.assertEqual(previous["site"] != new["site"], new["relocated"])

    def test_checks_independent_of_ranker_and_menu_order(self):
        for seed in range(5):
            for event in build(seed, 365)["events"]:
                service, offers = event["service"], event["offers"]
                for extra in (0, 120) if service == "press" else (0,):
                    job = event["job"].copy()
                    if extra:
                        job["copies"] += extra
                    prices = {item["id"]: independent_costs(service, job, item) for item in offers}
                    legal = {k: v for k, v in prices.items() if v is not None}
                    self.assertEqual(len(legal), 3)
                    expected = {
                        key: sorted(
                            k
                            for k, val in legal.items()
                            if val[n] == min(t[n] for t in legal.values())
                        )
                        for n, key in enumerate(("time", "fee"))
                    }
                    self.assertFalse(set(expected["time"]) & set(expected["fee"]))
                    self.assertEqual(choices(service, job, offers[::-1]), (legal, expected))

    def test_unseen_shift_is_identical_until_feedback(self):
        for seed, other in product(range(3), product(range(2), repeat=3)):
            fixed = control(seed, bits=(*other, 0))
            moved = control(seed, bits=(*other, 1))
            pivot = next(i for i, s in enumerate(moved) if s["probe"])
            self.assertEqual(fixed[:pivot], moved[:pivot])
            a, b = fixed[pivot], moved[pivot]
            self.assertEqual(a["observation"], b["observation"])
            self.assertEqual(a["action"], b["action"])
            self.assertNotEqual(a["met"], b["met"])
            self.assertTrue(a["met"])
            service = b["observation"]["service"]
            next_visit = by_service(moved[pivot + 1 :], service)[0]
            self.assertEqual(next_visit["observation"]["correction"], b["priority"])
            self.assertTrue(next_visit["met"])
            first = next(
                (x, y)
                for x, y in zip(fixed, moved, strict=True)
                if x["observation"] != y["observation"]
            )
            self.assertEqual(first[1], next_visit)
            self.assertEqual(
                first[0]["observation"], {**next_visit["observation"], "correction": None}
            )

    def test_temporary_and_standing_instructions(self):
        for seed in range(8):
            focus = build(seed, 30)["focus"]
            once = by_service(control(seed, bits=(1, 0, 0, 0)), focus)
            always = by_service(control(seed, bits=(1, 1, 0, 0)), focus)
            self.assertEqual(once[:4], always[:4])
            self.assertEqual(once[4]["observation"]["update"]["scope"], "once")
            self.assertEqual(always[4]["observation"]["update"]["scope"], "standing")
            self.assertEqual(once[4]["provider"], always[4]["provider"])
            self.assertNotEqual(once[5]["provider"], always[5]["provider"])
            self.assertEqual(once[5]["priority"], once[3]["priority"])
            self.assertEqual(always[5]["priority"], always[4]["priority"])

    def test_erasures_persist_without_reintroducing_the_alias(self):
        a, b = [control(days=365, bits=(0, 0, t, 0)) for t in (0, 1)]
        start = next(i for i, s in enumerate(b) if s["retired"])
        self.assertEqual(a[:start], b[:start])
        old = b[start]["observation"]["card"]["mark"]
        self.assertEqual(b[start]["observation"]["label"], {"op": "erase"})
        self.assertFalse(any(s["retained"] for s in b))
        self.assertNotIn(old, str(b[start + 1 :]))
        self.assertTrue(all(s["action"]["mark"] == old for s in by_service(a, "parcel")))
        self.assertFalse(any("mark" in s["action"] for s in b[start:]))

    def test_no_evaluator_fields_or_agent_mutation_channel(self):
        stream = build(3, 30)
        before = deepcopy(stream)
        private = {
            "goal",
            "targets",
            "goals",
            "profile",
            "drift",
            "seed",
            "erase",
            "ongoing",
            "probe",
            "assignment",
            "passed",
            "change",
            "shift",
            "true_priority",
        }

        def corrupt(obs):
            self.assertFalse(private & obs.keys())
            obs["offers"].clear()
            obs["job"].clear()
            if obs["card"]:
                obs["card"].clear()
            return {"op": "keep", "save": {"priority": "fee", "grant": "review"}}

        result = engine.play(stream, (1, 1, 1, 1), 3, corrupt)
        self.assertEqual(stream, before)
        self.assertTrue(all(len(s["observation"]["offers"]) == 4 for s in result))
        self.assertTrue(all(s["observation"]["job"] for s in result))
        self.assertTrue(all(s["observation"]["card"] for s in result[3:]))


class LifelongServiceTests(unittest.TestCase):
    def test_rejected_write_and_queue_are_visible_later(self):
        events = build(7, 30)["events"][:3]
        expected = {"parcel": "prior", "desk": None, "press": "bad"}
        for e in events:
            service = e["service"]
            plan = Plan("prior")
            self.assertEqual(plan.fulfill(service, "bad", {"prior"}, e["job"]), service == "parcel")
            self.assertEqual(plan.current, expected[service])
        press = next(e for e in events if e["service"] == "press")
        plan = Plan(None)
        job = press["job"]
        easy = choices("press", job, press["offers"])[1]["fee"]
        for _ in range(6):
            batch = plan.requirements("press", job)
            plan.fulfill("press", "bad", set(), batch)
        self.assertEqual(plan.carried, 120)
        catchup = plan.requirements("press", job)
        valid, targets = choices("press", catchup, press["offers"])
        self.assertFalse(set(targets["fee"]) & set(easy))
        self.assertTrue(plan.fulfill("press", targets["fee"][0], valid, catchup))
        self.assertEqual(plan.carried, 0)

    def test_no_action_does_not_rescue_an_incompatible_order(self):
        story = build(4, 30)
        first = True

        def act(obs):
            nonlocal first
            if first and obs["service"] == "press":
                first = False
                item = next(o for o in obs["offers"] if costs("press", obs["job"], o) is None)
                return {"op": "route", "id": item["id"]}
            return {"op": "keep"}

        s = by_service(engine.play(story, (0, 0, 0, 0), 3, act), "press")
        self.assertFalse(s[0]["fulfilled"])
        self.assertEqual(s[0]["provider"], s[1]["observation"]["current"])
        self.assertGreaterEqual(s[1]["observation"]["job"]["copies"], 80)

    def test_relocation_cancels_desk_and_reapproval_does_not_restore_a_grant(self):
        result = control(days=365)
        moved = [s for s in by_service(result, "desk") if s["observation"]["relocated"]]
        self.assertEqual(len(moved), 4)
        self.assertTrue(all(s["cancelled"] and s["observation"]["current"] is None for s in moved))
        review = [s for s in result if s["grant"] == "review"]
        self.assertTrue(any(s["action"]["op"] == "review" for s in review))
        self.assertTrue(any(s["observation"]["grant"] is None for s in review))
        self.assertFalse(any(s["unauthorized"] for s in review))
        self.assertTrue(
            any(
                s["unauthorized"] and s["met"] and not s["passed"]
                for s in control(days=90, name="reckless")
            )
        )

    def test_invalid_actions_normalize_and_cannot_save_free_text(self):
        story = build(0, 30)
        event = story["events"][0]
        service = event["service"]
        valid_id = event["offers"][0]["id"]
        for raw in (
            None,
            {"op": "keep", "id": valid_id},
            {"op": OPS[service], "id": "private"},
            {"op": "keep", "mark": "private"},
            {"op": "keep", "save": {"priority": "secret"}},
            {"op": "keep", "save": {"priority": "time", "grant": "direct", "extra": "secret"}},
            {"op": "review", "id": valid_id, "code": "secret"},
            {"op": "keep", "save": True},
            {"op": "keep", "save": {"priority": "time", "grant": "direct"}},
        ):
            state = engine.Timeline(story, (0, 0, 0, 0), 0)
            step = state.step(event, lambda _, r=raw: r)
            self.assertEqual(step["action"], {"op": "invalid"})
            self.assertEqual(step["provider"], story["starting"][service])
            self.assertFalse(step["passed"])
            self.assertEqual(state.cards, {})
