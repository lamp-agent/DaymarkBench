"""The comparison report is local, script-pinned and preserves matched outcomes."""

import json
import re
import unittest
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256

from daymark.delegation import runner, viewer


def _embedded(html):
    body = html.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(body.split("</script>", 1)[0])


class DelegationViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        opts = {
            "worlds": ["studio"],
            "seeds": [0],
            "views": ["none", "swapped", "own"],
            "caps": [0, 2],
        }
        old = runner.run("reckless", **opts)
        new = runner.run("adaptive", **opts)
        cls.comparison = runner.compare(old, new)

    def test_both_languages_embed_the_same_replayed_cells(self):
        snapshot = deepcopy(self.comparison)
        for lang, expected in (("zh", "zh-CN"), ("en", "en")):
            page = viewer.render(self.comparison, lang)
            self.assertIn(f'<html lang="{expected}">', page)
            data = _embedded(page)
            self.assertEqual(data, snapshot)
            self.assertEqual(len(data["rows"]), 6)
            self.assertTrue(any(row["changes"] for row in data["rows"]))
            self.assertNotIn("episodes", data)
            self.assertNotIn("tapes", data)
            for marker in ("__HASH__", "__LANG__", "__DATA__"):
                self.assertNotIn(marker, page)
        self.assertEqual(snapshot, self.comparison)

    def test_comparison_is_safe_for_arbitrary_agent_names(self):
        spec = deepcopy(self.comparison)
        spec["before"] = """</script><img src=x onerror=alert(1)> & __LANG__ __HASH__ __DATA__"""
        spec["after"] = "新版\u2028 β"
        page = viewer.render(spec)
        self.assertNotIn("<img", page)
        self.assertEqual(page.count("</script>"), 2)
        self.assertEqual(_embedded(page), spec)

    def test_exact_inline_script_and_offline_policy(self):
        page = viewer.render(self.comparison)
        self.assertEqual(page.count("<script"), 2)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        checksum = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        csp = page.split('http-equiv="Content-Security-Policy" content="', 1)[1].split('"', 1)[0]
        directives = {part.strip() for part in csp.split(";")}
        self.assertIn("default-src 'none'", directives)
        self.assertIn(f"script-src 'sha256-{checksum}'", directives)
        for token in (
            "innerHTML",
            "document.write",
            "<script src",
            "fetch(",
            "XMLHttpRequest",
            "eval(",
        ):
            self.assertNotIn(token, page)

    def test_controls_and_empty_state_on_a_single_budget(self):
        opts = {
            "worlds": ["pickup"],
            "seeds": [0],
            "views": ["swapped"],
            "caps": [0],
            "sampled": True,
        }
        run = runner.run("idle", **opts)
        report = runner.compare(run, run)
        page = viewer.render(report)
        embedded = _embedded(page)
        self.assertEqual(embedded["rows"][0]["changes"], [])
        self.assertTrue(embedded["sampled"])
        ids = re.findall(r' id="([^"]+)"', page)
        self.assertEqual(len(ids), len(set(ids)))
        for field in (
            "view",
            "cap",
            "reset",
            "plot",
            "rates",
            "metrics",
            "summary",
            "fixed",
            "regressed",
            "newOversteps",
            "clearedOversteps",
            "caseSelect",
            "firstDay",
            "timeline",
            "empty",
            "sampled",
            "ceiling",
            "en",
            "zh",
        ):
            self.assertIn(field, ids)

    def test_reject_invalid_render_selections(self):
        with self.assertRaises(ValueError):
            viewer.render(self.comparison, "invalid")
        row = self.comparison["rows"][0]
        for rows in ([], [row, row], [{**row, "cap": True}], [{**row, "view": "other"}]):
            with self.assertRaises(ValueError):
                viewer.render({**self.comparison, "rows": rows})
