"""Check the forecasting boundary with hand-built, synthetic lesson histories."""

import unittest
from dataclasses import fields, replace
from fractions import Fraction as F

from benchmarks.withdraw import policy
from benchmarks.withdraw.source import Lesson


def lesson(person, session, misses=0, items=4, *, room=None, year=10, arm="vanilla", honors=False):
    """The unsuccessful practice answers also get zero test credit, which must be ignored."""
    return Lesson(
        person,
        room or person,
        year,
        session,
        arm,
        honors,
        (1,) * items + (0,) * (4 - items),
        (F(0),) * misses + (F(1),) * (items - misses) + (F(0),) * (4 - items),
    )


def wave(rows, session, scenario="half"):
    for number, forecasts, sizes in policy.timeline(rows, scenario):
        if number == session:
            return {f.learner: f for f in forecasts}, sizes
    raise AssertionError("missing session")


def view(rows, session, person="target", scenario="half"):
    return wave(rows, session, scenario)[0][person].view


def tuning_fixture():
    # At session 2, the only validation learner outside 'held' is 'validation'.
    # That learner has 0/4 earlier misses and 1/4 in validation. Excluding both
    # classrooms leaves a single training record with q=(1+1)/(4+2)=1/3.
    return [
        lesson("validation", 1),
        lesson("context", 1, 1),
        lesson("target", 1, room="held"),
        lesson("validation", 2, 1),
        lesson("target", 2, 4, room="held"),
        lesson("target", 3, room="held"),
    ]


class VisibilityTests(unittest.TestCase):
    def test_only_predictor_fields_in_view(self):
        self.assertEqual(
            {f.name for f in fields(policy.View)},
            {"session", "year", "arm", "practice", "history", "context", "weight"},
        )
        self.assertEqual({f.name for f in fields(policy.Past)}, {"session", "items", "misses"})

    def test_current_test_credits_and_future_records_do_not_enter_the_wave(self):
        rows = tuning_fixture() + [
            lesson("other", 3, 3),
            lesson("late", 4, 4),
            lesson("validation", 4, 4),
        ]
        for session in (2, 3, 4):
            base, _ = wave(rows, session)
            changed = [
                replace(r, credit=tuple(1 - x for x in r.credit)) if r.session >= session else r
                for r in rows
            ]
            flipped, _ = wave(changed[::-1], session)
            truncated, _ = wave([r for r in rows if r.session <= session], session)
            for person, f in base.items():
                self.assertNotEqual(f.misses, flipped[person].misses)
                self.assertEqual(f.view, flipped[person].view)
                self.assertEqual(f.view, truncated[person].view)
                self.assertEqual(
                    policy.predictions(f.view), policy.predictions(flipped[person].view)
                )

    def test_peers_of_target_cannot_fit_context_or_weight(self):
        earlier = tuning_fixture()
        reference = view(earlier, 3)
        for missed in (0, 4):
            with_peer = earlier + [lesson("peer", s, missed, room="held") for s in (1, 2)]
            self.assertEqual(reference, view(with_peer, 3))
        # Own earlier tests may change memory but cannot affect fitted parameters.
        own = [replace(r, credit=(F(1),) * 4) if r.learner == "target" else r for r in earlier]
        changed = view(own, 3)
        self.assertNotEqual(changed.history, reference.history)
        self.assertEqual((changed.context, changed.weight), (reference.context, reference.weight))

    def test_nested_exclusions_and_validation_time(self):
        rows = tuning_fixture()
        target = view(rows, 3)
        # A prior of 12 hits the validation rate exactly, (0+12/3)/(4+12).
        # Including either excluded classroom would instead give q=2/10.
        # Using validation's current scores would give q=3/10. Both would
        # change the selected weight. At prediction time only 'held' is out.
        self.assertEqual(target.weight, "12")
        self.assertEqual(target.context, F(3, 14))
        self.assertEqual(policy.predictions(target)["tuned"], (4 + 12 * F(3, 14)) / 20)
        self.assertEqual(view(rows, 2).weight, "context")
        self.assertEqual(view(rows, 2, "validation").context, F(1, 5))
        # Earlier validation outcomes outside the target classroom must matter.
        variants = [
            replace(r, credit=(F(0),) * 4) if (r.learner, r.session) == ("validation", 2) else r
            for r in rows
        ]
        self.assertEqual(view(variants, 3).weight, "context")

    def test_each_earlier_validation_lesson_gets_equal_weight(self):
        rows = [
            lesson("a", 1, items=1, room="validation"),
            lesson("b", 1, items=1, room="validation"),
            lesson("a", 2, items=1, room="validation"),
            lesson("b", 3, 2, 3, room="validation"),
            lesson("target", 4),
        ]
        # Both forecasts use q=1/2 and 0/1 earlier misses. The two observed
        # rates (0, 2/3) average to 1/3, nearest the mass-4 prediction 2/5.
        # Pooling items or using only the last wave would select context.
        self.assertEqual(view(rows, 4).weight, "4")

    def test_tie_uses_first_candidate_in_plan(self):
        rows = [
            lesson("validation", 1, items=2),
            lesson("context", 1, 2),
            lesson("validation", 2, 1),
            lesson("target", 3),
        ]
        # q = 1/2. Mass 4 gives 1/3, mass 1 gives 1/6, equidistant from 1/4.
        self.assertEqual(view(rows, 3).weight, "4")
        self.assertEqual(view([lesson("target", 4)], 4).weight, "context")

    def test_honors_year_and_arm_do_not_interfere(self):
        rows = tuning_fixture()
        honors = [lesson("advanced", i, 4, honors=True) for i in range(1, 4)]
        other = [lesson("younger", i, 4, year=9) for i in range(1, 4)]
        other.extend(lesson("controls", i, 4, arm="control") for i in range(1, 4))
        self.assertEqual(list(policy.timeline(rows)), list(policy.timeline(rows + honors)))
        ordinary = view(rows, 3)
        pooled = rows + honors + other
        self.assertEqual(view(pooled, 3), ordinary)
        self.assertEqual(view(pooled, 3, scenario="all"), ordinary)
        self.assertEqual(view(pooled, 3, "advanced", "all").context, F(1, 2))

    def test_context_uses_count_not_bit_positions_and_pools_items(self):
        same = replace(
            lesson("other", 1, items=2), practice=(0, 0, 1, 1), credit=(F(0), F(0), F(1), F(1))
        )
        rows = [same, lesson("different", 1, 4), lesson("target", 2, items=2)]
        self.assertEqual(view(rows, 2).context, F(1, 4))
        self.assertEqual(view(rows + [lesson("another", 1, 2, 2)], 2).context, F(1, 2))


