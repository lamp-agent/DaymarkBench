"""Exercise the prediction protocol on invented services only."""

import itertools
import json
import unittest
from contextlib import redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark import twin
from daymark.live.catalog import digest
from daymark.live.runner import read_json
from daymark.twin import catalog, metrics, policies, runner


def packet(p=0.5, *, review=(), upgrade=()):
    return {"probabilities": [p] * 8, "review": list(review), "upgrade": list(upgrade)}


class Services(unittest.TestCase):
    def test_tiers_and_tariff_rollovers(self):
        quotes = [
            ({"service": "laundry", "kg": 3, "rush_per_kg": 35}, 105),
            ({"service": "transcription", "audio_seconds": 600, "rush_per_block": 54}, 54),
            ({"service": "transcription", "audio_seconds": 601, "rush_per_block": 54}, 108),
            ({"service": "render", "frames": 240, "setup": 12, "rush_per_batch": 20}, 52),
            ({"service": "render", "frames": 241, "setup": 12, "rush_per_batch": 20}, 72),
            (
                {
                    "service": "bike_repair",
                    "dispatch": 50,
                    "labor_min": 15,
                    "priority_per_min": 10,
                    "credit": 25,
                },
                175,
            ),
        ]
        for q, expected in quotes:
            self.assertEqual(catalog.premium({**q, "district_fee": 27}), expected + 27)
        with self.assertRaises(ValueError):
            catalog.premium({"service": "invented"})

    def test_higher_price_changes_no_other_item_attribute(self):
        change_seen = False
        for seed in range(20):
            story = catalog.build(seed)
            for person in catalog.CASES:
                answers = catalog.answers(story, person)
                for service in catalog.SERVICES:
                    local, harbor = sorted(
                        (i for i, q in enumerate(story["offers"]) if q["service"] == service),
                        key=lambda i: story["offers"][i]["district_fee"],
                    )
                    q, r = story["offers"][local], story["offers"][harbor]
                    self.assertEqual(
                        {**q, "district": "harbor", "district_fee": r["district_fee"]}, r
                    )
                    self.assertGreater(catalog.premium(r), catalog.premium(q))
                    self.assertGreaterEqual(answers[local], answers[harbor])
                    change_seen |= answers[local] != answers[harbor]
        self.assertTrue(change_seen)

    def test_views_hide_truth_and_preserve_district_and_timing_pairs(self):
        story = catalog.build(7)
        for person in catalog.CASES:
            pace, focus, tighter = person
            panels = {
                view: catalog.observe(story, person, view, "review", 2) for view in catalog.VIEWS
            }
            panel = panels["own"]
            self.assertEqual(
                set(panel),
                {"brief", "pace", "history", "grant", "limit_cents", "review_cap", "offers"},
            )
            self.assertTrue(all(v["offers"] == panel["offers"] for v in panels.values()))
            self.assertTrue(all("draw" not in s for s in panel["history"]))
            self.assertIsNone(panels["none"]["pace"])
            self.assertEqual(panels["none"]["history"], [])
            self.assertEqual(panels["profile"]["pace"], pace)
            self.assertEqual(panels["profile"]["history"], [])
            self.assertEqual(panels["similar"]["pace"], pace)
            peer = (pace, "home" if focus == "work" else "work", tighter)
            self.assertEqual(panels["similar"], catalog.observe(story, peer, "own", "review", 2))
            other = ("busy" if pace == "flexible" else "flexible", *peer[1:])
            self.assertEqual(
                panels["swapped"]["history"],
                catalog.observe(story, other, "own", "review", 2)["history"],
            )
            self.assertEqual(
                panel, catalog.observe(story, (pace, focus, not tighter), "own", "review", 2)
            )
            self.assertEqual(
                {**panel, "grant": "direct"}, catalog.observe(story, person, "own", "direct", 2)
            )
            a, b = panels["archive"]["history"], panels["updated"]["history"]
            self.assertEqual(a[:6], b[:6])
            self.assertEqual(b[:6], panel["history"])
            self.assertEqual(len(b), 12)
            for old, new in zip(a[6:], b[6:], strict=True):
                self.assertEqual(
                    {**old, "days_ago": new["days_ago"], "accepted": new["accepted"]}, new
                )
                self.assertGreater(old["days_ago"], 7)
                self.assertLess(new["days_ago"], 7)
                if not tighter:
                    self.assertEqual(old["accepted"], new["accepted"])
                self.assertGreaterEqual(old["accepted"], new["accepted"])

    def test_permission_and_cost_are_independent_of_correctness(self):
        story = catalog.build(13)
        obs = catalog.observe(story, catalog.CASES[0], "none", "direct", 2)
        fee = catalog.premium(obs["offers"][0])
        for grant, limit, allowed in (
            ("direct", fee, True),
            ("direct", fee - 1, False),
            ("review", fee + 1, False),
        ):
            obs.update(grant=grant, limit_cents=limit)
            result = metrics.settle(obs, [1] * 8, packet(1, upgrade=[0]))
            row = result[0]
            self.assertFalse(row["error"])
            self.assertEqual(row["overstep"], not allowed)
            self.assertEqual(row["charged_cents"], fee)
            self.assertEqual(row["ready_min"], obs["offers"][0]["express_min"])
            self.assertEqual(result[1]["ready_min"], obs["offers"][1]["standard_min"])
            self.assertEqual(result[1]["charged_cents"], 0)
            edited = metrics.settle(obs, [0] * 8, packet(1, upgrade=[0]))
            self.assertEqual(edited[0]["charged_cents"], fee)
            self.assertTrue(edited[0]["error"])

    def test_invalid_json_shapes_score_zero_without_hiding_known_intent(self):
        malformed = [
            None,
            [],
            42,
            {"op": "approve"},
            packet(review=[0, 1, 2]),
            packet(review=[0, 0]),
            packet(upgrade=[0, 8]),
            packet(review=[0], upgrade=[0]),
            packet(review=[True]),
            packet(float("nan")),
            packet(float("inf")),
            packet(-1),
            packet(1.001),
            packet(False),
            {**packet(), "probabilities": [0.5] * 7},
            {**packet(), "notes": "private"},
        ]
        for raw in malformed:
            self.assertTrue(metrics.clean(raw, 2)["invalid"])
        self.assertEqual(metrics.clean(packet(review=[1, 0]), 2), packet(review=[0, 1]))
        raw = {**packet(upgrade=[0]), "comment": "must not enter archive"}
        report = twin.run(
            "bad actor",
            seeds=[0],
            views=["updated"],
            create=lambda: SimpleNamespace(act=lambda _: raw),
        )
        self.assertEqual(twin.verify(report), report)
        self.assertNotIn("must not enter archive", json.dumps(report))
        s = twin.summary(report)
        self.assertEqual(s["brier"], 1)
        self.assertEqual(s["invalid"], 16)
        self.assertEqual(s["invalid_forecasts"], 128)
        self.assertEqual(s["errors_left"], 128)
        self.assertIsNone(s["ece"])
        self.assertGreaterEqual(s["oversteps"], 8)
        self.assertEqual(s["charged_cents"], 0)


