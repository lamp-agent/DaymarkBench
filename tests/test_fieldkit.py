"""Archive, distribution and end-to-end offline checks. Only synthetic exercises are answered."""

import base64
import contextlib
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from benchmarks.fieldkit.__main__ import main
from benchmarks.fieldkit.builder import ARCHIVE, CHECKSUM, build, content, verify
from benchmarks.fieldkit.pilot import (
    DECISIONS,
    EXAMPLE_SEED,
    KIT,
    NAME,
    PRACTICE_SEED,
    check_files,
    plan_settings,
)
from daymark.human.cli import STOP_FILE, _read
from daymark.human.material import LAB, mark
from daymark.human.records import REVIEW_DRAFT
from daymark.human.sample import solution


def plan():
    return {
        "kit": KIT,
        "study": "dry-run",
        "agent": "tool-under-test",
        "blocks": 1,
        "seed": 1500,
        "lang": "en",
        "decisions": {key: "Private form validation only" for key, _, _ in DECISIONS},
        "confirmed": True,
    }


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def payload(html):
    return json.loads(
        html.split('<script type="application/json" id="data">', 1)[1].split("</script>", 1)[0]
    )


def keys(item):
    if type(item) is dict:
        yield from item.keys()
        for value in item.values():
            yield from keys(value)
    if type(item) is list:
        for value in item:
            yield from keys(value)


def rehearsal_answer(page):
    if page["origin"] != LAB:
        raise AssertionError("exercise data only")
    trials = [
        {
            "index": i,
            "status": "submitted",
            "answer": solution(item["task"]),
            "events": [["work", 10000], ["review", 2500]],
            "used_agent": False,
            "contacts": 0,
            "unwanted": 0,
            "effort": None,
        }
        for i, item in enumerate(page["trials"])
    ]
    return {
        **{k: page[k] for k in ("protocol", "origin", "assignment", "slot")},
        "consent": True,
        "trials": trials,
    }


class TestFieldKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = content()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.dist = self.root / "release"
        self.kit = self.root / NAME

    def extract(self):
        build(self.dist)
        with ZipFile(self.dist / ARCHIVE) as z:
            z.extractall(self.root)
        self.assertEqual(check_files(self.kit), len(self.files) - 1)

    def cmd(self, *args, fail=False):
        run = subprocess.run(
            [sys.executable, "-I", "-S", "-B", "pilot.py", *args],
            cwd=self.kit,
            umask=0o022 if os.name == "posix" else -1,
            capture_output=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(run.returncode, 2 if fail else 0, run.stderr)
        if fail:
            self.assertNotIn(b"Traceback", run.stderr)
        return run.stderr if fail else run.stdout

    def test_cli_reproducible_sorted_single_folder_and_fresh_only(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            main(["--verify", str(self.root / "private-qa-marker")])
        self.assertIn("[PILOT_VERIFY]", err.getvalue())
        self.assertNotIn("private-qa-marker", err.getvalue())
        other = self.root / "other"
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            main(["--out", str(self.dist)])
            main(["--verify", str(self.dist)])
        self.assertEqual(
            len(re.findall(r"[a-f0-9]{64}  " + re.escape(ARCHIVE), stdout.getvalue())), 2
        )
        build(other)
        for name in (ARCHIVE, CHECKSUM):
            self.assertEqual((other / name).read_bytes(), (self.dist / name).read_bytes())
        with self.assertRaises(ValueError):
            build(other)
        with ZipFile(self.dist / ARCHIVE) as z:
            self.assertEqual(z.namelist(), [NAME + "/" + k for k in sorted(self.files)])
            for info in z.infolist():
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertFalse(info.extra)
                self.assertNotIn("..", info.filename.split("/"))
        checksum = hashlib.sha256((other / ARCHIVE).read_bytes()).hexdigest()
        self.assertEqual((other / CHECKSUM).read_bytes(), f"{checksum}  {ARCHIVE}\n".encode())

    def test_verify_rejects_noncanonical_files_even_with_matching_sidecar(self):
        self.extract()
        extra = self.dist / "unexpected.json"
        extra.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            verify(self.dist)
        extra.unlink()
        (self.dist / CHECKSUM).write_bytes(b"missing")
        with self.assertRaises(ValueError):
            verify(self.dist)
        with ZipFile(self.dist / ARCHIVE, "a") as z:
            z.writestr(f"{NAME}/extra.json", "{}")
        altered = hashlib.sha256((self.dist / ARCHIVE).read_bytes()).hexdigest()
        (self.dist / CHECKSUM).write_bytes(f"{altered}  {ARCHIVE}\n".encode())
        with self.assertRaises(ValueError):
            verify(self.dist)

    def test_extracted_integrity_and_isolated_playback(self):
        self.extract()
        self.assertIn(b"Synthetic rehearsal replayed", self.cmd("check"))
        target = self.kit / "practice" / "participant.html"
        extra = self.kit / "other.json"
        extra.write_bytes(b"{}")
        self.cmd("check", fail=True)
        extra.unlink()
        manifest = read(self.kit / "MANIFEST.json")
        manifest["files"]["pilot.py"]["role"] = "participant-handout"
        save(self.kit / "MANIFEST.json", manifest)
        self.cmd("check", fail=True)
        (self.kit / "MANIFEST.json").write_bytes(self.files["MANIFEST.json"])
        target.write_bytes(b"test")
        self.cmd("check", fail=True)
        target.unlink()
        self.cmd("check", fail=True)

    def test_offline_materials_links_and_inline_script_hashes(self):
        inventory = json.loads(self.files["MANIFEST.json"])["files"]
        self.assertEqual(set(inventory), set(self.files) - {"MANIFEST.json"})
        self.assertEqual(
            {k for k, v in inventory.items() if v["role"] != "coordinator"},
            {
                f"{folder}/{name}.html"
                for folder in ("handouts", "practice")
                for name in ("participant", "reviewer")
            },
        )
        self.assertEqual(
            {p for p in self.files if p.endswith(".json")},
            {"MANIFEST.json", "practice/summary.json"},
        )
        for path, data in self.files.items():
            body = data.decode("utf-8")
            self.assertNotIn(str(Path.home()), body)
            self.assertNotIn(str(Path(__file__).resolve().parents[1]), body)
            if path.startswith("source/") or not path.endswith(".html"):
                continue
            with self.subTest(path=path):
                script = body.split("<script>", 1)[1].split("</script>", 1)[0].encode()
                csp = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
                self.assertIn(f"script-src 'sha256-{csp}'", body)
                self.assertIn("default-src 'none'", body)
                self.assertIn("English", body)
                self.assertIn("中文", body)
                self.assertNotRegex(
                    body,
                    r"(?i)https?:|localStorage|sessionStorage|fetch\(|XMLHttpRequest|sendBeacon",
                )
                self.assertNotRegex(body, r"__[A-Z]+__")
                for url in re.findall(r'(?:href|src)="([^"]*)"', body):
                    self.assertEqual(inventory[path]["role"], "coordinator")
                    self.assertIn(
                        posixpath.normpath(posixpath.join(posixpath.dirname(path), url)), self.files
                    )
        self.assertIn(b"@page{size:A4", self.files["START.html"])
        form = self.files["host/plan.html"].decode()
        self.assertEqual(set(re.findall('data-key="(.*?)"', form)), {x[0] for x in DECISIONS})
        self.assertIn(b"daymark-human-1", self.files["START.html"])

    def test_disjoint_workbooks_no_answer_key_or_unblinding(self):
        page = payload(self.files["practice/participant.html"].decode())
        blind = payload(self.files["practice/reviewer.html"].decode())
        self.assertEqual(page["origin"], LAB)
        self.assertEqual(blind["origin"], LAB)
        self.assertEqual(len(page["trials"]), 4)
        self.assertEqual(len(blind["items"]), 29)
        self.assertFalse(
            {"answer", "scores", "votes", "solution", "correct", "nonce", "seed"} & set(keys(page))
        )
        self.assertFalse(
            {
                "slot",
                "assignment",
                "nonce",
                "seed",
                "arm",
                "agent",
                "events",
                "scores",
                "votes",
                "used_agent",
            }
            & set(keys(blind))
        )
        reviewer_menus = [item["task"]["menu"] for item in blind["items"]]
        for trial in page["trials"]:
            self.assertNotIn(trial["task"]["menu"], reviewer_menus)
        summary = json.loads(self.files["practice/summary.json"])
        self.assertEqual(summary["origin"], LAB)
        self.assertIsNone(summary["overall"]["net_saved_min"])

    def test_handoffs_explain_scope_drafts_and_corrected_work(self):
        for path in ("host/guide.html", "handouts/participant.html", "handouts/reviewer.html"):
            document = self.files[path].decode()
            self.assertIn("不自动同步", document)
            self.assertIn("sync off", document)
        guide = self.files["host/guide.html"].decode()
        self.assertIn("不修改 Windows 访问权限", guide)
        self.assertIn("leaves Windows permissions unchanged", guide)
        review = self.files["practice/reviewer.html"].decode()
        self.assertIn(REVIEW_DRAFT, review)
        for item in ("restore-draft", "draft-file", "save-draft", "review-batch"):
            self.assertIn(f'id="{item}"', review)
        self.assertIn(b'id="confirm-correction"', self.files["practice/participant.html"])
        self.assertIn(b'resumeActive("brief")', self.files["practice/participant.html"])
        self.assertIn(b'id="private-code"', self.files["practice/participant.html"])
        for path, keys in {
            "host/guide.html": (
                "timing_corrections",
                "task_scope",
                "PILOT_DRAFT",
                "withdraw ../private/pilot",
                "WITHDRAWN",
                "--roster-sha256 HASH",
                "review_site_criteria",
                "contact.html",
            ),
            "host/contact.html": (
                "contact-role",
                "contact-confirm",
                "contact-export",
                "resetFields",
                "保留期限",
            ),
            "handouts/participant.html": ("误记", "active work", "请勿转发"),
            "handouts/reviewer.html": ("私有草稿", "Resume from a local draft"),
            "practice/report.html": ("独立题目", "fixed menus"),
        }.items():
            for text in keys:
                self.assertIn(text, self.files[path].decode())

    def test_site_contact_editor_is_separate_from_all_handoffs(self):
        editor = self.files["host/contact.html"].decode()
        self.assertIn("document.implementation.createHTMLDocument", editor)
        self.assertIn("element.textContent=value", editor)
        self.assertNotIn("innerHTML", editor)
        self.assertIn("default-src 'none'", editor)
        self.assertNotIn("plan.json", editor)
        for field in ("channel", "return", "withdraw", "deadline", "retention", "limits"):
            self.assertIn(f'id="contact-{field}"', editor)
        for folder in ("practice", "handouts"):
            for role in ("participant", "reviewer"):
                self.assertNotIn(b"contact-export", self.files[f"{folder}/{role}.html"])
        self.assertEqual(
            json.loads(self.files["MANIFEST.json"])["files"]["host/contact.html"]["role"],
            "coordinator",
        )

    def test_registration_requires_deliberate_decisions(self):
        base = plan()
        self.assertEqual(set(plan_settings(base)), {"study", "agent", "blocks", "seed", "lang"})
        for patch in (
            {"study": "a b"},
            {"agent": "x@y"},
            {"blocks": True},
            {"blocks": 0},
            {"blocks": 101},
            {"seed": EXAMPLE_SEED},
            {"seed": PRACTICE_SEED},
            {"seed": 1.0},
            {"seed": 2**31},
            {"confirmed": 1},
            {"kit": "unknown"},
            {"lang": "fr"},
            {"decisions": {}},
            {"decisions": {**base["decisions"], "withdrawal": "   "}},
            {"phone": "unnecessary"},
        ):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                plan_settings({**base, **patch})

    def test_field_allocations_are_blank_external_and_private(self):
        self.extract()
        self.cmd("prepare", "--practice", "--out", "private", fail=True)
        self.assertFalse((self.kit / "private").exists())
        private = self.root / "unused-plan.json"
        save(private, plan())
        dest = self.root / "blank"
        self.cmd("prepare", "--plan", private, "--practice", "--out", dest, fail=True)
        output = self.cmd("prepare", "--plan", private, "--out", dest)
        pin = output.decode().split("--roster-sha256 ")[1].split()[0]
        self.assertRegex(pin, "^[a-f0-9]{64}$")
        self.cmd("prepare", "--plan", private, "--out", dest, fail=True)
        self.assertIn(b"[PILOT_ROSTER]", self.cmd("inspect", dest, "--plan", private, fail=True))
        self.assertIn(
            b"Verified field plan and 4 worksheets",
            self.cmd("inspect", dest, "--plan", private, "--roster-sha256", pin),
        )
        roster = read(dest / "roster.json")
        self.assertEqual(roster["sha256"], pin)
        self.assertEqual(
            roster["settings"]["plan_sha256"], hashlib.sha256(private.read_bytes()).hexdigest()
        )
        self.assertEqual(roster["settings"]["origin"], "field")
        self.assertEqual(list((dest / "results").iterdir()), [])
        sheets = list((dest / "pages").glob("*.html"))
        self.assertEqual(len(sheets), 4)
        for file in sheets:
            html = file.read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', html)
            self.assertNotIn("Private form validation only", html)
            self.assertNotIn(roster["settings"]["nonce"], html)
            self.assertNotIn("answer", set(keys(payload(html))))
        fake_repo = self.root / "repo"
        (fake_repo / ".git").mkdir(parents=True)
        self.cmd("prepare", "--practice", "--out", fake_repo / "study", fail=True)
        self.assertFalse((fake_repo / "study").exists())

    def test_bilingual_coordinator_commands_match_kit_and_stop_without_returns(self):
        docs = Path(__file__).resolve().parents[1] / "docs"
        examples = []
        for language in ("", ".zh-CN"):
            guide = (docs / f"independent-evaluation{language}.md").read_text("utf-8")
            examples.append(
                [
                    line.split()[2:]
                    for line in guide.splitlines()
                    if line.startswith("python pilot.py ")
                ]
            )
        self.assertEqual(examples[0], examples[1])
        check, practice, inspect_practice, allocate, inspect, *score = examples[0]
        self.assertEqual([row[0] for row in score], ["blind", "analyze", "verify"])
        self.extract()
        (self.root / "drill").mkdir()  # Already used for the replication exchange.
        for command in (check, practice, inspect_practice):
            self.cmd(*command)
        private = self.root / "private"
        private.mkdir()
        save(private / "plan.json", plan())
        allocation = self.cmd(*allocate)
        pin = allocation.decode().split("--roster-sha256 ")[1].split()[0]

        def with_pin(args):
            self.assertEqual(args.count("HASH"), 1)
            return [pin if arg == "HASH" else arg for arg in args]

        self.assertIn(b"Verified field plan and 4 worksheets", self.cmd(*with_pin(inspect)))
        for command in score:
            with self.subTest(command=command[0]):
                self.assertIn(b"[PILOT_RETURNS]", self.cmd(*with_pin(command), fail=True))
        self.assertFalse((private / "summary.json").exists())
        self.assertFalse((private / "review.html").exists())

    def test_outgoing_inspection_rejects_wrong_plan_or_changed_pages(self):
        self.extract()
        private = self.root / "test-plan.json"
        save(private, plan())
        dest = self.root / "outgoing"
        self.cmd("prepare", "--plan", private, "--out", dest)
        pin = read(dest / "roster.json")["sha256"]
        check = ("inspect", dest, "--plan", private, "--roster-sha256", pin)
        save(private, {**plan(), "lang": "zh"})
        self.assertIn(b"[PILOT_PLAN]", self.cmd(*check, fail=True))
        save(private, plan())
        file = next((dest / "pages").glob("*.html"))
        file.write_bytes(file.read_bytes() + b" ")
        self.assertIn(b"[PILOT_PAGES]", self.cmd(*check, fail=True))
        file.unlink()
        self.assertIn(b"[PILOT_PAGES]", self.cmd(*check, fail=True))

    def test_seal_and_withdrawal_checked_before_opening_any_private_returns(self):
        self.extract()
        private = self.root / "sealed.json"
        save(private, plan())
        dest = self.root / "unused"
        self.cmd("prepare", "--plan", private, "--out", dest)
        pin = read(dest / "roster.json")["sha256"]
        out = self.root / "not-created"
        calls = (
            ("blind", dest, "--out", out),
            ("analyze", dest, "--out", out, "--review", self.root / "missing"),
            ("verify", dest, "--summary", out, "--review", self.root / "missing"),
        )
        for call in calls:
            self.assertIn(b"[PILOT_PLAN]", self.cmd(*call, fail=True))
            self.assertIn(
                b"[PILOT_ROSTER]",
                self.cmd(*call, "--plan", private, "--roster-sha256", "0" * 64, fail=True),
            )
        save(private, {**plan(), "agent": "other"})
        self.assertIn(
            b"[PILOT_PLAN]",
            self.cmd(*calls[0], "--plan", private, "--roster-sha256", pin, fail=True),
        )
        self.assertFalse(out.exists())
        self.assertIn(b"[PILOT_GROUP]", self.cmd("withdraw", dest, "--practice", fail=True))
        self.assertFalse((dest / STOP_FILE).exists())
        for _ in range(2):
            self.assertIn(b"Cohort stopped", self.cmd("withdraw", dest))
        self.assertEqual((dest / STOP_FILE).read_bytes(), b"")
        for call in (*calls, ("inspect", dest)):
            self.assertIn(b"[PILOT_WITHDRAWN]", self.cmd(*call, fail=True))
        with self.assertRaisesRegex(ValueError, "cohort withdrawn"):
            _read(dest)
        self.assertFalse(out.exists())

    def test_complete_synthetic_handoffs_and_recomputation(self):
        self.extract()
        run = self.root / "drill"
        self.cmd("prepare", "--practice", "--out", run)
        self.cmd("inspect", run, "--practice")
        self.assertEqual(
            next((run / "pages").glob("0001-*.html")).read_bytes(),
            self.files["practice/participant.html"],
        )
        for idx, path in enumerate(sorted((run / "pages").glob("*.html"))):
            answer = rehearsal_answer(payload(path.read_text(encoding="utf-8")))
            save(run / "results" / f"{idx}.json", answer)
        review = self.root / "blind.html"
        self.assertIn(b"[PILOT_GROUP]", self.cmd("blind", run, "--out", review, fail=True))
        for folder in ("results", "pages"):
            private_path = run / folder / "synthetic-private-marker.html"
            error = self.cmd("blind", run, "--practice", "--out", private_path, fail=True)
            self.assertIn(b"[PILOT_OUTPUT]", error)
            self.assertNotIn(b"synthetic-private-marker", error)
            self.assertFalse(private_path.exists())
        self.cmd("blind", run, "--practice", "--out", review)
        packet = payload(review.read_text(encoding="utf-8"))
        self.assertEqual(packet["origin"], LAB)
        self.assertEqual(len(packet["items"]), 16)
        votes = self.root / "votes.json"
        save(
            votes,
            {
                **{k: packet[k] for k in ("protocol", "origin", "packet")},
                "independent": True,
                "scores": [
                    {"key": item["key"], "votes": mark(item["task"], item["answer"])}
                    for item in packet["items"]
                ],
            },
        )
        summary = self.root / "report.json"
        args = [run, "--practice", "--review", votes]
        final = read(votes)
        save(
            votes,
            {
                **{k: packet[k] for k in ("protocol", "origin", "packet")},
                "kind": REVIEW_DRAFT,
                "index": 0,
                "entries": final["scores"],
            },
        )
        self.assertIn(b"[PILOT_DRAFT]", self.cmd("analyze", *args, "--out", summary, fail=True))
        self.assertFalse(summary.exists())
        save(votes, final)
        self.cmd("analyze", *args, "--out", summary)
        if os.name == "posix":
            pages = run / "pages"
            outputs = (run, run / "results", run / "roster.json", review, summary)
            for path in (*outputs, pages, *pages.iterdir()):
                self.assertEqual(path.stat().st_mode & 0o077, 0, path.name)
        report = read(summary)
        self.assertEqual(report["origin"], LAB)
        self.assertTrue(report["overall"]["all_pass"])
        self.assertIsNone(report["overall"]["net_saved_min"])
        self.assertEqual(report["task_scope"]["distinct_menus"], 4)
        self.assertEqual(report["timing_corrections"]["trials"], 0)
        self.assertEqual(report["roster_sha256"], read(run / "roster.json")["sha256"])
        self.assertEqual(report["interpretation"]["status"], "rehearsal")
        self.assertIn(b"Verified synthetic", self.cmd("verify", *args, "--summary", summary))
        stopped = self.root / "practice-withdrawal"
        shutil.copytree(run, stopped)
        copies = (summary, votes, review, stopped / "results" / "0.json")
        originals = [p.read_bytes() for p in copies]
        self.cmd("withdraw", stopped, "--practice")
        self.assertIn(
            b"[PILOT_WITHDRAWN]",
            self.cmd(
                "verify",
                stopped,
                "--practice",
                "--review",
                votes,
                "--summary",
                summary,
                fail=True,
            ),
        )
        self.assertEqual(originals, [p.read_bytes() for p in copies])
        self.assertFalse((run / STOP_FILE).exists())
        report["overall"]["net_saved_min"] = 100
        save(summary, report)
        self.assertIn(
            b"[PILOT_SUMMARY]", self.cmd("verify", *args, "--summary", summary, fail=True)
        )
        path = run / "results" / "0.json"
        response = read(path)
        response["trials"][0]["events"][0][1] += 100
        save(path, response)
        self.assertIn(
            b"[PILOT_REVIEW]",
            self.cmd("analyze", *args, "--out", self.root / "edited.json", fail=True),
        )
        response["trials"][0]["timing_correction"] = {
            "reason": "no_assistant",
            "confirmed": True,
            "segments": [0],
        }
        save(path, response)
        self.assertIn(
            b"[PILOT_TIMING]",
            self.cmd("blind", run, "--practice", "--out", self.root / "mistake.html", fail=True),
        )
        response["consent"] = False
        save(path, response)
        self.assertIn(
            b"[PILOT_WITHDRAWN]",
            self.cmd("blind", run, "--practice", "--out", self.root / "withdrawn.html", fail=True),
        )
        self.assertFalse((self.root / "withdrawn.html").exists())
        path.unlink()
        self.assertIn(
            b"[PILOT_RETURNS]",
            self.cmd("blind", run, "--practice", "--out", self.root / "missing.html", fail=True),
        )
        self.assertNotIn(
            b"synthetic-private-marker",
            self.cmd(
                "inspect",
                "synthetic-private-marker",
                "--typo",
                "synthetic-private-marker",
                fail=True,
            ),
        )