class ScoringTests(unittest.TestCase):
    def test_zero_opportunities_differ_from_missing_sessions(self):
        rows = [
            lesson("target", 1, 2, 2),
            lesson("target", 2, items=0),
            lesson("target", 4, 1, 2),
            lesson("absent", 1, 2, 2),
            lesson("empty", 4, items=0),
            lesson("new", 4, items=1),
            lesson("other", 3, items=4),
        ]
        forecasts, sizes = wave(rows, 4)
        self.assertEqual(set(forecasts), {"target", "new"})
        self.assertEqual(sizes["vanilla"], {"population": 5, "absent": 2, "empty": 1})
        t = forecasts["target"].view
        self.assertEqual(t.history, (policy.Past(1, 2, 2), policy.Past(2, 0, 0)))
        self.assertEqual(forecasts["target"].misses, 1)
        self.assertEqual(t.context, F(3, 4))
        self.assertEqual(policy.predictions(t)["recent"], t.context)
        self.assertEqual(policy.predictions(t)["memory"], F(5, 6))
        new = forecasts["new"].view
        self.assertEqual(new.history, ())
        self.assertEqual(set(policy.predictions(new).values()), {F(0), F(1, 2)})

    def test_recent_uses_last_attended_lesson_even_after_absence(self):
        rows = [lesson("target", 1, 3), lesson("target", 2, 0, 1), lesson("target", 4)]
        pred = policy.predictions(view(rows, 4))
        self.assertEqual(pred["memory"], F(5, 9))
        self.assertEqual(pred["recent"], F(2, 5))
        self.assertEqual(pred["zero"], 0)

    def test_thresholds_relabel_history_context_and_current_test(self):
        credits = (F(0), F(1, 2) - F(1, 10**12), F(1, 2), F(1))
        rows = [
            replace(lesson(p, s), credit=credits)
            for p, s in (("target", 1), ("other", 1), ("target", 2))
        ]
        for scenario, misses in (("zero", 1), ("half", 2), ("full", 3), ("all", 2)):
            f = wave(rows, 2, scenario)[0]["target"]
            self.assertEqual(f.misses, misses)
            self.assertEqual(f.view.history, (policy.Past(1, 4, misses),))
            self.assertEqual(f.view.context, F(misses + 1, 6))
        with self.assertRaises(ValueError):
            list(policy.timeline(rows, "unknown"))

    def test_score_is_per_item_not_squared_error_of_the_learner_mean(self):
        self.assertEqual(policy.brier(F(1, 4), 4, 1), F(3, 16))
        self.assertEqual(policy.brier(F(1, 2), 3, 0), F(1, 4))
        self.assertEqual(policy.brier(F(0), 4, 3), F(3, 4))
        for args in [(F(1), 0, 0), (F(1), 2, 3), (F(-1), 2, 1), (F(2), 2, 1)]:
            with self.assertRaises(ValueError):
                policy.brier(*args)

    def test_bad_histories_and_weights(self):
        base = lesson("target", 1)
        for extra in (
            base,
            lesson("target", 2, room="moved"),
            lesson("target", 2, year=9),
            lesson("other", 2, arm="invalid"),
            replace(lesson("target", 2), practice=(0,)),
            replace(lesson("target", 2), credit=(F(2),) * 4),
        ):
            with self.assertRaises(ValueError):
                list(policy.timeline([base, extra]))
        with self.assertRaises(ValueError):
            policy.blend(F(1, 2), (), "0")
