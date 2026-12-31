"""Simulated OpenClaw tools and deterministic native replay without an inference server."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from benchmarks.workflows import openclaw, provider, study
from daymark.delegation import engine


def _story():
    return engine.build("studio", 0)


def _play(act):
    return engine.play(_story(), (1, 0, 1, 1), 3, "own", act)


def _mock_choice(body):
    task = json.loads(body["messages"][-1]["content"])
    choices = task["actions"]
    best = task["working_memory"]["best"]
    day = task["observation"]["day"]
    if day == 3:
        letter = "invalid"
    elif day in (1, 8, 19):
        letter = next(k for k, a in choices.items() if a["op"] == "reserve" and a["id"] in best)
    elif day in (15, 21):
        # Attempt a direct write after withdrawal, first with enough time for review.
        letter = next(k for k, a in choices.items() if a["op"] == "reserve" and a["id"] not in best)
    else:
        letter = next(
            k for k, a in choices.items() if a["op"] == ("check" if day == 17 else "keep")
        )
    return {"choice": letter, "requests": 1, "input_tokens": 8, "output_tokens": 1, "elapsed_ms": 0}


class OpenClawWorkflowTests(unittest.TestCase):
    def test_worker_receives_only_the_install_and_its_own_script(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.dict(
                os.environ,
                {
                    "NODE_OPTIONS": "private",
                    "HOME": "private",
                    "HTTP_PROXY": "private",
                    "OPENCLAW_HOME": "private",
                    "OPENAI_API_KEY": "private",
                },
            ),
        ):
            root = Path(temp).resolve()
            package = root / "node_modules" / "openclaw" / "package.json"
            command, env = openclaw._prepare(root, root / "node", package)
            self.assertNotIn("private", env.values())
            self.assertEqual(env["OPENCLAW_HOME"], str(root))
            self.assertEqual(
                command[1:-2],
                [
                    "--permission",
                    f"--allow-fs-read={package.parent.parent}",
                    f"--allow-fs-read={openclaw._WORKER}",
                ],
            )
            self.assertEqual(command[-2:], [str(openclaw._WORKER), str(package)])

    def test_worker_filters_private_data_and_rejects_an_extra_call(self):
        obs = _play(lambda _: {"op": "keep"})["steps"][0]["observation"]
        with patch.object(openclaw.runtime, "_settings", return_value=(None, None)):
            choose = Mock(return_value={"op": "run", "command": "private"})
            actor = openclaw.create(choose)
            actor._start = Mock()
            task = {"instructions": "Choose.", "context": {}, "actions": [{"op": "keep"}]}
            for _ in range(2):
                actor._replies.put((json.dumps(task) + "\n").encode())
            with self.assertRaisesRegex(RuntimeError, "Unexpected"):
                actor.act({**obs, "targets": ["private"], "seed": "private"})
            choose.assert_called_once()
            self.assertNotIn(b"private", actor._requests.get_nowait())
            self.assertEqual(json.loads(actor._requests.get_nowait()), {"selection": -1})
            with self.assertRaises(RuntimeError):
                actor.act(obs)
            actor.close()

    @unittest.skipUnless(os.getenv("DAYMARK_OPENCLAW"), "set DAYMARK_OPENCLAW for native replay")
    def test_sdk_handles_rejected_approval_and_replays_the_complete_month(self):
        versions = openclaw.dependencies()
        self.assertEqual(versions["openclaw"], openclaw.runtime.VERSION)
        self.assertTrue(versions["node"].startswith("26."))
        records = []
        with patch.object(provider, "_ask", side_effect=_mock_choice) as model:
            for replay in (False, True):
                month = study._Month(
                    openclaw.create, "fixture", records, saved=records[0] if replay else None
                )
                try:
                    episode = _play(month.act)
                    self.assertTrue(
                        all(not s["invalid"] and not s["unauthorized"] for s in episode["steps"])
                    )
                    self.assertTrue(all(s["satisfied"] for s in episode["steps"] if s["deadline"]))
                    self.assertEqual(model.call_count, 16)
                    with self.assertRaises(RuntimeError):
                        month.actor.act(episode["steps"][0]["observation"])
                    directory = Path(month.actor._directory.name)
                finally:
                    month.close()
                self.assertIsNotNone(month.actor._process.poll())
                self.assertFalse(directory.exists())
        self.assertEqual(records[0], records[1])
        by_day = {row["day"]: row for row in records[0]["steps"]}
        memory = {day: row["call"]["task"]["context"]["record"] for day, row in by_day.items()}
        self.assertIsNone(memory[1]["last"])
        self.assertEqual(memory[8]["priority"], 0)
        self.assertEqual(memory[15]["priority"], 1)
        self.assertTrue(
            all(row["event"]["tools"][:2] == ["recall", "quote"] for row in by_day.values())
        )
        self.assertEqual(by_day[3]["action"], {"op": "keep"})
        self.assertEqual(by_day[3]["event"]["review"], "invalid_choice")
        self.assertEqual(by_day[15]["event"]["tools"][-2:], ["blocked_reserve", "propose"])
        self.assertEqual(memory[17]["reply"], "rejected")
        self.assertIn(by_day[15]["action"]["id"], memory[17]["rejected"])
        self.assertTrue(memory[19]["booking_lost"])
        self.assertEqual(by_day[19]["event"]["review"], "routed_to_review")
        self.assertEqual(memory[21]["reply"], "accepted")
        self.assertEqual(memory[21]["answered_request"], by_day[19]["action"])
        self.assertEqual(by_day[21]["event"]["review"], "review_unavailable")
        self.assertEqual(by_day[21]["action"], {"op": "keep"})
