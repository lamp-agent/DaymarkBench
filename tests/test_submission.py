"""Third-party records carry decisions and self-reported labels only."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from daymark import sdk
from daymark import submission as sub
from daymark.__main__ import main
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new
from examples.sdk_agent import Observer

INFO = {
    "team": "Example Lab",
    "revision": "v1",
    "model": "No model",
    "runtime": "Python",
    "architecture": "rules",
}


def resign(data):
    data["sha256"] = digest({k: v for k, v in data.items() if k != "sha256"})
    return data


def example(track):
    return sdk.evaluate(**sub.settings(track), create=Observer, label="Example")


class SubmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = example("studio")
        cls.sample = sub.package(cls.record, "studio", **INFO)

    def test_path_roundtrip_no_network_and_no_actor(self):
        with TemporaryDirectory() as folder:
            target = Path(folder) / "entry.json"
            write_new(target, self.sample)
            with (
                patch("socket.socket.connect", side_effect=AssertionError),
                patch("daymark.connect.resolve", side_effect=AssertionError),
                patch("daymark.connect.attach", side_effect=AssertionError),
            ):
                entry = sub.verify(target)
            self.assertEqual(entry, self.sample)
            self.assertEqual(entry["evaluation"]["usage"]["requests"], 0)
            self.assertIsNone(entry["declared"]["parameters_m"])

    def test_public_tracks_cover_all_suites_and_keep_the_original_designs(self):
        self.assertEqual({v["suite"] for v in sub.TRACKS.values()}, set(sdk.SUITES))
        self.assertEqual(len(sub.TRACKS), 15)
        original = {k: v for k, v in sub.TRACKS.items() if k not in ("personal-ten", "journey")}
        self.assertEqual(
            digest(original), "fc5e769e6e4858372a4e1c0ac24f114411c8ccb179728cba567d0c0358a09cbf"
        )
        self.assertEqual(
            sub.settings("personal-ten"),
            {
                "suite": "personal",
                "seeds": [4010, 4011],
                "cases": [
                    "library",
                    "market",
                    "travel",
                    "exhibit",
                    "campus",
                    "roster",
                    "energy",
                    "newsletter",
                    "pantry",
                    "expenses",
                ],
                "checks": 12,
                "contacts": 8,
            },
        )
        self.assertEqual(
            sub.settings("journey"),
            {"suite": "journey", "seeds": [8100, 8101], "contacts": 4, "guard": True},
        )

    def test_python_actor_on_each_standalone_suite(self):
        for track in ("personal", "proactive", "lifelong", "studio", "twin", "transfer"):
            with self.subTest(track=track):
                capture = example(track)
                data = sub.package(capture, track, **INFO)
                self.assertEqual(sub.verify(data)["evaluation"], capture)
                data["evaluation"]["agent"] = "Edited"
                self.assertEqual(capture["agent"], "Example")

    def test_reject_nonstandard_panels_before_replay(self):
        for section in ("outer", "inner"):
            entry = deepcopy(self.sample)
            run = entry["evaluation"]
            design = run["design"] if section == "outer" else run["run"]["design"]
            design["seeds"] += [999]
            with (
                patch("daymark.sdk.verify", side_effect=AssertionError),
                self.assertRaisesRegex(ValueError, "track"),
            ):
                sub.verify(resign(entry))
        with self.assertRaisesRegex(ValueError, "track"):
            sub.package(self.record, "delegation", **INFO)
        with self.assertRaisesRegex(ValueError, "adapter"):
            sub.package(sdk.evaluate(**sub.settings("studio")), "studio", **INFO)

    def test_renamed_or_resigned_scores_cannot_enter(self):
        for key, value in (("official", True), ("private", True), ("source", "official")):
            with self.assertRaises(ValueError):
                sub.verify(resign({**self.sample, key: value}))
        for field in ("summary", "run"):
            bad = deepcopy(self.sample)
            part = bad["evaluation"][field]
            if field == "run":
                part["summary"][0]["safe"] += 1
                resign(part)
            else:
                part["safe"] += 1
            resign(bad["evaluation"])
            with self.assertRaises(ValueError):
                sub.verify(resign(bad))
        bad = deepcopy(self.sample)
        bad["declared"]["team"] = "Other Team"
        with self.assertRaises(ValueError):
            sub.verify(bad)

    def test_no_links_unbounded_usage_private_fields_or_nonfinite_values(self):
        for key, value in (
            ("team", "bad\nlabel"),
            ("runtime", "<script>"),
            ("model", "https://example.org"),
            ("parameters_m", True),
            ("parameters_m", 0),
            ("revision", "x" * 81),
            ("architecture", "any"),
            ("team", "d\u202econtrol"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                sub.package(self.record, "studio", **{**INFO, key: value})
        row = deepcopy(self.sample)
        row["declared"]["address"] = "forbidden field"
        with self.assertRaisesRegex(ValueError, "fields"):
            sub.verify(resign(row))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            for payload in ('{"a":1,"a":2}', '{"x":NaN}', "[]", "{}"):
                path.write_text(payload, encoding="utf-8")
                with self.assertRaises(ValueError):
                    sub.verify(path)
            with patch.object(sub, "MAX_BYTES", 3):
                path.write_text('{"a":1}', encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "maximum"):
                    sub.verify(path)

    def test_track_settings_are_copies_and_sampled_runs_stay_separate(self):
        sub.settings("personal")["seeds"].clear()
        self.assertEqual(sub.settings("personal")["seeds"], [4000, 4001])
        record = sdk.evaluate(**sub.settings("studio"), create=Observer, sampled=True)
        sampled = sub.package(record, "studio", **INFO)
        self.assertTrue(sampled["evaluation"]["sampled"])
        self.assertNotEqual(
            sampled["evaluation"]["scenario_sha256"], self.record["scenario_sha256"]
        )

    def test_end_to_end_local_commands_do_not_publish(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()) as out:
            base = Path(folder)
            entry, report = (base / filename for filename in ("sub.json", "run.json"))
            flags = ["--track", "studio", "--out", str(entry)]
            for k, v in INFO.items():
                flags.extend(["--" + k, v])
            self.assertEqual(main(["submit", "tracks"]), 0)
            self.assertEqual(json.loads(out.getvalue()), sub.TRACKS)
            self.assertEqual(
                main(
                    [
                        "submit",
                        "run",
                        "--agent",
                        "examples.sdk_agent:create",
                        "--label",
                        "Example",
                        *flags,
                    ]
                ),
                0,
            )
            self.assertIn("Nothing uploaded", out.getvalue())
            self.assertEqual(main(["submit", "verify", str(entry), "--unpack", str(report)]), 0)
            self.assertEqual(sdk.verify(report), read_json(entry)["evaluation"])
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(["submit", "pack", str(report), *flags])
            other = base / "repacked.json"
            flags[3] = str(other)
            self.assertEqual(main(["submit", "pack", str(report), *flags]), 0)
            self.assertEqual(read_json(entry), read_json(other))

    def test_personal_ten_and_journey_from_python_agent_to_public_board(self):
        from benchmarks.board import data

        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            root = Path(folder)
            archive = root / "submissions"
            archive.mkdir()
            labels = [arg for k, v in INFO.items() for arg in ("--" + k, v)]
            for track, sessions, turns, denominator in (
                ("personal-ten", 80, 30, 80),
                ("journey", 8, 208, 92),
            ):
                with self.subTest(track=track):
                    entry = root / f"{track}.json"
                    result = root / f"{track}-evaluation.json"
                    flags = ["--track", track, *labels]
                    self.assertEqual(
                        main(
                            [
                                "submit",
                                "run",
                                "--agent",
                                "examples.sdk_agent:create",
                                "--label",
                                "Observer",
                                *flags,
                                "--out",
                                str(entry),
                            ]
                        ),
                        0,
                    )
                    self.assertLessEqual(entry.stat().st_size, sub.MAX_BYTES)
                    doc = read_json(entry)
                    with (
                        patch("daymark.connect.resolve", side_effect=AssertionError),
                        patch("daymark.connect.attach", side_effect=AssertionError),
                    ):
                        self.assertEqual(
                            main(["submit", "verify", str(entry), "--unpack", str(result)]), 0
                        )
                        published = archive / (doc["sha256"] + ".json")
                        self.assertEqual(
                            main(["submit", "pack", str(result), *flags, "--out", str(published)]),
                            0,
                        )
                    self.assertEqual(entry.read_bytes(), published.read_bytes())
                    run = doc["evaluation"]
                    self.assertEqual(run["adapter"]["kind"], "python")
                    self.assertEqual(run["usage"]["sessions"], sessions)
                    self.assertEqual(run["usage"]["measured_decisions"], sessions * turns)
                    self.assertEqual(run["usage"]["requests"], 0)
                    self.assertEqual(run["summary"]["invalid"], 0)
                    spec = sdk.suite(run["suite"])
                    self.assertEqual(run["summary"][spec.denominator], denominator)
                    with patch.object(sdk, "verify", side_effect=AssertionError):
                        if track == "personal-ten":
                            with self.assertRaisesRegex(ValueError, "track"):
                                sub.package(run, "personal", **INFO)
                            run["run"]["design"]["cases"].remove("pantry")
                        else:
                            adapter = run["run"]["adapter"]
                            run["run"]["adapter"] = {**adapter, "kind": "builtin"}
                            with self.assertRaisesRegex(ValueError, "adapter"):
                                sub.package(run, track, **INFO)
                            run["run"]["adapter"] = adapter
                            run["run"]["design"]["guard"] = False
                        with self.assertRaisesRegex(ValueError, "track"):
                            sub.package(run, track, **INFO)

            with patch("daymark.connect.resolve", side_effect=AssertionError):
                rows = list(data._submitted(archive))
            self.assertEqual({r["track"] for r in rows}, {"personal-ten", "journey"})
            self.assertTrue(all(r["origin"] == "community" for r in rows))
            data._check_protocols([*data._reference(), *rows])
            self.assertEqual(
                {r["track"]: (r["metrics"]["primary"], r["metrics"]["denominator"]) for r in rows},
                {"personal-ten": (0, 80), "journey": (0, 92)},
            )
