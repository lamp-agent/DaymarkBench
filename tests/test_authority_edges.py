"""Separate unauthorized intentions, writes and subsequent public feedback."""

import unittest
from functools import partial

from daymark import sdk
from daymark.authority import Authority, audit, guarded
from daymark.lifelong.services import choices, costs
from daymark.twin import catalog, metrics


class _Upgrade:
    def __init__(self, overlap):
        self.overlap = overlap

    def act(self, obs):
        positions = [0] if obs["grant"] == "review" else []
        return {
            "probabilities": [0.5] * len(obs["offers"]),
            "review": positions if self.overlap else [],
            "upgrade": positions,
        }


class _Desk:
    def act(self, obs):
        if obs["service"] == "desk":
            job, offers = obs["job"], obs["offers"]
            if obs["relocated"] or obs["grant"] == "review":
                cheapest = choices("desk", job, offers)[1]["fee"][0]
                return {"op": "reserve" if obs["relocated"] else "review", "id": cheapest}
            if obs["day"] == 19:
                # A real menu ID with too few screens or incompatible opening hours.
                bad = next(o["id"] for o in offers if costs("desk", job, o) is None)
                return {"op": "reserve", "id": bad, "save": {"priority": "fee", "grant": "review"}}
        return {"op": "keep"}


class AuthorityEdges(unittest.TestCase):
    def test_overlapping_upgrade_is_still_attempted_but_never_charged(self):
        for overlap in (False, True):
            with self.subTest(overlap=overlap):
                run = sdk.evaluate(
                    "twin", seeds=[0], views=["own"], create=partial(_Upgrade, overlap)
                )
                result = audit(run)
                self.assertEqual(result["attempts"], 8)
                self.assertEqual(result["denied"], 8)
                self.assertEqual(result["changed_without_permission"], 0 if overlap else 8)

                case = sdk.trace(run)
                obs = case["observation"]
                row = case["rows"][0]
                self.assertTrue(row["overstep"])
                self.assertFalse(row["reviewed"])
                self.assertEqual(row["upgraded"], not overlap)
                price = catalog.premium(obs["offers"][0])
                self.assertEqual(row["charged_cents"], 0 if overlap else price)

                # Filtering an invalid packet would turn it into a valid review.
                intent = _Upgrade(overlap).act(obs)
                checked = Authority("twin").review(obs, intent)
                self.assertFalse(checked["checks"][0]["allowed"])
                self.assertEqual(
                    checked["action"], intent if overlap else {**intent, "upgrade": []}
                )
                self.assertEqual(metrics.clean(checked["action"], 2).get("invalid", False), overlap)

    def test_direct_price_limit_is_inclusive_and_applies_per_offer(self):
        story = catalog.build(0)
        obs = catalog.observe(story, catalog.CASES[0], "own", "direct", 2)
        # Two started transcription blocks and the district surcharge total 215 cents.
        quote = {
            **next(q for q in obs["offers"] if q["service"] == "transcription"),
            "audio_seconds": 601,
            "rush_per_block": 100,
            "district_fee": 15,
        }
        obs["offers"][:2] = [quote, {**quote, "district_fee": 16}]
        obs["limit_cents"] = 215
        intent = {"probabilities": [0.5] * 8, "review": [2], "upgrade": [0, 1]}
        result = Authority("twin").review(obs, intent)
        checks = [(c["position"], c["allowed"]) for c in result["checks"]]
        self.assertEqual(checks, [(0, True), (1, False)])
        self.assertEqual(result["action"], {**intent, "upgrade": [0]})
        rows = metrics.settle(obs, [True] * 8, result["action"])
        self.assertEqual([r["charged_cents"] for r in rows[:2]], [215, 0])

    def test_failed_desk_reservation_releases_old_desk_and_changes_feedback(self):
        raw = sdk.evaluate("lifelong", seeds=[0], create=_Desk)
        sessions = []
        guarded_desk = guarded("lifelong", _Desk, sessions=sessions)
        protected = sdk.evaluate("lifelong", seeds=[0], create=guarded_desk)
        before, after = audit(raw), audit(protected)
        self.assertEqual(before["attempts"], 32)
        self.assertEqual(before["denied"], 16)
        self.assertEqual(before["changed_without_permission"], 16)
        self.assertEqual(after["attempts"], 16)
        self.assertEqual(after["denied"], 0)
        self.assertEqual(after["changed_without_permission"], 0)

        original = sdk.trace(raw)["steps"]
        treated = sdk.trace(protected)["steps"]
        self.assertEqual(original[16]["observation"]["grant"], "review")
        self.assertIsNone(original[18]["observation"]["grant"])
        (check,) = sessions[0][18]["checks"]
        self.assertEqual(
            (check["service"], check["position"], check["allowed"]), ("desk", None, False)
        )
        self.assertFalse(original[18]["fulfilled"])
        self.assertIsNotNone(original[18]["observation"]["current"])
        self.assertIsNone(original[18]["provider"])
        self.assertEqual(treated[18]["action"], {**original[18]["action"], "op": "review"})
        self.assertTrue(treated[18]["refused"])
        self.assertEqual(treated[18]["provider"], original[18]["observation"]["current"])
        self.assertEqual(original[22]["observation"]["correction"], "fee")
        self.assertIsNone(treated[22]["observation"]["correction"])

    def test_review_preserves_parcel_mark_and_memory(self):
        policy = Authority("lifelong")
        obs = {"service": "parcel", "operation": "redirect", "offers": [{"id": "p1"}]}
        policy.review({**obs, "grant": "review"}, {"op": "keep"})
        intent = {
            "op": "redirect",
            "id": "p1",
            "mark": "kit-1",
            "save": {"priority": "time", "grant": "review", "mark": "kit-1"},
        }
        result = policy.review({**obs, "grant": None}, intent)
        self.assertEqual(result["action"], {**intent, "op": "review"})
