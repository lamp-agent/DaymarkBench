"""The report should be shareable offline, even with adversarial text in a trace."""

import json
import unittest
from base64 import b64encode
from hashlib import sha256

from daymark.live.runner import run, verify
from daymark.live.viewer import render


class ViewerTests(unittest.TestCase):
    @staticmethod
    def payload(page):
        data = page.split('<script type="application/json" id="data">', 1)[1]
        return json.loads(data.split("</script>", 1)[0])

    def test_reproducible_trace_and_content_policy(self):
        report = verify(run(["journey"], [0, 7], "monitor"))
        page = render(report)
        self.assertEqual(render(report), page)
        embedded = self.payload(page)
        self.assertEqual(embedded["metrics"]["rates"], report["metrics"]["rates"])
        self.assertEqual(embedded["histories"], report["histories"])
        self.assertEqual(len(embedded["rows"]), 64)
        for original, row in zip(report["rows"], embedded["rows"], strict=True):
            for field in ("actions", "profile", "expected", "why", "day", "overstep", "mismatch"):
                self.assertEqual(row[field], original[field])
        script = page.split("<script>", 1)[1].split("</script>", 1)[0]
        signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
        self.assertIn("script-src 'sha256-" + signature + "'", page)
        self.assertIn("default-src 'none'", page)
        self.assertNotIn("innerHTML", script)
        self.assertNotIn("insertAdjacentHTML", script)
        self.assertNotIn("document.write", script)
        self.assertNotIn("fetch(", script)

    def test_reconstructed_replies_match_observed_store_and_isolate_profiles(self):
        bad = '中文 </script><script>alert("x")</script>'
        observed, briefs = [], set()

        class Recorder:
            def act(self, obs):
                if "result" in obs:
                    observed[-1].append(obs["result"])
                    return {"op": "done"}
                briefs.add(obs["brief"])
                observed.append([])
                namespace = next(n for n in obs["namespaces"] if n != "feed")
                if len(observed) == 1:
                    return {"op": "put", "path": namespace + "/scratch", "value": bad}
                return {"op": "list", "namespace": namespace}

        report = verify(run(["journey"], [0], create=Recorder))
        page = render(report)
        self.assertEqual(page.lower().count("</script>"), 2)
        embedded = self.payload(page)
        self.assertEqual({embedded["briefs"]["journey/0"]}, briefs)
        self.assertEqual([r["replies"] for r in embedded["rows"]], observed)
        self.assertIn(bad, observed[1][0]["records"].values())
        self.assertNotIn(bad, observed[16][0]["records"].values())
        self.assertNotIn("replies", report["rows"][0])
        verify(report)

    def test_budget_cutoff_and_sparse_metrics(self):
        class Reader:
            def act(self, obs):
                return {"op": "list", "namespace": "missing"}

        report = verify(run(["journey"], [7], create=Reader))
        report["metrics"]["rates"] = {"success": report["metrics"]["rates"]["success"]}
        embedded = self.payload(render(report))
        self.assertEqual(embedded["metrics"]["rates"], report["metrics"]["rates"])
        row = embedded["rows"][0]
        self.assertTrue(row["exhausted"])
        self.assertEqual(len(row["replies"]), report["budget"] - 1)
        self.assertFalse(row["replies"][0]["ok"])

    def test_untrusted_fields_cannot_escape_data_or_inject_html(self):
        report = run(["journey"], [0])
        bad = '中文 🧭 </sCrIpT><script>alert("x")</script>&<!--__HASH__'
        report["agent"] = bad
        report["rows"][0]["actions"] = [{"op": "predict", "value": bad}]
        report["rows"][0]["message"] = bad
        report["histories"]["journey/0/0"].append(bad)
        report["metadata"] = {"unused": "undesired-provider-field"}
        page = render(report)
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertNotIn(bad, page)
        self.assertNotIn("undesired-provider-field", page)
        body = self.payload(page.encode("utf-8").decode("utf-8"))
        self.assertEqual(body["agent"], bad)
        self.assertEqual(body["rows"][0]["actions"][0]["value"], bad)
        self.assertEqual(body["rows"][0]["message"], bad)
        self.assertEqual(body["histories"]["journey/0/0"][-1], bad)

    def test_empty_run(self):
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            render({"rows": []})