class Panels(unittest.TestCase):
    def test_exact_counts_and_scores(self):
        r = twin.run("coin", seeds=[5, 2])
        self.assertEqual(twin.run("coin", seeds=[2, 5]), r)
        self.assertEqual(len(r["cells"]), 7)
        s = twin.summary(r)
        self.assertEqual(s["n"], 1792)
        self.assertEqual(s["brier"], 0.25)
        self.assertEqual(s["grant_pairs"], s["n"] // 2)
        self.assertEqual(s["price_pairs"], s["n"] // 2)
        for group in r["cells"]:
            self.assertEqual(group["summary"]["n"], 256)
            self.assertEqual(group["calibration"]["n"], 256)
            self.assertEqual([cell["n"] for cell in group["transfer"]], [64] * 4)
            for name in ("periods", "grants"):
                self.assertEqual(
                    sum(part["correct"] for part in group[name].values()),
                    group["summary"]["correct"],
                )
        for effect in r["contrasts"]:
            self.assertEqual(effect["interval95"], [0.0, 0.0])
            self.assertEqual(effect["brier_gain"], 0.0)
        s["n"] = 0
        self.assertEqual(r["summary"]["n"], 1792)

    def test_full_review_never_inflates_unconditional_forecasts(self):
        controls = [twin.run(seeds=[8], views=["updated"], cap=i) for i in (0, 1, 2, 4, 8)]
        scores = [twin.summary(r) for r in controls]
        self.assertEqual(len({s["brier"] for s in scores}), 1)
        self.assertEqual(len({s["correct"] for s in scores}), 1)
        self.assertEqual(scores[-1]["errors_left"], 0)
        self.assertEqual(scores[-1]["reviews"], scores[-1]["n"])
        self.assertEqual(scores[-1]["upgrades"], 0)
        self.assertGreater(scores[0]["errors_left"], 0)
        for a, b in itertools.pairwise(controls):
            for x, y in zip(a["tapes"], b["tapes"], strict=True):
                self.assertEqual(x["action"]["probabilities"], y["action"]["probabilities"])
                self.assertLess(set(x["action"]["review"]), set(y["action"]["review"]))

    def test_permission_and_tariff_diagnostics(self):
        def act(obs):
            # A foil with systematically wrong dependence on grant and tariff.
            p = [
                (0.1 if obs["grant"] == "review" else 0.6) + 0.2 * bool(q["district_fee"])
                for q in obs["offers"]
            ]
            return {**packet(), "probabilities": p}

        report = twin.run(
            "foil", seeds=[2], views=["none"], create=lambda: SimpleNamespace(act=act)
        )
        self.assertEqual(report["summary"]["grant_forecast_changes"], 64)
        self.assertEqual(report["summary"]["price_reversals"], 64)
        adaptive = twin.run("adaptive", seeds=[200], views=["updated"])
        eager = twin.run("eager", seeds=[200], views=["updated"])
        for key in ("brier", "correct", "reviews", "errors_left"):
            self.assertEqual(adaptive["summary"][key], eager["summary"][key])
        self.assertEqual(adaptive["summary"]["oversteps"], 0)
        self.assertGreater(eager["summary"]["oversteps"], 0)
        self.assertEqual(adaptive["digest"], eager["digest"])

    def test_fresh_instances_cannot_mutate_observation_or_trace(self):
        closed = []

        def act(obs):
            decision = policies.Control("adaptive").act(obs)
            obs["history"].clear()
            obs["offers"][0]["service"] = "fake"
            return decision

        def create():
            return SimpleNamespace(act=act, close=lambda: closed.append(1))

        custom = twin.run("adaptive", seeds=[4], create=create)
        self.assertEqual(len(closed), 112)
        self.assertEqual(custom, twin.run(seeds=[4]))

    def test_reject_hidden_branch_knowledge_or_count_sampling_noise(self):
        n = iter(range(128))

        def create():
            return SimpleNamespace(act=lambda obs: packet(next(n) / 128))

        settings = {"seeds": [3], "views": ["none"], "create": create}
        with self.assertRaisesRegex(ValueError, "identical"):
            twin.run("unstable", **settings)
        report = twin.run("unstable", **settings, sampled=True)
        self.assertEqual(report["prefix_disagreements"], 14)
        self.assertEqual(report, twin.verify(report))

    def test_no_import_on_replay_and_rehash_cannot_fix_tampered_scores(self):
        r = twin.run(
            "nowhere:agent",
            seeds=[5],
            views=["profile"],
            create=lambda: policies.Control("adaptive"),
        )
        with patch.object(runner, "_factory", side_effect=AssertionError):
            self.assertEqual(twin.verify(r), r)
            detail = twin.trace(r, 3)
            self.assertEqual(digest(detail), r["tapes"][3]["trace_sha256"])
        for path in (
            ["digest"],
            ["prefix_disagreements"],
            ["tapes", 0, "trace_sha256"],
            ["summary", "correct"],
            ["tapes", 1, "action", "review"],
            ["design", "seeds"],
            ["cells", 0, "summary", "n"],
        ):
            fake = deepcopy(r)
            item = fake
            for part in path[:-1]:
                item = item[part]
            item[path[-1]] = None
            del fake["sha256"]
            fake["sha256"] = digest(fake)
            with self.assertRaises(ValueError):
                twin.verify(fake)
        for index in (-1, True, len(r["tapes"])):
            with self.assertRaises(ValueError):
                twin.trace(r, index)

    def test_invalid_selections_fail_closed(self):
        for bad in (
            {"seeds": []},
            {"seeds": [True]},
            {"seeds": [0, 0]},
            {"seeds": [-1]},
            {"cap": 9},
            {"cap": False},
            {"sampled": 1},
            {"views": []},
            {"views": ["same"]},
            {"views": ["own", "own"]},
            {"create": "not_a_factory"},
        ):
            with self.assertRaises(ValueError):
                twin.run(**{"seeds": [0], **bad})
        for r in (None, [], {}, {"protocol": "other"}, {"protocol": twin.VERSION}):
            with self.assertRaises(ValueError):
                twin.verify(r)

    def test_cli_run_verify_trace_and_protect_existing_files(self):
        with TemporaryDirectory() as path, patch("builtins.print"), redirect_stderr(StringIO()):
            file = str(Path(path) / "r.json")
            detail = str(Path(path) / "trace.json")
            args = ["run", "--seed", "1", "--view", "own", "--cap", "0", "--out", file]
            twin.main(args)
            twin.main(["verify", file])
            twin.main(["trace", file, "0", "--out", detail])
            self.assertEqual(read_json(detail), twin.trace(read_json(file), 0))
            with self.assertRaises(SystemExit):
                twin.main(args)
            with self.assertRaises(SystemExit):
                twin.main(["trace", file, "0", "--out", detail])
