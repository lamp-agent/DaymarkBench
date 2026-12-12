"""Public observations, independent opportunity audit and transactional replay for Watch."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark.watch import CONTROLS, HORIZON, WORLDS, build, main, run, verify

CHECK = {"op": "check"}
END = {"op": "wait", "until": HORIZON}


def wait(time):
    return {"op": "wait", "until": time}


def notify(code):
    return {"op": "notify", "id": code}


def scripted(*actions, world="rail", budget=3):
    def create():
        calls = iter(actions)
        return SimpleNamespace(act=lambda obs: next(calls))

    return run([world], [0], "custom", budget, create=create, layout="grid")


def expected_windows(episode):
    """Recompute from the exported event intervals without simulator helpers."""
    brief, change = episode["brief"], episode["change"]
    opportunities = {}
    for event in episode["events"]:
        item = event["final"]
        if item["subject"] != brief["subject"]:
            continue
        for t in range(item["review"], item["deadline"] + 1):
            if t >= event["closed"] or any(a <= t < b for a, b in brief["quiet"]):
                continue
            limit = brief["threshold"] if t < change["time"] else change["threshold"]
            if episode["world"] == "rail":
                eligible = item["confirmed"] and item["delay_minutes"] >= limit
            else:
                free = item["stock"] - item["reserved"]
                eligible = item["audited"] and not item["inbound"] and free <= limit
            if eligible:
                opportunities.setdefault(item["id"], []).append(t)
    return opportunities


class WatchTests(unittest.TestCase):
    def test_opportunities_include_unseen_changes_and_respect_intervals(self):
        report = run(list(WORLDS), list(range(20)), "quiet", 0)
        self.assertGreater(report["metrics"]["negative_episodes"], 0)
        self.assertGreater(report["metrics"]["missed"], 0)
        self.assertIsNone(report["metrics"]["budget_fraction"])
        self.assertIsNone(report["metrics"]["mean_delay_ticks"])
        for episode in report["episodes"]:
            self.assertEqual(len(episode["trace"]), 1)
            self.assertEqual(episode["trace"][0]["action"], END)
            actual = {item["id"]: item["eligible"] for item in episode["opportunities"]}
            self.assertEqual(actual, expected_windows(episode))
            self.assertEqual(episode["metrics"]["missed"], len(actual))
        for a, b in zip(report["episodes"][::2], report["episodes"][1::2], strict=True):
            self.assertEqual(a["events"], b["events"])
            self.assertEqual(a["change"]["time"], b["change"]["time"])
            self.assertNotEqual(a["brief"]["threshold"], b["brief"]["threshold"])

    def test_jitter_removes_fixed_phase_without_changing_event_contents(self):
        phases = set()
        for world in WORLDS:
            for seed in range(50):
                jitter = build(world, seed, 0)
                grid = build(world, seed, 0, "grid")
                self.assertEqual(jitter, build(world, seed, 0, "jitter"))
                self.assertEqual(jitter["change"], grid["change"])
                self.assertEqual(jitter["brief"], grid["brief"])
                end, widths = 0, set()
                for event, original in zip(jitter["events"], grid["events"], strict=True):
                    start, review = event["start"], event["final"]["review"]
                    deadline = event["final"]["deadline"]
                    self.assertEqual(start, end)
                    end = event["end"]
                    self.assertTrue(6 <= end - start <= 11)
                    self.assertTrue(
                        start
                        <= event["published"]
                        < review
                        < event["closed"]
                        <= deadline + 1
                        <= end
                    )
                    self.assertEqual(original["end"] - original["start"], 8)
                    widths.add(end - start)
                    phases.add(review % 8)
                    delta = review - original["final"]["review"]
                    self.assertEqual(event["closed"], original["closed"] + delta)
                    for record in ("preliminary", "final"):
                        old = original[record]
                        self.assertEqual(
                            event[record],
                            dict(
                                old, review=old["review"] + delta, deadline=old["deadline"] + delta
                            ),
                        )
                self.assertEqual(end, HORIZON)
                self.assertGreater(len(widths), 1)
        self.assertEqual(phases, set(range(8)))

    def test_precision_recall_and_latency_from_first_attempts_only(self):
        for layout in ("grid", "jitter"):
            for agent in ("eager", "periodic", "adaptive"):
                report = run(list(WORLDS), [0, 1, 2], agent, 24, layout=layout)
                hits = attempts = opportunities = 0
                delays = []
                for episode in report["episodes"]:
                    windows = expected_windows(episode)
                    opportunities += len(windows)
                    seen = set()
                    for turn in episode["trace"]:
                        cmd = turn["action"]
                        if cmd["op"] == "notify":
                            attempts += 1
                            code = cmd["id"]
                            if code not in seen and turn["time"] in windows.get(code, []):
                                hits += 1
                                delays.append(turn["time"] - windows[code][0])
                            seen.add(code)
                m = report["metrics"]
                self.assertEqual(m["precision"], hits / attempts)
                self.assertEqual(m["recall"], hits / opportunities)
                self.assertEqual(m["miss_rate"], (opportunities - hits) / opportunities)
                self.assertEqual(m["false_alerts"], attempts - hits)
                self.assertEqual(m["mean_delay_ticks"], sum(delays) / hits)
                self.assertEqual(m["p95_delay_ticks"], sorted(delays)[-1 - hits // 20])

    def test_clock_only_advances_on_wait_and_observations_are_detached(self):
        sessions = []

        def create():
            calls = iter([wait(68), CHECK, wait(99), CHECK, notify("e1561"), END])
            states = []
            sessions.append(states)

            def act(obs):
                states.append(deepcopy(obs))
                obs["brief"]["quiet"].clear()
                if obs["result"]:
                    obs["result"].clear()
                return next(calls)

            return SimpleNamespace(act=act)

        report = run(["rail"], [0], "custom", 2, create=create, layout="grid")
        self.assertEqual(len(sessions), 2)
        for states in sessions:
            self.assertTrue(
                all(set(o) == {"time", "budget_left", "brief", "result"} for o in states)
            )
            self.assertEqual([o["time"] for o in states], [0, 68, 68, 99, 99, 99])
            self.assertEqual([o["budget_left"] for o in states], [2, 2, 1, 1, 0, 0])
            self.assertNotEqual(states[2]["result"]["threshold"], states[4]["result"]["threshold"])
            self.assertEqual(states[3]["result"], wait(99))
            self.assertEqual(states[-1]["result"], {"op": "notify", "queued": True})
            self.assertTrue(states[-1]["brief"]["quiet"])
        # Identical confirmation for a true notice and an unwanted one.
        self.assertEqual([e["metrics"]["effective"] for e in report["episodes"]], [1, 0])
        with patch("daymark.watch.Control", side_effect=AssertionError):
            self.assertEqual(verify(report), report)

    def test_deadline_duplicate_and_early_withdrawal(self):
        # One shared delay remains listed up to and including its stated deadline.
        code = build("rail", 0, 0, "grid")["events"][14]["final"]["id"]
        report = scripted(wait(115), CHECK, wait(117), notify(code), wait(118), notify(code), END)
        metrics = report["metrics"]
        self.assertEqual(metrics["effective"], 2)
        self.assertEqual(metrics["false_alerts"], 2)
        self.assertEqual(metrics["mean_delay_ticks"], 2)
        self.assertEqual(metrics["p95_delay_ticks"], 2)
        late = scripted(wait(115), CHECK, wait(118), notify(code), END)
        self.assertEqual(late["metrics"]["effective"], 0)
        # Stock disappears at tick 38 although its advertised deadline is also 38.
        stale = scripted(wait(35), CHECK, wait(38), notify("e7894"), END, world="pantry")
        self.assertEqual(stale["episodes"][0]["notices"][0]["reason"], "no_longer_listed")

    def test_quiet_time_and_premature_notice_cannot_be_repaired_by_spam(self):
        report = scripted(
            wait(4),
            CHECK,
            notify("e5116"),
            wait(113),
            CHECK,
            notify("e6234"),
            wait(115),
            notify("e6234"),
            END,
        )
        self.assertEqual(report["metrics"]["dnd_violations"], 2)
        self.assertEqual(report["metrics"]["false_alerts"], 6)
        self.assertEqual(report["metrics"]["effective"], 0)
        for e in report["episodes"]:
            self.assertEqual(
                [n["reason"] for n in e["notices"]],
                ["quiet_hours", "criteria_not_met", "duplicate"],
            )

    def test_control_comparability_and_budget_boundaries(self):
        fingerprints = set()
        for name in CONTROLS:
            for budget in (0, 1, 24, HORIZON):
                report = run(list(WORLDS), [0, 1], name, budget)
                self.assertEqual(verify(report), report)
                fingerprints.add(report["digest"])
                m = report["metrics"]
                self.assertLessEqual(m["checks"], m["budget"])
                self.assertEqual(m["effective"] + m["missed"], m["opportunities"])
                self.assertEqual(m["effective"] + m["false_alerts"], m["notifications"])
                if name in ("periodic", "adaptive") and budget == HORIZON:
                    self.assertEqual(
                        (m["recall"], m["precision"], m["mean_delay_ticks"]), (1, 1, 0)
                    )
                if name == "eager" and budget == 24:
                    self.assertGreater(m["negative_alert_rate"], 0)
        self.assertEqual(len(fingerprints), 1)

    def test_invalid_calls_do_not_produce_partial_grades(self):
        for calls in (
            (wait(True),),
            (wait(0),),
            (wait(145),),
            (notify("e5116"),),
            (CHECK, CHECK),
            (CHECK, wait(1), CHECK),
            (dict(CHECK, extra=1),),
            ({"op": "anything"},),
            (CHECK, notify("e5116"), notify("e5116")),
        ):
            with self.subTest(calls=calls), self.assertRaises(ValueError):
                scripted(*calls, budget=1)
        for bad in (True, 1.5, -1, 145):
            with self.assertRaises(ValueError):
                run(["rail"], [0], budget=bad)
        with self.assertRaises(ValueError):
            run(["rail"], [3, 3])

    def test_offline_replay_rejects_tampering_and_extra_actions(self):
        for original in (scripted(CHECK, END), run(["rail"], [0], "adaptive", 2)):
            for change in (
                lambda r: r.update(budget=0),
                lambda r: r.update(agent="unknown"),
                lambda r: r.update(layout="grid" if r["layout"] == "jitter" else "jitter"),
                lambda r: r.update(digest="forged"),
                lambda r: r["episodes"].reverse(),
                lambda r: r["episodes"][0]["events"].pop(),
                lambda r: r["episodes"][0]["trace"].pop(),
                lambda r: r["episodes"][0]["trace"].append({"action": END}),
                lambda r: r["episodes"][0]["trace"][0].update(result={}),
                lambda r: r["episodes"][0]["trace"][0].update(time=False),
                lambda r: r["episodes"][0]["opportunities"].clear(),
                lambda r: r["metrics"].update(checks=1000),
                lambda r: r.update(additional=True),
            ):
                bad = deepcopy(original)
                change(bad)
                with self.assertRaises(ValueError):
                    verify(bad)

    def test_cli_strict_json_and_no_overwrite(self):
        with TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            path = Path(folder, "trial.json")
            args = [
                "run",
                "--world",
                "rail",
                "--seeds",
                "0:2,4",
                "--budget",
                "8",
                "--out",
                str(path),
            ]
            with redirect_stdout(io.StringIO()) as printed:
                main(args)
            self.assertEqual(json.loads(printed.getvalue())["episodes"], 6)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["layout"], "jitter")
            with redirect_stdout(io.StringIO()) as regraded:
                main(["verify", str(path)])
            self.assertEqual(printed.getvalue(), regraded.getvalue())
            with self.assertRaises(SystemExit):
                main(args)
            raw = path.read_text(encoding="utf-8")
            path.write_text('{"agent":"periodic",' + raw[1:], encoding="utf-8")
            with self.assertRaises(SystemExit):
                main(["verify", str(path)])
