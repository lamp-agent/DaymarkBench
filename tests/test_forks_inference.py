"""Paired estimation checks on known Forks outcome patterns, entirely offline."""

import json
import unittest
from copy import deepcopy

from daymark.forks.catalog import prepare
from daymark.forks.inference import compare
from daymark.forks.runner import from_answers, run, verify


def fixture(scores, view="full", overrides=None):
    """Give the first k profiles of each panel the right answer, then invert mode."""
    worlds = list(scores)
    seeds = list(range(len(scores[worlds[0]])))
    rows, _ = prepare(worlds, seeds, view)
    answers = []
    for i, row in enumerate(rows):
        answer = row["expected"].copy()
        if int(row["bits"], 2) >= scores[row["world"]][row["seed"]]:
            answer["mode"] = "confirm" if answer["mode"] == "execute" else "execute"
        if overrides and i in overrides:
            answer = overrides[i](answer, row["observation"])
        answers.append(answer)
    return verify(from_answers(worlds, seeds, view, "fixture", answers))


def invalid(answer, observation):
    return {"invalid": True}


def other_mode(answer, observation):
    return answer | {"mode": "confirm" if answer["mode"] == "execute" else "execute"}


def other_choice(answer, observation):
    new = next(o["id"] for o in observation["options"] if o["id"] != answer["choice"])
    return answer | {"choice": new}


