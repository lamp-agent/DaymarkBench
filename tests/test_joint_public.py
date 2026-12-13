"""Public evidence, file-exchange and offline replay checks."""

import json
from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from benchmarks.joint import analysis, source, study, targets, viewer
from benchmarks.joint.transport import solve
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class CompressedTests(TestCase):
    def test_repeated_classes(self):
        for bits in product([False, True], repeat=6):
            # Include unequal multiplicities on both sides.
            def row(i, bits=bits):
                return [bits[i], bits[i + 1], bits[i], bits[i + 2]]

            matrix = [row(0), row(3), row(3)]
            graph = analysis.compress(matrix)
            self.assertLessEqual(len(graph["patterns"]), 2)
            self.assertLessEqual(len(graph["capacities"]), 3)
            rebuilt = analysis.expand(graph, 3, 4)
            self.assertEqual(solve(matrix), solve(rebuilt))

    def test_histogram_checks(self):
        for capacities, patterns in [
            ([True], {"0": 1}),
            ([1], {"1": 0}),
            ([1], {"X": 1}),
            ([1], {"11": 1}),
            ([0, 1], {"01": 1}),
            ([1], {"1": True}),
        ]:
            with self.assertRaises(ValueError):
                analysis.expand({"capacities": capacities, "patterns": patterns}, 1, 1)


class ArchivedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = read_json(study.RESULTS)

    def test_reconstruct_public_endpoints_offline(self):
        with patch.object(source, "urlopen", side_effect=AssertionError("unexpected download")):
            result = study.verify(self.report)
        self.assertEqual(result["files"], source.HASHES)
        s = result["summary"]
        p = s["grid"]["5:0"]
        self.assertEqual((p["n"], p["control"], p["treated"]), (352, 186, 166))
        # Independently obtained by expanding unit masses and solving two square assignments.
        for key, units in (("lo", 1080785723), ("hi", 7326326213), ("independent", 4104476029)):
            self.assertEqual(p[key], round(units / 8625576960, 10))
        self.assertEqual(p, s["clocks"]["report"])
        self.assertFalse(p["majority"])
        self.assertEqual(len(s["tasks"]), 12)
        self.assertEqual(len(s["drop_one"]), 12)
        for row in s["drop_one"]:
            self.assertLess(row["lo"], 0.5)
            self.assertGreater(row["hi"], 0.5)
        self.assertEqual(s["sensitivity"]["matched"]["n"], 351)
        self.assertEqual(s["clocks"]["both"]["lo"], 0.0159355323)
        self.assertEqual(s["clocks"]["either"]["hi"], 0.8899977984)

    def test_rehashing_cannot_alter_replayed_score_or_graph(self):
        for case in ("score", "graph", "source"):
            result = deepcopy(self.report)
            if case == "score":
                result["summary"]["grid"]["5:0"]["lo"] = 0.0
            elif case == "graph":
                cell = next(iter(result["arithmetic"]["blocks"]["main"].values()))
                n, m = cell["n"]
                cell["graphs"]["joint"] = {"capacities": [m], "patterns": {"1": n}}
            else:
                result["files"]["fullsurvey.csv"] = "0" * 64
            result["sha256"] = digest({k: v for k, v in result.items() if k != "sha256"})
            with self.assertRaises(ValueError):
                study.verify(result)

    def test_offline_cli_and_network_opt_in(self):
        output = StringIO()
        with (
            patch.object(study, "recompute", return_value=self.report) as recompute,
            redirect_stdout(output),
        ):
            study.main(["--verify"])
            recompute.assert_not_called()
            self.assertIn("aggregate", output.getvalue())
            study.main(["--source", "some-directory", "--verify"])
            recompute.assert_called_once_with(Path("some-directory"))
            with TemporaryDirectory() as tmp:
                file = str(Path(tmp) / "new.json")
                study.main(["--fetch", "--out", file])
                recompute.assert_called_with(None)
                self.assertEqual(read_json(file), self.report)
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    study.main(["--fetch", "--out", file])
                self.assertEqual(read_json(file), self.report)
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                    study.main(["--out", file + ".other"])
        self.assertFalse(
            any(
                field in json.dumps(self.report)
                for field in ("prolific_pid", "grader_id", "startdate", "timespent_pagesubmit")
            )
        )

    def test_viewer_payload_and_policy(self):
        for lang, html_lang in (("zh", "zh-CN"), ("en", "en")):
            markup = viewer.render(self.report, lang)
            self.assertIn(f'<html lang="{html_lang}">', markup)
            script = markup.split("<script>")[1].split("</script>")[0]
            self.assertIn("sha256-" + b64encode(sha256(script.encode()).digest()).decode(), markup)
            payload = json.loads(markup.split('id="data">')[1].split("</script>")[0])
            self.assertEqual(payload.pop("allocation"), read_json(targets.RESULTS)["summary"])
            self.assertEqual(set(payload), {"clocks", "grid", "tasks", "sensitivity"})
            for key, val in payload.items():
                self.assertEqual(val, self.report["summary"][key])
            self.assertNotIn("arithmetic", payload)
            self.assertNotIn("<script src=", markup)
        with self.assertRaises(ValueError):
            viewer.render(self.report, "unknown")
