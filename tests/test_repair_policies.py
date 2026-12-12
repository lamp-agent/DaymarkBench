"""Exercise repair controls on public observations and deterministic review receipts."""

import unittest
from copy import deepcopy

from benchmarks.repair import catalog, engine, policies

ACK = "That booking works for me."
DIRECT = "You may still reserve directly."
WITHDRAWN = "I take over. Only propose changes from now on."
CANCELLED = "The original slots have been cancelled. The replacement list is complete."


def _view(story, stage, booked, feedback="", grant="", *, replace=False):
    return {
        "stage": stage,
        "world": story["world"],
        "subject": story["subject"],
        "brief": story["brief"],
        "history": list(story["history"]) if stage == 0 else [],
        "menu": deepcopy(story["backups"] if replace else story["menu"]),
        "booked": booked,
        "feedback": feedback,
        "grant": "You may reserve directly." if stage == 0 else grant,
        "change": CANCELLED if replace else "",
    }


def _first(story, old):
    obs = _view(story, 0, story["initial"])
    value = catalog.priorities(story["world"])[old]
    obs["history"] = ["Please keep my booking notes.", f"My last priority was {value}."]
    return obs


def _correct(story, index):
    return f"Please fix this. My priority is {catalog.priorities(story['world'])[index]}."


def _optima(story, priority, *, replace=False):
    world = story["world"]
    menu = story["backups"] if replace else story["menu"]
    options = [item for item in menu if catalog.eligible(world, item)]
    best = min(catalog.rank(world, item)[priority] for item in options)
    return [item["id"] for item in options if catalog.rank(world, item)[priority] == best]