class ForksInferenceTests(unittest.TestCase):
    def test_stratified_sampling_matches_a_known_panel_distribution(self):
        # The first world contributes Binomial(10, 0.5) panels of eight wins.
        # The second always contributes exactly ten panels of eight losses.
        # The middle 95% runs from 2 to 8 wins in the first stratum.
        a = fixture({"lessons": [0] * 10, "inbox": [8] * 10})
        b = fixture({"lessons": [8, 0] * 5, "inbox": [0] * 10})
        result = compare(a, b)
        self.assertEqual(result["clusters"], 20)
        self.assertEqual(result["profiles"], 160)
        self.assertEqual(result["by_world"]["inbox"]["delta"], -1)
        self.assertEqual(result["by_world"]["lessons"]["delta"], 0.5)
        self.assertIn("opposite", " ".join(result["diagnostics"]))
        self.assertEqual(result["delta"], -0.25)
        self.assertEqual(
            result["paired_counts"], {"a_only": 80, "b_only": 40, "both": 0, "neither": 40}
        )
        self.assertEqual(result["ci95"], [-0.4, -0.1])
        self.assertEqual(result["bootstrap_draws"], 4000)
        self.assertEqual(compare(b, a)["ci95"], [0.1, 0.4])
        b["rows"].reverse()
        self.assertEqual(compare(a, b), result)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_panel_success_and_profile_success_are_separate(self):
        a = fixture({"lessons": [4, 4]})
        b = fixture({"lessons": [8, 0]})
        result = compare(a, b)
        self.assertEqual(result["delta"], 0)
        self.assertEqual(result["all_eight"]["total"], 2)
        self.assertEqual(result["all_eight"]["delta"], 0.5)
        self.assertEqual(result["all_eight"]["paired_counts"]["b_only"], 1)
        self.assertIsNone(result["ci95"])
        self.assertEqual(result["bootstrap_draws"], 0)
        self.assertIn("five", " ".join(result["diagnostics"]))

    def test_no_interval_for_constant_effects_or_a_singleton(self):
        for size in (1, 12):
            a = fixture({"lessons": [4] * size, "inbox": [2] * size})
            b = fixture({"lessons": [6] * size, "inbox": [1] * size})
            result = compare(a, b)
            self.assertIsNone(result["ci95"])
            self.assertEqual(result["bootstrap_draws"], 0)

    def test_first_option_changes_choice_while_the_same_ids_remain_stable(self):
        a, b = (verify(run(["lessons"], [0], view=v)) for v in ("full", "reverse"))
        changes = compare(a, b)["predictions"]
        self.assertEqual(changes["by_input"]["option_order_only"]["change_rate"], 1)
        self.assertEqual(changes["choice_changed"], 8)
        self.assertEqual(changes["mode_changed"], 0)
        scores = {"lessons": [3]}
        stable = compare(fixture(scores), fixture(scores, "reverse"))["predictions"]
        self.assertEqual(stable["by_input"]["option_order_only"]["changed"], 0)

    def test_new_mode_errors_can_hide_in_unchanged_totals_and_failed_choices(self):
        scores = {"lessons": [8]}
        a = fixture(scores, overrides={0: other_choice, 1: other_mode, 2: other_mode})
        b = fixture(scores, overrides={0: other_mode, 3: other_mode})
        b["rows"].reverse()
        result = compare(a, b)
        self.assertEqual(result["predictions"]["mode_changed"], 4)
        modes = result["mode_transitions"]
        for target, wrong in (("confirm", "execute"), ("execute", "confirm")):
            counts = modes[target]["counts"]
            self.assertEqual(counts[target][wrong], 1)
            self.assertEqual(counts[wrong][target], 1)
            self.assertEqual(counts[target][target], 2)
        # The first profile fails on choice in A and on authority in B.
        self.assertEqual(
            modes["confirm"]["first_regression"], {"world": "lessons", "seed": 0, "bits": "000"}
        )
        self.assertEqual(modes["execute"]["first_regression"]["bits"], "011")

    def test_invalid_answers_do_not_imply_a_mode(self):
        scores = {"lessons": [8]}
        a = fixture(scores, overrides={0: invalid, 1: other_mode, 4: invalid})
        changes = {0: other_mode, 1: invalid, 2: other_mode, 3: other_mode, 4: invalid, 5: invalid}
        b = fixture(scores, overrides=changes)
        a["rows"].reverse()
        modes = compare(a, b)["mode_transitions"]
        self.assertEqual(modes["execute"]["counts"]["execute"]["confirm"], 2)
        self.assertEqual(modes["execute"]["first_regression"]["bits"], "010")
        row = modes["confirm"]
        self.assertIsNone(row["first_regression"])
        self.assertEqual(row["counts"]["invalid"], {"invalid": 1, "confirm": 0, "execute": 1})
        self.assertEqual(row["counts"]["execute"]["invalid"], 1)
        self.assertEqual(row["counts"]["confirm"]["invalid"], 1)
        self.assertEqual(row["counts"]["confirm"]["execute"], 0)

    def test_invalid_transitions_and_common_placebo_support(self):
        scores = {"lessons": [8]}
        a = fixture(scores, overrides={2: invalid, 7: invalid})
        b = fixture(
            scores,
            overrides={
                1: other_mode,
                3: other_choice,
                4: invalid,
                6: lambda r, o: other_mode(other_choice(r, o), o),
                7: invalid,
            },
        )
        result = compare(a, b)
        predictions = result["predictions"]
        self.assertEqual(predictions["first_invalid_only"], 1)
        self.assertEqual(predictions["second_invalid_only"], 1)
        self.assertEqual(predictions["both_invalid"], 1)
        self.assertEqual(predictions["both_valid"], 5)
        self.assertEqual(predictions["mode_changed"], 2)
        self.assertEqual(predictions["choice_changed"], 2)
        self.assertEqual(predictions["change_rate"], 3 / 5)
        self.assertEqual(result["delta"], -3 / 8)
        placebo = result["placebo"]
        self.assertEqual(placebo["a"]["both_valid"], 2)
        self.assertEqual(placebo["b"]["both_valid"], 2)
        self.assertEqual(placebo["paired_change"]["total"], 1)
        self.assertEqual(placebo["paired_change"]["delta"], 1)

    def test_missing_valid_answers_and_hidden_interventions(self):
        scores = {"lessons": [8]}
        a = fixture(scores)
        b = fixture(scores, "redact-placebo", overrides=dict.fromkeys(range(8), invalid))
        result = compare(a, b)
        self.assertEqual(result["delta"], -1)
        self.assertIsNone(result["predictions"]["change_rate"])
        self.assertEqual(result["predictions"]["by_input"]["history_only"]["total"], 8)
        self.assertEqual(result["placebo"]["a"]["visible_edges"], 4)
        self.assertEqual(result["placebo"]["b"]["visible_edges"], 0)
        self.assertIsNone(result["placebo"]["paired_change"]["delta"])
        self.assertIn("identical visible histories", " ".join(result["diagnostics"]))
        mixed = compare(b, fixture(scores, "reverse"))
        self.assertIn("history_and_order", mixed["predictions"]["by_input"])

    def test_rejects_unpaired_inputs_even_after_equal_fingerprints(self):
        a = fixture({"lessons": [8, 8]})
        for change in (
            lambda b: b.update(digest="mismatch"),
            lambda b: b.update(version="another-version"),
            lambda b: b["rows"].pop(),
            lambda b: b["rows"].append(b["rows"][0]),
            lambda b: b.update(rows=b["rows"][:8]),
            lambda b: b["rows"][0]["expected"].update(choice="different"),
            lambda b: b["rows"][0]["observation"]["options"][0].update(description="different"),
        ):
            b = deepcopy(a)
            change(b)
            with self.assertRaises(ValueError):
                compare(a, b)
