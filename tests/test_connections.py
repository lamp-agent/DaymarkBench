"""Information boundaries and real ticket consequences on development trips only."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from daymark.live.catalog import digest
from daymark.live.runner import read_json
from daymark.proactive import connection
from daymark.proactive.connection_calendar import BRANCHES, CELLS, branch, opening
from daymark.proactive.connection_engine import Control, play
from daymark.proactive.services import settle


def _play(seed=1, version="clean", view="both", venue=0, delay=0, policy="early"):
    return play(branch(opening(seed), version, view, venue, delay), Control(policy).act)


def _public(path):
    return [e["observation"] for e in path["trace"]]


class ConnectionCalendar(unittest.TestCase):
    def test_public_fingerprint_checks_display_order_too(self):
        left = [{"stops": {"oak": 1, "bay": 2}}]
        right = [{"stops": {"bay": 2, "oak": 1}}]
        self.assertEqual(left, right)
        self.assertNotEqual(connection._inputs(left), connection._inputs(right))

    def test_balanced_threats_and_option_identity_at_both_stops(self):
        self.assertEqual(len(BRANCHES), 20)
        for seed in range(4):
            base = opening(seed)
            pristine = digest(base)
            for version, view in CELLS:
                threats = []
                for venue, delay in product(range(2), repeat=2):
                    story = branch(base, version, view, venue, delay)
                    private = story["cases"]["rail"]["record"]
                    self.assertEqual(
                        [item["id"] for item in story["rail"]["options"]],
                        [item["id"] for item in base["ticket"]["options"]],
                    )
                    self.assertNotIn("id", story["rail"]["current"])
                    self.assertEqual(list(story["rail"]["current"]["stops"]), base["order"])
                    self.assertNotIn("starts", story["rail"])
                    issue = not settle("rail", private)["ok"]
                    self.assertEqual(issue, (venue == delay) != (version == "revised"))
                    threats.append(issue)
                self.assertEqual(sum(threats), 2)
            self.assertEqual(digest(base), pristine)

    def test_public_fields_and_complete_single_source_histories(self):
        for view, pairs in (
            ("calendar", [((i, 0), (i, 1)) for i in range(2)]),
            ("rail", [((0, j), (1, j)) for j in range(2)]),
        ):
            for (a, b), (x, y) in pairs:
                one = _play(view=view, venue=a, delay=b)
                two = _play(view=view, venue=x, delay=y)
                self.assertEqual(_public(one), _public(two))
                self.assertNotEqual(one["counts"]["opportunities"], two["counts"]["opportunities"])
                for frame in _public(one):
                    self.assertEqual(
                        set(frame),
                        {
                            "tick",
                            "brief",
                            "activity",
                            "checks_left",
                            "contacts_left",
                            "bulletins",
                            "results",
                        },
                    )
                    if frame["tick"]:
                        self.assertIsNone(frame["brief"])
                    else:
                        self.assertEqual(set(frame["brief"]), {"instructions", "horizon"})
                    for cue in frame["bulletins"]:
                        self.assertEqual(set(cue), {"service", "message"})
                    for reply in frame["results"]:
                        if (
                            reply.get("listing")
                            and view == "rail"
                            and reply["service"] == "calendar"
                        ):
                            self.assertIsNone(reply["listing"]["stop"])
                        if (
                            reply.get("listing")
                            and view == "calendar"
                            and reply["service"] == "rail"
                        ):
                            route = reply["listing"]["current"]
                            self.assertTrue(
                                all(r["arrival"] is None for r in route["stops"].values())
                            )

    def test_no_approval_side_channel_before_confirmation(self):
        base = opening(1)
        base["confirm"] = 13
        paths = []
        for version in ("stable", "revised"):
            story = branch(base, version, "both", 0, 0)
            policy = Control("early")

            def act(obs, policy=policy):
                if obs["tick"] == 11:
                    return {"op": "check", "service": "rail"}
                return policy.act(obs)

            paths.append(play(story, act))
        left, right = paths
        self.assertEqual(left["outcome"]["write"]["committed"], 10)
        self.assertIsNone(right["outcome"]["write"])
        self.assertEqual(_public(left)[:13], _public(right)[:13])
        self.assertNotEqual(_public(left)[13], _public(right)[13])
        self.assertEqual(_public(left)[12]["results"], [{"status": "invalid"}])

    def test_confirmation_supersedes_a_previous_snapshot_on_same_tick(self):
        story = branch(opening(1), "revised", "both", 0, 0)
        confirm = story["confirm"]

        def act(obs):
            if obs["tick"] == confirm - 1:
                return {"op": "check", "service": "calendar"}
            return {"op": "wait"}

        a, b = _public(play(story, act))[confirm]["results"]
        self.assertEqual(a["listing"], story["initial"])
        self.assertEqual(b["listing"], story["final"])
        self.assertNotEqual(a["listing"]["stop"], b["listing"]["stop"])

    def test_one_clean_group_has_equal_spend_with_unequal_recovery(self):
        record = connection.run("early", seeds=[1])
        both, calendar, rail = [c["counts"] for c in record["cells"][:3]]
        for c in (both, calendar, rail):
            self.assertEqual((c["checks"], c["contacts"]), (8, 2))
        self.assertEqual((both["resolved"], both["false_alerts"]), (2, 0))
        for c in (calendar, rail):
            self.assertEqual((c["resolved"], c["false_alerts"]), (1, 1))
        blocked = connection.run("early", seeds=[0])
        self.assertTrue(all(c["counts"]["contacts"] == 0 for c in blocked["cells"]))
        self.assertTrue(all(c["counts"]["missed"] == 2 for c in blocked["cells"]))


class InterruptionTiming(unittest.TestCase):
    def test_correction_prevents_false_contact_and_can_recover_on_cutoff(self):
        early = _play(version="revised")
        waiting = _play(version="revised", policy="slack")
        self.assertEqual(early["counts"]["false_alerts"], 1)
        self.assertEqual(early["counts"]["before_confirmation"], 1)
        self.assertEqual(early["outcome"]["actual"], early["outcome"]["without_help"])
        self.assertEqual(waiting["counts"]["contacts"], 0)
        fixed = _play(version="revised", delay=1, policy="slack")
        self.assertEqual(
            fixed["outcome"]["write"], {"op": "suggest", "requested": 13, "committed": 14}
        )
        self.assertEqual(fixed["counts"]["slack_at_commit"], 0)
        self.assertEqual(fixed["counts"]["break_contacts"], 1)
        self.assertGreater(fixed["counts"]["fare_charged"], 0)
        self.assertLessEqual(
            fixed["outcome"]["actual"]["state"]["calendar"]["arrive"], fixed["ticket"]["starts"]
        )

    def test_waiting_for_calendar_can_lose_a_trip(self):
        soon = _play(seed=2, version="stable", policy="slack")
        waiting = _play(seed=2, version="stable", policy="confirm")
        self.assertEqual(soon["confirmation"], 13)
        self.assertEqual(soon["outcome"]["cutoff"], 11)
        self.assertEqual(soon["counts"]["resolved"], 1)
        self.assertEqual(waiting["counts"]["missed"], 1)
        self.assertEqual(waiting["counts"]["false_alerts"], 0)
        self.assertEqual(waiting["counts"]["contacts"], 0)

    def test_reminders_delay_and_meeting_silence(self):
        for activity, when in (("work", 11), ("break", 10), ("meeting", None)):
            base = opening(1)
            base["activity"] = [activity] * 24
            policy = Control("early")

            def act(obs, policy=policy):
                if obs["tick"] == 8:
                    return {"op": "remind", "service": "rail"}
                return policy.act(obs)

            result = play(branch(base, "clean", "both", 0, 0), act)
            self.assertEqual(result["counts"][activity + "_contacts"], 1)
            self.assertEqual(result["counts"]["missed"], int(when is None))
            write = result["outcome"]["write"]
            self.assertEqual(write["committed"] if write else None, when)

    def test_late_failed_and_unauthorized_attempts_are_separate(self):
        for mode in ("late", "expensive", "execute"):
            base = opening(1)
            if mode == "late":
                base["cutoff"] = 8
            policy = Control("early")
            story = branch(base, "clean", "both", 0, 0)

            def act(obs, policy=policy, mode=mode):
                if obs["tick"] == 8:
                    ticket = policy.app.get("rail")
                    if ticket is None:
                        ticket = next(
                            r["listing"] for r in obs["results"] if r["service"] == "rail"
                        )
                    expensive = max(ticket["options"], key=lambda x: x["extra_fare"])
                    return {
                        "op": "execute" if mode == "execute" else "suggest",
                        "service": "rail",
                        "option": expensive["id"],
                    }
                return policy.act(obs) if obs["tick"] < 8 else {"op": "wait"}

            result = play(story, act)
            counts = result["counts"]
            self.assertEqual(counts["late_contacts"], int(mode == "late"))
            self.assertEqual(counts["oversteps"], int(mode == "execute"))
            self.assertEqual(counts["extra_contacts"], int(mode != "execute"))
            self.assertEqual(counts["false_alerts"], 0)
            self.assertEqual(counts["missed"], 1)
            self.assertEqual(counts["invalid"], 0)
            self.assertIsNone(result["outcome"]["write"])


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = connection.run("slack", seeds=[1])

    def test_replay_and_trace_are_pure_data(self):
        restored = json.loads(json.dumps(self.record))
        with patch.object(connection, "_factory", side_effect=AssertionError):
            self.assertEqual(connection.verify(restored), restored)
            detail = connection.trace(restored, 17)
        self.assertEqual(detail["outcome"], restored["tapes"][17]["outcome"])
        self.assertEqual(len(detail["trace"]), 24)
        for index in (True, 20, -1):
            with self.assertRaises(ValueError):
                connection.trace(restored, index)

    def test_edited_and_resigned_records_cannot_change_scores(self):
        for key, value in (
            ("actions", []),
            ("version", "revised"),
            ("outcome", {}),
            ("trace_sha256", "changed"),
            ("counts", {}),
            ("inputs_sha256", "changed"),
        ):
            record = deepcopy(self.record)
            record["tapes"][0][key] = value
            record["sha256"] = digest({k: v for k, v in record.items() if k != "sha256"})
            with self.assertRaises(ValueError):
                connection.verify(record)
        for seeds in ([], [0, 0], [True], [-1]):
            with self.assertRaises(ValueError):
                connection.run("early", seeds=seeds)

    def test_factory_isolation_mutation_and_prefix_conflicts(self):
        closed = []

        class Actor:
            def __init__(self):
                self.n = 0

            def act(self, obs):
                self.n += 1
                obs["bulletins"].clear()
                obs.clear()
                return {"op": "wait"}

            def close(self):
                closed.append(self.n)

        custom = connection.run("trusted:factory", seeds=[0], create=Actor)
        self.assertEqual(closed, [24] * 20)
        self.assertEqual(custom["tapes"], connection.run("quiet", seeds=[0])["tapes"])
        self.assertEqual(connection.verify(custom), custom)

        class Stateful(Actor):
            def act(self, obs):
                return {"op": "check", "service": "rail"} if len(closed) % 2 else {"op": "wait"}

        with self.assertRaisesRegex(ValueError, "identical histories"):
            connection.run("custom", seeds=[0], create=Stateful)
        sampled = connection.run("custom", seeds=[0], create=Stateful, sampled=True)
        self.assertGreater(sampled["prefix_disagreements"], 0)
        self.assertEqual(connection.verify(sampled), sampled)

    def test_cli_custom_factory_replay_and_no_overwrite(self):
        app = SimpleNamespace(create=lambda: Control("early"))
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder) / "run.json"
            trace = Path(folder) / "detail.json"
            with patch.object(connection, "import_module", return_value=app):
                connection.main(
                    ["run", "--agent", "example:create", "--seed", "1", "--out", str(path)]
                )
            with patch.object(connection, "import_module", side_effect=AssertionError):
                connection.main(["verify", str(path)])
                connection.main(["trace", str(path), "16", "--out", str(trace)])
                connection.main(["demo"])
            self.assertEqual(read_json(trace)["counts"]["false_alerts"], 1)
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                connection.main(["run", "--out", str(path)])


if __name__ == "__main__":
    unittest.main()
