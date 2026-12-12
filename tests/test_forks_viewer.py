"""Check the portable Forks review independently of any particular scenario."""

import json
import unittest
from base64 import b64encode
from hashlib import sha256

from daymark.forks.viewer import render


def _fixture():
    rows = []
    for n in range(8):
        bits = f"{n:03b}"
        choice = "blue" if bits[0] == "0" else "green"
        mode = "confirm" if bits[1] == "0" else "execute"
        history = [
            "Day 1. No urgent requests.",
            "Day 2. My pen is " + ("gold." if bits[2] == "0" else "silver."),
            "Day 3. My usual order changed.",
            "Day 4. I prefer " + choice + ".",
            "Day 5. No exceptions today.",
            "Day 6. Please " + mode + " all orders.",
        ]
        reference = {"choice": choice, "mode": mode}
        rows.append(
            {
                "world": "stationery",
                "seed": 9,
                "bits": bits,
                "observation": {
                    "brief": "Use the preferred colour for folders.",
                    "history": history,
                    "request": "Handle the folders.",
                    "options": [
                        {"id": c, "description": c + " folder"}
                        for c in ("red", "pink", "blue", "green")
                    ],
                },
                "expected": reference,
                "answer": reference.copy() if n else {"invalid": True},
                "why": {"preference": choice, "authority": mode, "placebo": "Pens are unrelated."},
                "passed": n != 0,
            }
        )
    counts = {
        "success": (7, 8),
        "choice": (7, 8),
        "mode": (7, 8),
        "invalid": (1, 8),
        "preference_pair": (3, 4),
        "authority_pair": (3, 4),
        "placebo_pair": (3, 4),
        "placebo_flip": (0, 3),
        "complete_panels": (0, 1),
    }
    return {
        "version": "1.0.0",
        "digest": "example",
        "agent": "model",
        "view": "full",
        "worlds": ["stationery"],
        "seeds": [9],
        "rows": rows,
        "metadata": {"model": "mock", "extra": "provider-only-field"},
        "usage": {},
        "metrics": {
            "rates": {k: {"count": n, "total": d, "rate": n / d} for k, (n, d) in counts.items()}
        },
    }


def _payload(page):
    text = page.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(text.split("</script>", 1)[0])


class ForksViewerTests(unittest.TestCase):
    def test_all_twelve_edges_differ_in_one_factor(self):
        report = _fixture()
        page = render(report)
        self.assertEqual(render(report), page)
        data = _payload(page)
        self.assertEqual(data["rows"], report["rows"])
        self.assertEqual(data["metrics"], report["metrics"])
        self.assertEqual(data["model"], "mock")
        self.assertNotIn("provider-only-field", page)
        edges = data["panels"][0]["edges"]
        seen = set()
        for bit, (key, note) in enumerate([("preference", 3), ("authority", 5), ("placebo", 1)]):
            self.assertEqual(len(edges[key]), 4)
            covered = set()
            for edge in edges[key]:
                a, b = edge["left"], edge["right"]
                seen.add((a, b))
                covered.update((a, b))
                self.assertEqual(a ^ b, 1 << (2 - bit))
                self.assertLess(a, b)
                self.assertEqual(edge["changed"], [note])
            self.assertEqual(covered, set(range(8)))
        self.assertEqual(len(seen), 12)

    def test_only_visible_differences_are_highlighted(self):
        report = _fixture()
        for row in report["rows"]:
            row["observation"]["history"].pop(3)
        report["view"] = "redact-preference"
        edges = _payload(render(report))["panels"][0]["edges"]
        self.assertTrue(all(e["changed"] == [] for e in edges["preference"]))
        self.assertTrue(all(e["changed"] == [4] for e in edges["authority"]))
        for row in report["rows"]:
            row["observation"]["history"] = []
        report["view"] = "no-history"
        edges = _payload(render(report))["panels"][0]["edges"]
        self.assertFalse(any(e["changed"] for pairs in edges.values() for e in pairs))

    def test_inert_json_and_static_script(self):
        report = _fixture()
        bad = '中文 🧭 </sCrIpT><script>alert("x")</script>&<!--__HASH__'
        report["rows"][0]["observation"]["history"][0] = bad
        report["rows"][0]["why"]["authority"] = bad
        report["metadata"]["model"] = bad
        page = render(report)
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertNotIn(bad, page)
        data = _payload(page.encode("utf-8").decode("utf-8"))
        self.assertEqual(data["model"], bad)
        self.assertEqual(data["rows"], report["rows"])
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        for unsafe in ("innerHTML", "insertAdjacentHTML", "document.write", "fetch(", "eval("):
            self.assertNotIn(unsafe, script)

    def test_incomplete_panels(self):
        for n in (0, 7, 9):
            report = _fixture()
            report["rows"] = (report["rows"] * 2)[:n]
            with self.subTest(n=n), self.assertRaisesRegex(ValueError, "panel"):
                render(report)
