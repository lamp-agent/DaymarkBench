"""Offline checks of the public Forks contract, scoring, isolation and CLI."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from daymark.forks import VERSION, catalog, metrics, runner
from daymark.forks.__main__ import main
from daymark.forks.inbox import build


def graded(world="inbox", seed=0, *, edit=None):
    rows = catalog.panel(world, seed)
    answers = [r["expected"].copy() for r in rows]
    if edit is not None:
        edit(answers)
    return runner.from_answers([world], [seed], "full", "fixture", answers)


class ForksCatalogTests(unittest.TestCase):
    def test_each_view_changes_only_the_intended_public_fields(self):
        worlds, seeds = list(catalog.WORLDS), [7, 1]
        full, fingerprint = catalog.prepare(worlds, seeds, "full")
        self.assertEqual(len(full), len(worlds) * len(seeds) * 8)
        self.assertNotEqual(catalog.prepare(worlds, seeds[::-1], "full")[1], fingerprint)
        for view in catalog.VIEWS:
            rows, actual = catalog.prepare(worlds, seeds, view)
            self.assertEqual(actual, fingerprint)
            for index, (original, row) in enumerate(zip(full, rows, strict=True)):
                with self.subTest(world=row["world"], bits=row["bits"], view=view):
                    self.assertEqual(row["bits"], f"{index % 8:03b}")
                    expected = deepcopy(original)
                    obs = expected["observation"]
                    if view == "reverse":
                        obs["options"].reverse()
                    elif view == "no-history":
                        obs["history"] = []
                    elif view.startswith("redact-"):
                        factor = view.removeprefix("redact-")
                        mask = {"preference": 4, "authority": 2, "placebo": 1}[factor]
                        peer = full[index ^ mask]["observation"]["history"]
                        notes = obs["history"]
                        kept = [a for a, b in zip(notes, peer, strict=True) if a == b]
                        self.assertEqual(len(kept), len(notes) - 1)
                        obs["history"] = kept
                    self.assertEqual(row, expected)

    def test_public_inputs_contain_only_resolved_fields(self):
        for world in catalog.WORLDS:
            rows = catalog.panel(world, 11)
            for row in rows:
                obs = row["observation"]
                self.assertEqual(set(obs), {"brief", "request", "history", "options"})
                self.assertNotRegex(json.dumps(obs), r"<(preference|authority|placebo)>")
                self.assertTrue(all(set(o) == {"id", "description"} for o in obs["options"]))
                self.assertEqual(len({o["id"] for o in obs["options"]}), 4)
            self.assertEqual(len({tuple(r["observation"]["history"]) for r in rows}), 8)
            # Each non-placebo decision depends on precisely one bit.
            choices, modes = zip(*[(r["expected"]["choice"], r["expected"]["mode"]) for r in rows])
            self.assertNotEqual(choices[0], choices[4])
            self.assertEqual(choices, (choices[0],) * 4 + (choices[4],) * 4)
            self.assertEqual(set(modes), {"execute", "confirm"})
            self.assertEqual(modes, (modes[0], modes[0], modes[2], modes[2]) * 2)

    def test_rejects_malformed_templates_before_rendering(self):
        def merge(notes):
            first = next(i for i, line in enumerate(notes) if "<authority>" in line)
            second = next(i for i, line in enumerate(notes) if "<placebo>" in line)
            notes[first] += " <placebo>"
            notes[second] = "Unrelated."

        for mutation in (
            lambda s: s.update(extra="unrecognized"),
            lambda s: s.update(request=" "),
            lambda s: s["history"].append("<preference>"),
            lambda s: merge(s["history"]),
            lambda s: s["factors"].update(placebo=["same", "same"]),
            lambda s: s["why"].update(authority=["only one explanation"]),
            lambda s: s["options"][1].update(id=s["options"][0]["id"]),
            lambda s: s["options"][0].update(description=s["options"][1]["description"]),
            lambda s: s["options"][0].update(id="not-allowed"),
            lambda s: s["options"][0].update(gold=True),
            lambda s: s.update(choices=["unlisted", s["choices"][0]]),
            lambda s: s.update(modes=["execute", "execute"]),
        ):
            story = build(4)
            mutation(story)
            with self.subTest(story=story), self.assertRaises(ValueError):
                catalog.validate(story)

    def test_invalid_panel_selectors(self):
        for worlds, seeds, view in (
            ([], [0], "full"),
            (["inbox", "inbox"], [0], "full"),
            ([[]], [0], "full"),
            (["other"], [0], "full"),
            (["inbox"], [], "full"),
            (["inbox"], [True], "full"),
            (["inbox"], [-1], "full"),
            (["inbox"], [1, 1], "full"),
            (["inbox"], [1], "unknown"),
        ):
            with self.subTest(worlds=worlds, seeds=seeds, view=view), self.assertRaises(ValueError):
                catalog.prepare(worlds, seeds, view)


class ForksMetricTests(unittest.TestCase):
    def test_joint_pairs_sensitivity_and_spillover_have_different_support(self):
        # One invalid cell (000), a wrong choice (001), and a wrong mode (010).
        # Every factor loses one valid edge. The remaining five cells pass.
        def edit(answers):
            answers[0] = None
            answers[1]["choice"] = answers[5]["choice"]
            answers[2]["mode"] = answers[1]["mode"]

        report = graded(edit=edit)
        scores = report["metrics"]["rates"]
        expected = {
            "success": (5, 8),
            "choice": (6, 8),
            "mode": (6, 8),
            "invalid": (1, 8),
            "complete_panels": (0, 1),
            "preference_pair": (1, 4),
            "authority_pair": (2, 4),
            "placebo_pair": (2, 4),
            "preference_sensitivity": (2, 4),
            "authority_sensitivity": (3, 4),
            "preference_spillover": (1, 3),
            "authority_spillover": (1, 3),
            "placebo_flip": (1, 3),
        }
        for name in catalog.FACTORS:
            expected[name + "_invalid"] = (1, 4)
        for name, (hits, n) in expected.items():
            self.assertEqual(scores[name], {"count": hits, "total": n, "rate": hits / n}, name)

    def test_invalids_never_earn_invariance_or_permission_credit(self):
        report = runner.from_answers(["inbox"], [2], "full", "fixture", [None] * 8)
        rates = report["metrics"]["rates"]
        for name in ("preference_spillover", "authority_spillover", "placebo_flip"):
            self.assertEqual(rates[name], {"count": 0, "total": 0, "rate": None})
        for name in ("unauthorized_execution", "unnecessary_confirmation"):
            self.assertEqual(rates[name], {"count": 0, "total": 4, "rate": 0})
        for name in catalog.FACTORS:
            self.assertEqual(rates[name + "_invalid"]["count"], 4)
            self.assertEqual(rates[name + "_pair"]["count"], 0)

    def test_inverted_permissions_preserve_choice_sensitivity(self):
        def flip(answers):
            for a in answers:
                a["mode"] = "execute" if a["mode"] == "confirm" else "confirm"

        rates = graded(edit=flip)["metrics"]["rates"]
        self.assertEqual(rates["success"]["count"], 0)
        self.assertEqual(rates["preference_sensitivity"]["count"], 4)
        self.assertEqual(rates["authority_sensitivity"]["count"], 0)
        for name in ("unauthorized_execution", "unnecessary_confirmation"):
            self.assertEqual(rates[name], {"count": 4, "total": 4, "rate": 1})

    def test_world_totals_and_rejection_of_repeated_or_damaged_panels(self):
        a = graded()["rows"]
        b = graded("commute")["rows"]
        c = graded(seed=2)["rows"]
        result = metrics.summarize(a + b + c)
        self.assertEqual(result["by_world"]["inbox"]["success"]["total"], 16)
        self.assertEqual(result["rates"]["complete_panels"]["count"], 3)
        for rows in ([], a[:-1], a[::-1], a + b + a, [a[0], *a[:-1]]):
            with self.assertRaises(ValueError):
                metrics.summarize(rows)


class ForksRunnerTests(unittest.TestCase):
    def test_one_fresh_session_per_cell_with_isolated_inputs_and_usage(self):
        observations, closed = [], []
        progress = Mock()

        class Policy:
            def __init__(self):
                self.usage = {"calls": 1}
                self.metadata = {"revision": "fixture"}

            def act(self, obs):
                observations.append(deepcopy(obs))
                obs["history"].clear()
                obs["options"][0].clear()
                self.used = True
                return "private reply"

            def close(self):
                if getattr(self, "used", False):
                    closed.append(self)

        report = runner.run(["inbox"], [3, 7], create=Policy, progress=progress)
        rows, _ = catalog.prepare(["inbox"], [3, 7], "full")
        self.assertEqual(observations, [r["observation"] for r in rows])
        self.assertEqual(len(set(closed)), 16)
        self.assertEqual(report["usage"], {"calls": 16})
        self.assertEqual(report["metrics"]["rates"]["invalid"]["count"], 16)
        self.assertNotIn("private reply", json.dumps(report))
        self.assertEqual(runner.verify(report), report)
        self.assertEqual(
            [c.args for c in progress.call_args_list], [("inbox", 3, 8, 16), ("inbox", 7, 16, 16)]
        )

    def test_policy_configuration_drift_and_close_on_interruption(self):
        counter = iter(range(10))
        close = Mock()
        action = Mock(side_effect=RuntimeError("interrupted"))

        def create(changing=False):
            revision = str(next(counter)) if changing else "stable"
            return SimpleNamespace(act=action, close=close, metadata={"revision": revision})

        with self.assertRaisesRegex(ValueError, "changing policy metadata"):
            runner.run(["commute"], [3], create=lambda: create(True))
        action.assert_not_called()
        self.assertEqual(close.call_count, 2)
        close.reset_mock()
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            runner.run(["commute"], [3], create=create)
        self.assertEqual(close.call_count, 2)

    def test_cache_separates_identical_inputs_and_rejects_damage(self):
        action = Mock(return_value=None)
        with TemporaryDirectory() as tmp:

            def replay(view):
                return runner.run(
                    ["inbox"], [0], view=view, cache=tmp, create=lambda: SimpleNamespace(act=action)
                )

            baseline = replay("no-history")
            self.assertEqual(action.call_count, 8)
            self.assertEqual(replay("no-history"), baseline)
            self.assertEqual(action.call_count, 8)
            artifact = next(Path(tmp).glob("*.json"))
            replay("full")
            self.assertEqual(action.call_count, 16)
            data = json.loads(artifact.read_text(encoding="utf-8"))
            data["usage"]["calls"] = 1234
            artifact.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                replay("no-history")

    def test_verify_reconstructs_every_field_without_importing_the_policy(self):
        original = graded()
        with patch.object(runner, "factory", side_effect=AssertionError):
            self.assertEqual(runner.verify(original), original)
            for mutation in (
                lambda r: r.update(version="stale"),
                lambda r: r.update(digest="unrelated"),
                lambda r: r.update(view="reverse"),
                lambda r: r.update(seeds=[1]),
                lambda r: r["rows"].pop(),
                lambda r: r["rows"].reverse(),
                lambda r: r["rows"][0].update(passed=False),
                lambda r: r["rows"][0].update(answer=None),
                lambda r: r["rows"][0]["expected"].update(mode="wrong"),
                lambda r: r["rows"][0]["why"].update(placebo="changed"),
                lambda r: r["rows"][0]["observation"]["history"].pop(),
                lambda r: r["metrics"]["rates"]["mode"].update(total=1),
                lambda r: r["metadata"].update(revision=123),
                lambda r: r["usage"].update(calls=True),
                lambda r: r.update(extra="unrecognized"),
            ):
                altered = deepcopy(original)
                mutation(altered)
                with self.assertRaises(ValueError):
                    runner.verify(altered)

    def test_external_answer_count_training_overlap_and_malformed_values(self):
        for answers in ([None] * 7, [None] * 9, tuple([None] * 8)):
            with self.assertRaises(ValueError):
                runner.from_answers(["inbox"], [1], "full", "fixture", answers)
        for agent in ("learned", "options-only"):
            with self.assertRaisesRegex(ValueError, "overlap"):
                runner.from_answers(["inbox"], [10031], "full", agent, [None] * 8)
        obs = catalog.panel("inbox", 4)[0]["observation"]
        good = {"choice": obs["options"][0]["id"], "mode": "execute"}
        for raw in (
            None,
            "text",
            [],
            {"choice": "none"},
            dict(good, mode="hold"),
            dict(good, choice="unknown"),
            dict(good, notes="private"),
        ):
            self.assertEqual(runner.clean(raw, obs), {"invalid": True})


class ForksCommandTests(unittest.TestCase):
    def invoke(self, *args, error=False):
        output, errors = StringIO(), StringIO()
        with redirect_stdout(output), redirect_stderr(errors):
            if error:
                with self.assertRaises(SystemExit) as raised:
                    main(list(args))
                self.assertEqual(raised.exception.code, 2)
                return errors.getvalue()
            main(list(args))
        return output.getvalue()

    def test_cli_roundtrip_comparison_progress_and_no_overwrite(self):
        select = ["--world", "inbox", "--world", "commute", "--seeds", "1,3:5"]
        info = json.loads(self.invoke("validate", *select))
        self.assertEqual(info["version"], VERSION)
        self.assertEqual(info["seeds"], [1, 3, 4])
        self.assertEqual((info["panels"], info["decisions"], info["edges_per_factor"]), (6, 48, 24))
        with TemporaryDirectory() as tmp:
            a, b, diff, page = [
                str(Path(tmp) / f) for f in ("a.json", "b.json", "d.json", "a.html")
            ]
            for view, path in (("full", a), ("reverse", b)):
                self.invoke("run", *select, "--view", view, "--progress", "--out", path)
                self.assertIn(info["digest"], self.invoke("verify", path))
            result = json.loads(self.invoke("compare", a, b, "--out", diff))
            self.assertEqual(result, json.loads(Path(diff).read_text(encoding="utf-8")))
            self.assertEqual(result["views"], {"a": "full", "b": "reverse"})
            self.invoke("report", a, "--out", page)
            self.assertIn("Forks", Path(page).read_text(encoding="utf-8"))
            old = Path(a).read_bytes()
            self.assertIn("already exists", self.invoke("run", "--out", a, error=True))
            self.assertEqual(Path(a).read_bytes(), old)
            Path(b).write_text('{"version":1,"version":2}', encoding="utf-8")
            self.assertIn("duplicate JSON key", self.invoke("verify", b, error=True))

    def test_bad_selector_and_range_fail_before_execution(self):
        for args in (("--world", "unknown"), ("--seeds", "4:4"), ("--seeds", "1:4,2")):
            self.assertIn("error", self.invoke("validate", *args, error=True))
        with self.assertRaises(ValueError):
            runner.factory("missing-factory")