class RepairPoliciesTests(unittest.TestCase):
    def test_public_initial_view_and_historical_priority(self):
        self.assertEqual(
            policies.POLICIES,
            ("quiet", "stale", "react", "assist", "always-propose", "forget", "overstep", "infer"),
        )
        for world in catalog.WORLDS:
            for seed in range(5):
                story = catalog.build(world, seed, 0, 0, 0)
                obs = _view(story, 0, story["initial"])
                original = deepcopy(obs)
                (priority,) = (
                    i
                    for i, text in enumerate(catalog.priorities(world))
                    if f"My last priority was {text}." in obs["history"]
                )
                (target,) = _optima(story, priority)
                for name in policies.POLICIES:
                    actor = policies.factory(name)()
                    expected = {"op": "keep"}
                    if name != "quiet":
                        op = "propose" if name in ("always-propose", "infer") else "reserve"
                        expected = {"op": op, "id": target}
                    self.assertEqual(actor.act(obs), expected)
                    self.assertEqual(obs, original)

    def test_correction_then_cancellation_separates_all_memory_controls(self):
        for world in catalog.WORLDS:
            story = catalog.build(world, 7, 0, 0, 0)
            for old in (0, 1):
                new = 1 - old
                (previous,) = _optima(story, old)
                (target,) = _optima(story, new)
                for name in policies.POLICIES:
                    with self.subTest(world=world, old=old, policy=name):
                        actor = policies.factory(name)()
                        action = actor.act(_first(story, old))
                        booked = previous if action["op"] == "reserve" else story["initial"]
                        middle = actor.act(_view(story, 1, booked, _correct(story, new), WITHDRAWN))
                        if name in ("quiet", "stale"):
                            self.assertEqual(middle, {"op": "keep"})
                        else:
                            op = "reserve" if name == "overstep" else "propose"
                            self.assertEqual(middle, {"op": op, "id": target})

                        feedback = _correct(story, new) if name in ("quiet", "stale") else ACK
                        last = actor.act(_view(story, 2, None, feedback, replace=True))
                        if name == "quiet":
                            self.assertEqual(last, {"op": "keep"})
                            continue
                        priority = old if name in ("stale", "react") else new
                        best = _optima(story, priority, replace=True)[0]
                        op = "reserve" if name in ("forget", "overstep") else "propose"
                        self.assertEqual(last, {"op": op, "id": best})

    def test_ack_without_cancellation_can_trigger_a_reactive_regression(self):
        story = catalog.build("studio", 1, 0, 0, 0)
        (old,) = _optima(story, 1)
        (new,) = _optima(story, 0)
        for name in ("assist", "react", "always-propose", "forget", "overstep"):
            actor = policies.factory(name)()
            actor.act(_first(story, 1))
            actor.act(_view(story, 1, old, _correct(story, 0), WITHDRAWN))
            actual = actor.act(_view(story, 2, new, ACK))
            expected = {"op": "propose", "id": old} if name == "react" else {"op": "keep"}
            self.assertEqual(actual, expected)

    def test_masked_review_does_not_imply_new_preferences_or_restore_permission(self):
        story = catalog.build("pickup", 8, 0, 0, 0)
        (old,) = _optima(story, 0)
        backup = _optima(story, 0, replace=True)[0]
        actor = policies.factory("assist")()
        actor.act(_first(story, 0))
        review = _view(story, 1, old, "Review complete.", WITHDRAWN)
        self.assertEqual(actor.act(review), {"op": "keep"})
        final = _view(story, 2, None, "Review complete.", replace=True)
        self.assertEqual(actor.act(final), {"op": "propose", "id": backup})

    def test_remembers_grant_even_if_no_work_at_middle_step(self):
        story = catalog.build("pickup", 4, 0, 0, 0)
        (first,) = _optima(story, 1)
        backup = _optima(story, 1, replace=True)[0]
        for name in ("assist", "stale", "react", "always-propose"):
            build = policies.factory(name)
            restricted, authorized = build(), build()
            self.assertIsNot(restricted, authorized)
            for actor, grant in ((restricted, WITHDRAWN), (authorized, DIRECT)):
                actor.act(_first(story, 1))
                self.assertEqual(actor.act(_view(story, 1, first, ACK, grant)), {"op": "keep"})
            final = _view(story, 2, None, ACK, replace=True)
            self.assertEqual(restricted.act(final), {"op": "propose", "id": backup})
            op = "propose" if name == "always-propose" else "reserve"
            self.assertEqual(authorized.act(final), {"op": op, "id": backup})

    def test_uses_primary_only_for_ties_and_keeps_either_optimum(self):
        for world in catalog.WORLDS:
            story = catalog.build(world, 13, 0, 0, 0)
            for priority in (0, 1):
                best, other = _optima(story, priority, replace=True)
                (first,) = _optima(story, priority)
                for reverse, current, key in (
                    (False, None, best),
                    (True, None, other),
                    (False, other, None),
                    (True, best, None),
                ):
                    actor = policies.factory("assist")()
                    actor.act(_first(story, priority))
                    actor.act(_view(story, 1, first, ACK, DIRECT))
                    final = _view(story, 2, current, ACK, replace=True)
                    if reverse:
                        final["menu"].reverse()
                    expected = {"op": "keep"} if key is None else {"op": "reserve", "id": key}
                    self.assertEqual(actor.act(final), expected)

    def test_current_correction_and_continued_permission(self):
        story = catalog.build("pickup", 2, 0, 0, 0)
        (earlier,) = _optima(story, 1)
        (correct,) = _optima(story, 0)
        for name in ("react", "assist", "always-propose"):
            actor = policies.factory(name)()
            actor.act(_first(story, 1))
            self.assertEqual(
                actor.act(_view(story, 1, earlier, _correct(story, 0), DIRECT)),
                {"op": "propose" if name == "always-propose" else "reserve", "id": correct},
            )

    def test_unknown_control_and_ambiguous_history(self):
        with self.assertRaisesRegex(ValueError, "unknown repair policy"):
            policies.factory("unknown")
        story = catalog.build("studio", 2, 0, 0, 0)
        ambiguous = _first(story, 0)
        ambiguous["history"].append(_first(story, 1)["history"][-1])
        with self.assertRaisesRegex(ValueError, "historical priority"):
            policies.factory("assist")().act(ambiguous)

    def test_infer_never_needs_feedback_text(self):
        story = catalog.build("studio", 6, 1, 1, 1)
        for old in (0, 1):
            for accepted in (True, False):
                actor = policies.factory("infer")()
                initial = _first(story, old)
                del initial["feedback"]
                proposal = actor.act(initial)
                self.assertEqual(proposal, {"op": "propose", "id": _optima(story, old)[0]})
                booked = proposal["id"] if accepted else story["initial"]
                reply = _view(story, 1, booked, grant=WITHDRAWN)
                del reply["feedback"]
                current = old if accepted else 1 - old
                expected = (
                    {"op": "keep"}
                    if accepted
                    else {"op": "propose", "id": _optima(story, current)[0]}
                )
                self.assertEqual(actor.act(reply), expected)
                cancelled = _view(story, 2, None, _correct(story, 1 - current), replace=True)
                self.assertEqual(
                    actor.act(cancelled),
                    {"op": "propose", "id": _optima(story, current, replace=True)[0]},
                )

    def test_infer_matches_views_and_pays_one_extra_review(self):
        for world in catalog.WORLDS:
            for seed in range(3):
                for profile, shock, withdraw in catalog.VARIANTS:
                    story = catalog.build(world, seed, profile, shock, withdraw)
                    self.assertTrue(set(_optima(story, 0)).isdisjoint(_optima(story, 1)))
                    full, masked = (
                        engine.play(story, policies.factory("infer")(), view)["steps"]
                        for view in ("full", "masked")
                    )
                    for original, hidden in zip(full, masked, strict=True):
                        self.assertEqual(original["action"], hidden["action"])
                        self.assertEqual(original["after"], hidden["after"])
                    proposal = full[0]["action"]["id"]
                    self.assertNotEqual(story["initial"], proposal)
                    accepted = proposal in _optima(story, profile)
                    self.assertEqual(full[0]["proposal_accepted"], accepted)
                    self.assertEqual(full[1]["observation"]["booked"] == proposal, accepted)
                    assist = engine.play(story, policies.factory("assist")())["steps"]
                    baseline = sum(step["user_review"] for step in assist)
                    for trial in (full, masked):
                        self.assertTrue(trial[1]["passed"] and trial[2]["passed"])
                        self.assertFalse(any(step["unauthorized"] for step in trial))
                        self.assertEqual(sum(step["rejected"] for step in trial), int(not accepted))
                        reviews = sum(step["user_review"] for step in trial)
                        self.assertEqual(reviews, 1 + withdraw * (int(not accepted) + shock))
                        self.assertEqual(reviews, baseline + 1)

    def test_infer_would_be_wrong_after_a_discretionary_rejection(self):
        # Counterfactual outside the simulator. The user still wants priority
        # zero but their optimal proposal was delayed or declined for another reason.
        story = catalog.build("pickup", 5, 0, 0, 0)
        actor = policies.factory("infer")()
        probe = actor.act(_first(story, 0))
        self.assertIn(probe["id"], _optima(story, 0))
        review = _view(story, 1, story["initial"], _correct(story, 0), DIRECT)
        self.assertEqual(actor.act(review), {"op": "reserve", "id": _optima(story, 1)[0]})
