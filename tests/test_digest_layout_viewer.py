"""Exercise both viewer languages with synthetic choices on real simulator histories."""

import io
import json
import unittest
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.digest import layout, layout_value, study
from benchmarks.digest.layout_viewer import main, render


def _fixture():
    rows = []
    for i, history in enumerate(layout.panel()):
        row = layout_value.values(history)
        row["min_contacts"] = layout_value.min_contacts(history)
        # A score map can be serialized in any order. It must not determine display order.
        row["hits"] = dict(reversed(row["hits"].items()))
        row.update(source="wait" if i < 33 else "deadline", history=history)
        rows.append(row)

    def run(key):
        def choose(history):
            return "wait" if key == "mean" else layout.menu(history, key)[0][0]

        actions = [choose(row["history"]) for row in rows]
        runs = study.evaluate(choose, 2)
        optimal = sum(
            row["hits"][action] == max(row["hits"].values())
            for row, action in zip(rows, actions, strict=True)
            if len(set(row["hits"].values())) > 1
        )
        final = [
            row["hits"][action] > 0 for row, action in zip(rows[-8:], actions[-8:], strict=True)
        ]
        return {
            "actions": actions,
            "same_tapes": {"letter": 24} if key == "both" else None,
            "first": actions[0],
            "optimal": optimal,
            "efficient": optimal,
            "deadline_correct": sum(final),
            "deadline_pairs": sum(a and b for a, b in zip(final[:4], final[4:], strict=True)),
            "calls": 100 if key == "mean" else 25,
            "summary": study.summarize(runs),
            "paired": {"gained": sum(r["success"] for r in runs), "lost": 0},
        }

    model = {
        "arms": {key: run(key) for key in layout.ARMS},
        "conflict": {"letter": 0, "first": 82, "other": 0},
        "stable": 0,
    }
    return {"models": {tag: deepcopy(model) for tag in layout.TAGS}, "panel": rows}


def payload(html):
    data = html.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(data.split("</script>", 1)[0])


class LayoutViewerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = _fixture()
        cls.page = render(cls.source)
        cls.data = payload(cls.page)

    def test_swaps_are_exact_even_when_score_keys_are_reversed(self):
        panel = self.data["panel"]
        self.assertEqual(len(panel), 41)
        self.assertEqual(sum(row["source"] == "deadline" for row in panel), 8)
        self.assertEqual(sum(len(set(row["hits"].values())) > 1 for row in panel), 26)
        for row in panel:
            self.assertEqual(row["hits"], layout_value.values(row["history"])["hits"])
            self.assertEqual(row["min_contacts"], layout_value.min_contacts(row["history"]))
            menus = row["menus"]
            for key in layout.CELLS:
                expected = [list(pair) for pair in layout.menu(row["history"], key)]
                self.assertEqual(menus[key], expected)
            first, last = menus["base"][0], menus["base"][-1]
            self.assertEqual(first, ["wait", "A"])
            self.assertEqual(menus["rows"][0], last)
            self.assertEqual(menus["letters"][0], ["wait", last[1]])
            self.assertEqual(menus["both"][0], [last[0], "A"])

    def test_all_five_arms_and_model_fallback(self):
        for tag, model in self.data["models"].items():
            self.assertEqual(set(model["arms"]), set(layout.ARMS))
            self.assertEqual(model["alwaysA"], 24)
            self.assertEqual(sum(model["conflict"].values()), 82)
            for key, arm in model["arms"].items():
                self.assertEqual(arm["actions"], self.source["models"][tag]["arms"][key]["actions"])
                self.assertEqual(arm["summary"]["paths"], 24)
                for action, row in zip(arm["actions"], self.data["panel"], strict=True):
                    self.assertIn(action, row["hits"])
        old = deepcopy(self.source)
        del old["models"]["qwen15"]
        self.assertNotIn("qwen15", payload(render(old))["models"])

    def test_language_csp_and_data_boundary(self):
        en = render(self.source, lang="en")
        self.assertIn('<html lang="en">', en)
        self.assertIn('<html lang="zh-CN">', self.page)
        self.assertEqual(payload(en), self.data)
        with self.assertRaisesRegex(ValueError, "zh or en"):
            render(self.source, lang="de")
        data = deepcopy(self.source)
        data["models"]["smol135"]["records"] = {"private": "ignored"}
        data["panel"][0]["history"][0]["observation"]["extra"] = "ignored"
        self.assertEqual(render(data), self.page)
        bad = "中文 </script><script>1</script>"
        data["panel"][0]["history"][0]["observation"]["note"] = bad
        page = render(data)
        self.assertNotIn(bad, page)
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertEqual(payload(page)["panel"][0]["history"][0]["observation"]["note"], bad)
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for forbidden in ("innerHTML", "document.write", "fetch(", "XMLHttpRequest", "<script src"):
            self.assertNotIn(forbidden, page)

    def test_misaligned_actions_are_rejected(self):
        data = deepcopy(self.source)
        data["models"]["qwen05"]["arms"]["both"]["actions"].pop()
        with self.assertRaisesRegex(ValueError, "aligned"):
            render(data)

    def test_cli_languages_and_refusal_to_overwrite(self):
        with (
            TemporaryDirectory() as folder,
            patch("benchmarks.digest.layout_viewer.read_json", return_value=self.source) as read,
            patch("benchmarks.digest.layout_results.compare", return_value=self.source) as compare,
        ):
            path = Path(folder) / "out" / "review.html"
            with redirect_stdout(io.StringIO()):
                main(["--out", str(path), "--lang", "en"])
            self.assertEqual(read.call_args.args[0].name, "layout.json")
            self.assertEqual(path.read_text(encoding="utf-8"), render(self.source, lang="en"))
            path.write_text("keep existing file", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
                main(["--out", str(path)])
            self.assertNotEqual(stop.exception.code, 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "keep existing file")
            compare.return_value = {}
            with self.assertRaisesRegex(ValueError, "summary differs"):
                render()
