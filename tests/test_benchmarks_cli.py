"""Keep interactive command forwarding separate from fixed offline replays."""

import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from benchmarks import __main__ as cli


class BenchmarksEntryTests(unittest.TestCase):
    def test_forward_exact_arguments_and_help(self):
        routes = [
            (["live"], "daymark.live"),
            (["forks"], "daymark.forks"),
            (["watch"], "daymark.watch"),
            (["repair"], "benchmarks.repair"),
            (["digest"], "benchmarks.digest"),
            (["delegation"], "daymark.delegation"),
            (["delegation", "study"], "benchmarks.delegation.study"),
            (["repair", "regression"], "benchmarks.repair.regression"),
        ]
        with patch.object(subprocess, "run") as run:
            run.return_value.returncode = 0
            for prefix, target in routes:
                for rest in (["--help"], ["demo", "--out", "folder one", "--", "-a", "b;c", ""]):
                    with self.subTest(prefix=prefix, rest=rest):
                        cli.main([*prefix, *rest])
                        run.assert_called_once_with(
                            [sys.executable, "-B", "-m", target, *rest], check=False
                        )
                        run.reset_mock()

    def test_nonzero_exit_propagates(self):
        with patch.object(subprocess, "run") as run:
            run.return_value.returncode = 7
            with self.assertRaises(SystemExit) as exc:
                cli.main(["delegation", "demo", "--out", "existing"])
            self.assertEqual(exc.exception.code, 7)

    def test_replays_are_fixed_and_offline(self):
        commands = [
            ["benchmarks.live.verify"],
            ["benchmarks.forks.study", "qwen", "--verify"],
            ["benchmarks.repair", "study", "--verify"],
            ["benchmarks.digest", "--verify"],
            ["benchmarks.watch_study", "--verify"],
            ["benchmarks.delegation.study", "--verify"],
        ]
        with patch.object(subprocess, "run") as run, redirect_stdout(StringIO()) as out:
            run.return_value.returncode = 0
            cli.main(["verify"])
            self.assertEqual(run.call_count, len(commands))
            for call, cmd in zip(run.call_args_list, commands, strict=True):
                self.assertEqual(
                    call.args[0], [sys.executable, "-B", "-E", "-S", "-X", "utf8", "-m", *cmd]
                )
                self.assertEqual(call.kwargs["cwd"], cli.ROOT)
            for label in ("Live", "Forks", "Repair", "Digest", "Watch", "Delegation"):
                self.assertIn("PASS " + label + "\n", out.getvalue())
            run.reset_mock()
            filename = "saved traces/my policy.json"
            cli.main(["verify", "--delegation", filename])
            self.assertEqual(run.call_count, len(commands) + 1)
            self.assertEqual(
                run.call_args.args[0][-3:],
                ["daymark.delegation", "verify", str(Path(filename).absolute())],
            )

    def test_failure_reports_track_and_continues(self):
        with (
            patch.object(subprocess, "run") as run,
            redirect_stdout(StringIO()) as out,
            redirect_stderr(StringIO()) as err,
            self.assertRaises(SystemExit) as exc,
        ):
            run.side_effect = [subprocess.CompletedProcess([], code) for code in (0, 2, 0, 0, 0, 0)]
            cli.main(["verify"])
        self.assertEqual(exc.exception.code, 1)
        self.assertIn("FAIL Forks", err.getvalue())
        self.assertIn("PASS Delegation", out.getvalue())
        self.assertNotIn("PASS Forks", out.getvalue())

    def test_reject_inference_or_write_arguments_before_running(self):
        with patch.object(subprocess, "run") as run, redirect_stderr(StringIO()):
            for args in (
                [],
                ["other"],
                ["verify", "--agent", "untrusted:create"],
                ["verify", "--out", "out.json"],
                ["verify", "--delegation"],
                ["verify", "--fetch"],
            ):
                with self.assertRaises(SystemExit) as exc:
                    cli.main(args)
                self.assertEqual(exc.exception.code, 2)
            run.assert_not_called()

    def test_live_help_smoke(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "benchmarks", "live", "--help"],
            cwd=cli.ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("validate", result.stdout)
        self.assertIn("crossover", result.stdout)
