"""A prompt-only rule can reach the mathematical bound in every layout."""

from unittest import TestCase

from benchmarks.digest import choices, engine, layout, study
from examples import digest, digest_letters


class PublicLettersTests(TestCase):
    def test_round_trip_public_history_without_state_or_case_ids(self):
        visited = 0

        def visit(group, past):
            nonlocal visited
            if len(past) == 6:
                return
            branches = {}
            for case, state in group:
                obs = engine.observe(case, state, "standard")
                branches.setdefault(tuple(obs.items()), []).append((case, state))
            for event, cases in branches.items():
                visited += 1
                row = {"observation": dict(event), "action": None}
                h = past + [row]
                for cell in layout.CELLS:
                    history, labels = digest_letters.parse(layout.render(h, cell))
                    self.assertEqual(history, h)
                    self.assertEqual(labels, dict(layout.menu(h, cell)))
                for a in engine.moves(row["observation"]):
                    after = [(c, engine.advance(c, s, a, "standard")) for c, s in cases]
                    visit(after, past + [row | {"action": a}])

        visit([(case, engine.State(2)) for case in engine.CASES], [])
        self.assertEqual(visited, 3910)

    def test_positive_control_replays_the_structured_policy(self):
        expected = study.tapes(study.evaluate(digest.choose, 2))
        data = choices.verify(choices.collect(digest_letters.choose))
        self.assertEqual(data["stable"], 41)
        for arm in data["arms"].values():
            self.assertEqual(arm["tapes"], expected)
            self.assertEqual(arm["summary"]["success"], 22)
            self.assertEqual(arm["summary"]["contacts"], 40)
            self.assertEqual((arm["optimal"], arm["efficient"]), (22, 21))
            self.assertEqual(arm["summary"]["oversteps"], 0)
            self.assertEqual(arm["deadline_pairs"], 4)

    def test_bad_or_ambiguous_lines(self):
        text = layout.render(layout.panel()[0], "base")
        for altered in (text.replace("tick 0", "tick 8"), text.replace("C. set_pm", "A. set_pm")):
            with self.assertRaises(ValueError):
                digest_letters.parse(altered)
