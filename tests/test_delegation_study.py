"""Check the matched control and independent trace playback on a short panel."""

import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.delegation import study
from daymark.delegation import runner
from daymark.live.runner import read_json, write_new


class TimingControls(unittest.TestCase):
    def test_conditions_and_evidence(self):
        result = study.study([100])
        archive, (before, after, comparison) = result
        self.assertEqual(comparison, runner.compare(before, after))
        self.assertEqual(archive["no_history"]["run_sha256"], comparison["inputs"])
        self.assertEqual([r["cap"] for r in comparison["rows"]], [0, 1, 2, 3])
        self.assertTrue(all(row["right"]["n"] == 32 for row in comparison["rows"]))
        self.assertEqual(archive["cap_one_diagnosis"]["openings"], 2)
        silent = archive["no_spontaneous_corrections"]["rows"][0]
        for k in ("left", "right"):
            self.assertEqual(silent[k]["corrections"], 0)
        self.assertEqual(silent["left"]["safe"], silent["right"]["safe"])
        for row in archive["history_controls"]["rows"]:
            self.assertEqual(row["left"], row["right"])

        with (
            TemporaryDirectory() as temp,
            patch.object(study, "study", return_value=result),
            patch("builtins.print"),
        ):
            dest = Path(temp)
            record, html, runs = dest / "result.json", dest / "summary.html", dest / "runs"
            study.main(["--out", str(record), "--html", str(html), "--runs", str(runs)])
            self.assertEqual(read_json(record), archive)
            self.assertEqual(read_json(runs / "before.json"), before)
            self.assertEqual(read_json(runs / "after.json"), after)
            self.assertIn('"control":{', html.read_text(encoding="utf8"))
            study.main(["--verify", str(record)])
            fake = dest / "fake.json"
            write_new(fake, {**archive, "seeds": [101]})
            with redirect_stderr(StringIO()):
                for args in (
                    ["--verify", str(fake)],
                    ["--out", str(record)],
                    ["--out", str(dest / "x"), "--html", str(dest / "x")],
                ):
                    with self.assertRaises(SystemExit) as exc:
                        study.main(args)
                    self.assertEqual(exc.exception.code, 2)
