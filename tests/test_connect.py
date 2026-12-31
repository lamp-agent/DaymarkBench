"""Run-time selection, Python lifecycle and replay boundaries for the SDK."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from daymark import connect, holdout, lifelong, proactive, services, twin
from daymark.delegation import runner as delegation
from examples import sdk_agent

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class TestConnection(unittest.TestCase):
    def test_native_policies_retain_their_own_factories(self):
        for name in (None, "always-ask", "adaptive", "stdio"):
            link = connect.resolve(name, "delegation")
            self.assertEqual(link.name, name)
            self.assertIsNone(link.create)
            self.assertEqual(link.metadata, {"kind": "builtin", "protocol": connect.PROTOCOL})
            self.assertEqual(link.measurements, [])
        for spec in ("", "secrets/secret", "file:wrong:name", "factory()", {}, [], 1):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                connect.resolve(spec, "holdout")
        with self.assertRaises(ValueError):
            connect.resolve("adaptive", "twin", label="idle")
        with self.assertRaises(ValueError):
            connect.attach(None, "personal")
        with self.assertRaises(ValueError):
            connect.attach(sdk_agent.create, "unknown")

    def test_same_python_policy_runs_all_suites_and_verifies_without_loading_it(self):
        cases = [
            ("personal", services, {"cases": ["library"]}, 4, 30),
            ("proactive", proactive, {"signals": ["aligned"], "profiles": ["review"]}, 1, 24),
            ("lifelong", lifelong, {"days": 30}, 16, 30),
            ("twin", twin, {"views": ["updated"]}, 16, 1),
            (
                "delegation",
                delegation,
                {"worlds": ["studio"], "caps": [2], "views": ["own"]},
                16,
                16,
            ),
            ("holdout", holdout, {}, 8, 3),
        ]
        for suite, module, options, sessions, turns in cases:
            with self.subTest(suite=suite):
                link = connect.resolve(EXAMPLES / "sdk_agent.json", suite)
                self.assertEqual(link.name, "Observer")
                report = module.run(link.name, create=link.create, seeds=[0], **options)
                positions = [(v["session"], v["turn"]) for v in link.measurements]
                self.assertEqual(positions, [(i, j) for i in range(sessions) for j in range(turns)])
                self.assertTrue(
                    all(v["requests"] == 0 and v["elapsed_ms"] is None for v in link.measurements)
                )
                with (
                    patch("daymark.connect.import_module", side_effect=AssertionError),
                    patch("examples.sdk_agent.Observer.act", side_effect=AssertionError),
                ):
                    self.assertEqual(module.verify(report)["sha256"], report["sha256"])

    def test_python_sessions_copy_inputs_and_record_only_new_usage(self):
        events = []

        class Actor:
            def __init__(self):
                self.metadata = {"path": "private"}
                self.usage = []
                self.n = 0

            def set_suite(self, suite):
                events.append(suite)

            def act(self, obs):
                self.n += 1
                obs["x"].append(self.n)
                if self.n == 1:
                    self.usage.append({"requests": 2, "output_tokens": 3, "elapsed_ms": 9})
                return {"op": "step", "n": self.n}

            def close(self):
                events.append("close")

        link = connect.attach(Actor, "personal", label="Demo 2.1")
        self.assertEqual(link.metadata, {"kind": "python", "protocol": connect.PROTOCOL})
        a, b = link.create(), link.create()
        obs = {"x": []}
        self.assertEqual(a.act(obs), b.act(obs))
        self.assertEqual(a.act(obs)["n"], 2)
        self.assertEqual(obs, {"x": []})
        a.close()
        a.close()
        b.close()
        self.assertEqual(events, ["personal", "personal", "close", "close"])
        with self.assertRaisesRegex(RuntimeError, "closed"):
            a.act(obs)
        first, second, third = link.measurements
        self.assertEqual(second["session"], 1)
        self.assertEqual(
            first,
            {
                "session": 0,
                "turn": 0,
                "wall_ms": first["wall_ms"],
                "requests": 2,
                "input_tokens": None,
                "output_tokens": 3,
                "elapsed_ms": 9,
            },
        )
        self.assertGreaterEqual(first["wall_ms"], 0)
        self.assertIs(type(first["wall_ms"]), int)
        self.assertEqual([third[k] for k in connect.USAGE], [None] * 4)
        self.assertNotIn("private", repr(link))

    def test_failed_actors_close_once_and_cannot_forge_measurements(self):
        class Bad:
            def __init__(self, record):
                self.usage = []
                self.closed = 0
                self.record = record

            def act(self, obs):
                self.usage.extend(self.record)
                return {"op": "ignore"}

            def close(self):
                self.closed += 1

        for records in (
            [{"requests": False}],
            [{"wall_ms": 3}],
            [{"input_tokens": -1}],
            [{"elapsed_ms": 1.1}],
            ["secret"],
            [{}, {}],
        ):
            actor = Bad(records)
            link = connect.attach(lambda actor=actor: actor, "twin")
            session = link.create()
            with self.assertRaises(ValueError):
                session.act({})
            session.close()
            self.assertEqual(actor.closed, 1)
            self.assertEqual(link.measurements, [])

    def test_configs_are_explicit_and_display_names_are_separate(self):
        link = connect.resolve("examples.sdk_agent:create", "twin")
        self.assertEqual(link.name, "python")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "agent.yml"
            path.write_text(
                "# local file\ntype: python\nlabel: '中文 1' # public\n"
                'factory: "examples.sdk_agent:create" # import\n',
                encoding="utf-8-sig",
            )
            self.assertEqual(connect.resolve(path, "twin").name, "中文 1")
            link = connect.resolve(str(path), "holdout", label="Override")
            self.assertEqual(link.name, "Override")
            self.assertEqual(link.create().act({}), {"op": "skip"})
            self.assertNotIn(str(path), repr(link))
            path.write_text("type: builtin\nname: quiet\n", encoding="utf-8")
            self.assertIsNone(connect.resolve(path, "personal").create)
        for name in ("key=private", "http://127.0.0.1:1234", "/path", "a\nb", " first", "x" * 81):
            with self.assertRaises(ValueError):
                connect.attach(sdk_agent.create, "personal", label=name)

    def test_reject_ambiguous_config_or_recording_before_import_or_process(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("daymark.connect.import_module") as load,
            patch("daymark.connect.subprocess.Popen") as launch,
        ):
            for suffix, content in (
                ("json", '{"type":"builtin","name":"idle","name":"quiet"}'),
                ("json", '{"type":"stdio","command":["python"],"timeout":NaN}'),
                ("json", '{"type":"stdio","command":["python"],"timeout":1e999}'),
                ("json", json.dumps({"agent": "private:create", "tapes": [], "metadata": {}})),
                ("json", json.dumps({"type": "python", "factory": "private:create", "agent": "x"})),
                ("json", '["private:create"]'),
                ("yaml", "type: python\nfactory: private:create\nlabel: x\nlabel: y"),
                ("yaml", "type: python\nfactory: !!python/name:private.create"),
                ("yaml", "type: python\nfactory: &agent private:create"),
                ("yaml", "type: python\nfactory: |\n  private:create"),
                ("yaml", "type: stdio\ncommand: python -c 'print(0)'"),
                ("yaml", 'type: stdio\ncommand: ["agent.cmd"]'),
                ("yaml", 'type: stdio\ncommand: ["python"]\ntimeout: false'),
                ("yaml", 'type: stdio\ncommand: ["python"]\ntimeout: 0'),
                ("yaml", 'type: stdio\ncommand: ["python"]\ntimeout: 3601'),
                ("yaml", 'type: stdio\ncommand: ["python"] trailing'),
                ("yaml", "type: builtin\nname: private:create"),
                ("yaml", "type: builtin\nname: quiet\n#" + "x" * 65536),
            ):
                path = Path(tmp) / ("private." + suffix)
                path.write_text(content, encoding="utf-8")
                with self.subTest(data=content[:80]), self.assertRaises(ValueError) as caught:
                    connect.resolve(path, "personal")
                self.assertNotIn("private", str(caught.exception))
            load.assert_not_called()
            launch.assert_not_called()
