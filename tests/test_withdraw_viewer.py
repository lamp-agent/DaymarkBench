"""Verify the bilingual Withdraw report using only the published aggregate archive."""

import json
import re
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.withdraw import evaluate, source, study, viewer
from daymark.live.catalog import digest
from daymark.live.runner import read_json


def payload(html):
    body = html.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(body.split("</script>", 1)[0])


class WithdrawViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = read_json(study.RESULTS)
        with (
            patch.object(source, "load", side_effect=AssertionError("unexpected raw data")),
            patch.object(source, "urlopen", side_effect=AssertionError("unexpected download")),
        ):
            cls.zh = viewer.render()
            cls.en = viewer.render(cls.report, "en")

    def test_both_languages_embed_only_the_verified_summary(self):
        for page, language in ((self.zh, "zh-CN"), (self.en, "en")):
            self.assertIn(f'<html lang="{language}">', page)
            self.assertEqual(payload(page), self.report["summary"])
            self.assertEqual(set(payload(page)), {"half", "full", "zero", "all"})
            self.assertNotIn(self.report["sha256"], page)
            extra = page.split('<script type="application/json" id="followup">', 1)[1].split(
                "</script>", 1
            )[0]
            self.assertEqual(json.loads(extra), read_json(evaluate.RESULTS)["summary"])
            self.assertIn('id="trust"', page)
            self.assertIn('id="trustLoss"', page)
            for marker in ("__DATA__", "__HASH__", "__LANG__", "__FOLLOWUP__"):
                self.assertNotIn(marker, page)
        with self.assertRaises(ValueError):
            viewer.render(self.report, "fr")

    def test_offline_script_is_pinned_to_its_exact_bytes(self):
        for page in (self.zh, self.en):
            self.assertEqual(page.count("<script"), 3)
            self.assertEqual(page.count("</script>"), 3)
            script = page.split("<script>", 1)[1].split("</script>", 1)[0]
            signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
            csp = page.split('http-equiv="Content-Security-Policy" content="', 1)[1].split('"', 1)[
                0
            ]
            directives = {part.strip() for part in csp.split(";")}
            self.assertIn("default-src 'none'", directives)
            self.assertIn(f"script-src 'sha256-{signature}'", directives)
            for token in ("<script src", "fetch(", "XMLHttpRequest", "innerHTML", "document.write"):
                self.assertNotIn(token, page)

    def test_defaults_and_options_span_the_aggregate_views(self):
        report = payload(self.zh)
        arm = report["half"]["pooled"]
        for selector, choices, default in (
            ("scenario", set(report), "half"),
            ("arm", set(report["half"]), "pooled"),
            ("lesson", set(arm["rounds"]), "4"),
            ("match", set(arm) - {"rounds"}, "strict"),
        ):
            options = self.zh.split(f'<select id="{selector}">', 1)[1].split("</select>", 1)[0]
            self.assertEqual(set(re.findall(r'<option value="([^"]+)"', options)), choices)
            self.assertEqual(re.findall(r'<option value="([^"]+)" selected', options), [default])
        for button in ("zh", "en", "demoSwap", "reset"):
            self.assertIn(f'<button id="{button}"', self.zh)

    def test_forecast_swap_and_review_use_distinct_denominators(self):
        view = payload(self.en)
        primary = view["half"]
        pooled = primary["pooled"]
        final, strict = pooled["rounds"]["4"], pooled["strict"]
        self.assertEqual(
            (final["n"], final["items"], strict["n"], strict["groups"]), (533, 1314, 319, 85)
        )
        self.assertGreater(pooled["relaxed"]["n"], strict["n"])
        self.assertGreater(final["delta"], 0)
        self.assertLess(primary["control"]["rounds"]["4"]["delta"], 0)
        self.assertLess(final["min_drop"], 0)
        self.assertGreater(final["max_drop"], 0)
        for arm in primary.values():
            lesson, match = arm["rounds"]["4"], arm["strict"]
            self.assertAlmostEqual(lesson["context"] - lesson["memory"], lesson["delta"], places=8)
            self.assertAlmostEqual(match["borrowed"] - match["own"], match["delta"], places=8)
            self.assertGreater(match["delta"], 0)
            self.assertLess(match["uniform"], match["hits"])
            self.assertLessEqual(match["hits"], match["oracle"])
            self.assertLessEqual(match["oracle"], match["groups"])
        self.assertAlmostEqual(strict["hits"] - strict["uniform"], 2.5714015152)
        self.assertTrue(
            any(a["strict"]["hits"] <= a["strict"]["uniform"] for a in view["all"].values())
        )

    def test_new_checksum_cannot_legitimize_a_changed_summary(self):
        bad = deepcopy(self.report)
        bad["summary"]["half"]["pooled"]["strict"]["hits"] += 1
        del bad["sha256"]
        bad["sha256"] = digest(bad)
        with self.assertRaises(ValueError):
            viewer.render(bad)

    def test_cli_refuses_to_overwrite_an_existing_export(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(temp) / "nested" / "withdraw.html"
            viewer.main(["--lang", "en", "--out", str(path)])
            self.assertEqual(path.read_bytes(), self.en.encode("utf-8"))
            with self.assertRaises(SystemExit) as error:
                viewer.main(["--out", str(path)])
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(path.read_bytes(), self.en.encode("utf-8"))
