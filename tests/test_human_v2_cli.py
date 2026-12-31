"""Private collection boundaries, isolated HTML, and offline command round trips."""

import json
import re
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark.human import cli
from daymark.human.material import LAB
from daymark.human.sample import demo, synthetic
from daymark.human.view import render
from daymark.live.runner import read_json, write_new


def payload(path):
    content = path.read_text(encoding="utf-8")
    return json.loads(
        content.split('<script type="application/json" id="data">')[1].split("</script>")[0]
    )


class HumanCommands(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.runpath = self.root / "private"
        self.plan = self.root / "plan.md"
        self.plan.write_text("Test plan for command validation only.", encoding="utf-8")

    def invoke(self, *args, code=0):
        out, err = StringIO(), StringIO()
        actual = 0
        with redirect_stdout(out), redirect_stderr(err):
            try:
                cli.main([str(a) for a in args])
            except SystemExit as exc:
                actual = exc.code
        self.assertEqual(actual, code, err.getvalue())
        return out.getvalue(), err.getvalue()

    def prepare(self, code=0):
        return self.invoke(
            "prepare",
            "--plan",
            self.plan,
            "--out",
            self.runpath,
            "--agent",
            "tool-01",
            "--study",
            "site-a",
            "--seed",
            137,
            "--blocks",
            1,
            "--lang",
            "en",
            code=code,
        )

    def test_fresh_private_materials_distribute_one_assignment_at_a_time(self):
        self.prepare()
        self.prepare(code=2)
        roster = read_json(self.runpath / "roster.json")
        self.assertEqual(
            roster["settings"]["plan_sha256"], sha256(self.plan.read_bytes()).hexdigest()
        )
        self.assertEqual(roster["settings"]["origin"], "field")
        pages = sorted((self.runpath / "pages").glob("*.html"))
        self.assertEqual(len(pages), 4)
        for path in pages:
            data = payload(path)
            self.assertEqual(roster["slots"][data["slot"]], data["assignment"])
            self.assertEqual(len(data["trials"]), 4)
            text = path.read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', text)
            self.assertNotIn(roster["settings"]["nonce"], text)
            self.assertNotIn("site-a", text)
            self.assertNotIn(self.plan.read_text(), text)
            self.assertNotIn("solution", text)
            self.assertNotIn("plan_sha256", text)
            for other in roster["slots"]:
                if other != data["slot"]:
                    self.assertNotIn(other, text)
        result = self.runpath / "review.html"
        self.invoke("blind", self.runpath, "--out", result, code=2)
        self.assertFalse(result.exists())
        # Practice records are kept separate even when their count matches.
        for i, record in enumerate(synthetic()[1][:4]):
            write_new(self.runpath / "results" / f"{i}.json", record)
        self.invoke("blind", self.runpath, "--out", result, code=2)
        self.assertFalse(result.exists())

    def test_avoid_collecting_in_repository_or_without_a_plan(self):
        self.plan.write_text(" ", encoding="utf-8")
        self.prepare(code=2)
        self.assertFalse(self.runpath.exists())
        self.plan.write_text("Private plan", encoding="utf-8")
        for base in (Path(__file__).parent, self.root):
            if base == self.root:
                (base / ".git").mkdir()
            with self.assertRaisesRegex(ValueError, "outside"):
                cli._private(base / "any" / "personal.json")

    def test_private_cli_stops_before_reading_returns_if_plan_or_pin_is_missing(self):
        out, _ = self.prepare()
        pin = read_json(self.runpath / "roster.json")["sha256"]
        self.assertIn(pin, out)
        target = self.root / "should-not-exist"
        confirm = ["--plan", self.plan, "--roster-sha256", pin]
        commands = [
            ("blind", self.runpath, "--out", target),
            ("analyze", self.runpath, "--review", self.root / "votes", "--out", target),
            ("verify", target, "--review", self.root / "votes", "--run", self.runpath),
        ]
        with patch.object(cli, "_read", side_effect=AssertionError("opened private returns")):
            for command in commands:
                for missing in ([], confirm[:2], confirm[2:], [*confirm[:-1], "e" * 64]):
                    self.invoke(*command, *missing, code=2)
            self.plan.write_text("Revised instructions", encoding="utf-8")
            for command in commands:
                _, err = self.invoke(*command, *confirm, code=2)
                self.assertIn("plan differs", err)
            for _ in range(2):
                self.invoke("withdraw", self.runpath)
            self.assertEqual((self.runpath / cli.STOP_FILE).read_bytes(), b"")
            for command in commands:
                _, err = self.invoke(*command, *confirm, code=2)
                self.assertIn("cohort withdrawn", err)
        self.assertFalse(target.exists())

    def test_practice_is_completely_offline_and_has_no_privileged_inputs(self):
        dest = self.root / "practice"
        out, _ = self.invoke("demo", "--out", dest)
        self.assertIn("Synthetic", out)
        self.invoke("demo", "--out", dest, code=2)
        for path in dest.glob("*.html"):
            page = path.read_text(encoding="utf-8")
            self.assertIn('<html lang="zh-CN">', page)
            self.assertIn("default-src 'none'", page)
            self.assertIn("form-action 'none'", page)
            self.assertNotIn("fetch(", page)
            self.assertNotIn("localStorage", page)
            self.assertNotIn("sessionStorage", page)
            self.assertNotIn("https://", page)
            self.assertNotIn("http://", page)
            script = page.split("<script>")[1].split("</script>")[0]
            sig = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
            self.assertIn("sha256-" + sig, page)
            ids = re.findall(r' id="([^"]+)"', page)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(payload(path)["origin"], LAB)
        page, review, summary = demo()
        self.assertEqual(page, payload(dest / "participant.html"))
        self.assertEqual(review, payload(dest / "reviewer.html"))
        with self.assertRaises(ValueError):
            render(page, "invalid")
        self.assertNotIn("<img", render({"agent": "</script><img src=x>"}))
        self.invoke("verify")
        self.invoke("verify", dest / "summary.json")
        write_new(dest / "bad.json", {**summary, "origin": "field"})
        self.invoke("verify", dest / "bad.json", code=2)
        self.invoke("verify", dest / "summary.json", "--review", self.root / "x", code=2)

    def test_rehearse_collector_and_reviewer_commands_with_synthetic_inputs(self):
        # No field observation is created. Feed tagged fixtures through the command wiring.
        roster, data, review = synthetic()
        results = self.runpath / "results"
        results.mkdir(parents=True)
        write_new(self.runpath / "roster.json", roster)
        for j, r in enumerate(data[::-1]):
            write_new(results / f"{j}.json", r)
        file = self.runpath / "votes.json"
        show = self.runpath / "blind.html"
        summary = self.runpath / "summary.json"
        write_new(file, review)
        initial_plan = self.plan.read_bytes()
        rehearsal = json.dumps(["synthetic", roster["protocol"]], separators=(",", ":")).encode()
        self.plan.write_bytes(rehearsal)
        seal = ["--plan", self.plan, "--roster-sha256", roster["sha256"]]
        with patch.object(cli, "FIELD", LAB):
            self.invoke("blind", self.runpath, "--out", show, *seal)
            self.assertEqual(payload(show), demo()[1])
            self.invoke("analyze", self.runpath, "--review", file, "--out", summary, *seal)
            self.assertEqual(read_json(summary), demo()[2])
            self.invoke("verify", summary, "--review", file, "--run", self.runpath)
            verify = (
                "verify",
                summary,
                "--review",
                file,
                "--run",
                self.runpath,
                "--plan",
                self.plan,
            )
            self.plan.write_bytes(initial_plan)
            self.invoke(*verify, code=2)
            self.plan.write_bytes(rehearsal)
            self.invoke(*verify)
            self.invoke(
                "analyze",
                self.runpath,
                "--review",
                file,
                "--out",
                results / "report.json",
                *seal,
                code=2,
            )
            self.invoke("analyze", self.runpath, "--review", file, "--out", summary, *seal, code=2)
            self.invoke("verify", summary, "--run", self.runpath, code=2)
            another = self.runpath / "duplicate.json"
            another.write_text('{"record":0,"record":"PRIVATE"}', encoding="utf-8")
            _, err = self.invoke(
                "analyze",
                self.runpath,
                "--review",
                another,
                "--out",
                self.root / "ignored",
                *seal,
                code=2,
            )
            self.assertNotIn("PRIVATE", err)
            self.assertFalse((self.root / "ignored").exists())
        self.invoke("verify", summary, "--review", file, "--run", self.runpath, code=2)
