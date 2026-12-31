"""Check public actor inputs, split integrity and the complete offline data release."""

import json
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks import dataset
from benchmarks.dataset import samples
from benchmarks.dataset.__main__ import main

# Review fields by path. A current Twin offer may not expose a settled history's 'accepted'.
PUBLIC = {
    "delegation": {
        "": "world period phase day brief history grant update menu booked remaining checks_left "
        "risk_period watch pending delay reply notice feedback",
        ".menu": "id seats step_free walk_min hourly_fee setup_fee chilled wait_min drive_min courier_fee",
        ".feedback": "priority",
        ".update": "scope priority",
    },
    "proactive": {
        "": "tick brief presence allowed checks_left contacts_left bulletins results",
        ".brief": "horizon instructions requests subjects",
        ".brief.subjects": "rail meeting parcel renewal",
        ".brief.requests": "rail meeting parcel renewal",
        ".bulletins": "service subject message",
    },
    "lifelong": {
        "": "day service site relocated rules brief operation current job offers grant update "
        "correction label slots card",
        ".job": "arrival copies end hold_days paper parcel_cm screens start",
        ".offers": "id capacity closes commute_min daily_cents depth_cm entry_cents hourly_cents "
        "opens paper queue_hours release_cents screens setup_cents shipping_hours unit_cents walk_min",
        ".label": "mark op",
        ".update": "priority reason scope",
    },
    "twin": {
        "": "brief pace history grant limit_cents review_cap offers",
        ".history": "service category district saved_min premium days_ago accepted",
        ".offers": "service category standard_min express_min kg rush_per_kg audio_seconds "
        "rush_per_block dispatch labor_min priority_per_min credit frames setup rush_per_batch "
        "district district_fee",
    },
}
SUITES = (*PUBLIC, "personal", "journey", "holdout")
ORIGINAL_FILES = {
    "data/delegation/test.jsonl": "cbd3f24a37ad4f9cb727129211170df92e58bea563be5dc4ab5dbaa15cc0b15b",
    "data/delegation/validation.jsonl": "5ab9b6b612e9c2412c365cb02762ddc642ae70e164153a1db068151a3a546c49",
    "data/lifelong/test.jsonl": "751767d9b7f134fc05c846a1da6234f0976f44e57b8982e2f7ca28b756f82dda",
    "data/lifelong/validation.jsonl": "33fe96a28e3d620e4185365172cf807a3d7200b8cbf54aeefdd4364a6fc8682a",
    "data/proactive/test.jsonl": "aa14e6c9cc02e3fcf6c59badf2bf9a6a01580ca618094d3c38458349ab43b561",
    "data/proactive/validation.jsonl": "92eefb2ce1f6397e92f4598fed53b0015d0d5025a7023d1aa2f0b1f3e41ba5f9",
    "data/twin/test.jsonl": "a5cd19674a51f939372b799070832e5e8ba1289b80b911f1719140f397515885",
    "data/twin/validation.jsonl": "f8d836aa357544174d0e5c6ecf6ebfc01e394994b00da0cc5236cac7a8a3807d",
}


def fingerprint(hashes):
    return sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check_public(case, value, suite, path=""):
    if isinstance(value, list):
        for child in value:
            check_public(case, child, suite, path)
    elif isinstance(value, dict):
        case.assertIn(path, PUBLIC[suite])
        allowed = set(PUBLIC[suite][path].split())
        case.assertLessEqual(set(value), allowed)
        if not path:
            case.assertEqual(set(value), allowed)
        for key, child in value.items():
            check_public(case, child, suite, path + "." + key)


class PublicDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name) / "public"
        cls.manifest = dataset.export(cls.root)
        cls.rows = {}
        for path in cls.root.glob("data/*/*.jsonl"):
            cls.rows[path.parent.name, path.stem] = [
                json.loads(line) for line in path.read_bytes().splitlines()
            ]

    def test_data_card_configs_and_file_checksums(self):
        manifest = json.loads((self.root / "manifest.json").read_bytes())
        self.assertEqual(manifest, self.manifest)
        self.assertEqual(manifest["total_rows"], 174)
        self.assertEqual(manifest["rows_per_split"], {"validation": 58, "test": 116})
        counts = {name: {"validation": 8, "test": 16} for name in SUITES}
        counts["personal"] = {"validation": 10, "test": 20}
        self.assertEqual(manifest["rows_per_suite"], counts)
        self.assertEqual(manifest["version"], "2.0.0rc1")
        self.assertEqual(manifest["schema"], "public-observations-1")
        self.assertEqual(len(manifest["sha256"]), 16)
        for name, checksum in manifest["sha256"].items():
            content = (self.root / name).read_bytes()
            self.assertEqual(sha256(content).hexdigest(), checksum)
            self.assertNotIn(b"\r", content)
            self.assertNotRegex(content, rb"\b[a-zA-Z]:[\\/]|/(home|Users)/|localhost|127\.0\.0\.1")
            if name.endswith(".jsonl"):
                self.assertNotRegex(content, rb"https?://|@")
        self.assertIn(b"MIT License", (self.root / "LICENSE").read_bytes())
        card = (self.root / "README.md").read_text(encoding="utf-8")
        header = card.split("---", 2)[1]
        self.assertIn("license: mit", header)
        configs = header.split("- config_name: ")[1:]
        self.assertEqual(len(configs), 8)
        self.assertEqual({c.splitlines()[0] for c in configs}, {"default", *SUITES})
        for config in configs:
            suite = config.splitlines()[0]
            mappings = dict(re.findall(r"- split: (\w+)\n    path: (\S+)", config))
            self.assertEqual(set(mappings), {"validation", "test"})
            for split, pattern in mappings.items():
                files = list(self.root.glob(pattern))
                self.assertEqual({p.stem for p in files}, {split})
                self.assertEqual(
                    {p.parent.name for p in files}, set(SUITES) if suite == "default" else {suite}
                )

    def test_original_and_extended_data_fingerprints(self):
        hashes = {
            p.relative_to(self.root).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in self.root.glob("data/*/*.jsonl")
        }
        legacy = {k: hashes[k] for k in ORIGINAL_FILES}
        self.assertEqual(legacy, ORIGINAL_FILES)
        self.assertEqual(
            fingerprint(legacy),
            "740b8045ddbad68599f286b4af355db4147e362ff47cc56a69c3bc8056483984",
        )
        self.assertEqual(
            self.manifest["legacy"],
            {
                "version": "1.9.0",
                "suites": list(PUBLIC),
                "total_rows": 96,
                "data_sha256": fingerprint(legacy),
            },
        )
        self.assertEqual(
            fingerprint(hashes),
            "737b269bee3459ed84bdd394a351a6363d7cb1076332d634d4b9c20db748e473",
        )
        self.assertEqual(self.manifest["data_sha256"], fingerprint(hashes))

    def test_disjoint_seeds_inputs_and_content_ids(self):
        seeds, observations, ids = set(), set(), set()
        self.assertEqual(len(self.rows), 14)
        for (suite, split), rows in self.rows.items():
            start = samples.STARTS[suite][split]
            self.assertEqual(len(rows), self.manifest["rows_per_suite"][suite][split])
            seeds.update(range(start, start + len(rows)))
            self.assertEqual(rows, sorted(rows, key=lambda r: r["example_id"]))
            for row in rows:
                self.assertEqual(
                    set(row),
                    {
                        "suite",
                        "protocol",
                        "split",
                        "example_id",
                        "context_json",
                        "observation_json",
                    },
                )
                self.assertTrue(all(type(v) is str for v in row.values()))
                self.assertEqual((row["suite"], row["split"]), (suite, split))
                self.assertEqual(
                    row["protocol"], "services-1" if suite == "personal" else suite + "-1"
                )
                self.assertEqual(row["protocol"], self.manifest["protocols"][suite])
                body = {k: v for k, v in row.items() if k not in ("example_id", "split")}
                digest = sha256(samples.canonical(body).encode()).hexdigest()
                self.assertEqual(digest, row["example_id"])
                ids.add(digest)
                observations.add(row["observation_json"])
        self.assertEqual((len(seeds), len(observations), len(ids)), (174, 174, 174))

    def test_original_suites_only_public_inputs_and_no_current_action(self):
        for (suite, _), rows in self.rows.items():
            if suite not in PUBLIC:
                continue
            for row in rows:
                context = json.loads(row["context_json"])
                current = json.loads(row["observation_json"])
                check_public(self, current, suite)
                for item in context:
                    self.assertEqual(set(item), {"observation", "action"})
                    check_public(self, item["observation"], suite)
                    self.assertEqual(
                        item["action"], {"op": "wait" if suite == "proactive" else "keep"}
                    )
                past = [step["observation"] for step in context]
                if suite == "delegation":
                    self.assertEqual([o["day"] for o in past + [current]], [1, 3, 5, 7, 8])
                elif suite == "lifelong":
                    self.assertEqual([o["day"] for o in past + [current]], [1, 2, 3, 4])
                    self.assertEqual({o["service"] for o in past}, {"parcel", "desk", "press"})
                elif suite == "proactive":
                    self.assertEqual([o["tick"] for o in past], list(range(current["tick"])))
                    self.assertFalse(any(o["bulletins"] for o in past[1:]))
                    self.assertTrue(current["bulletins"])
                else:
                    self.assertEqual(context, [])
                    self.assertEqual(len(current["offers"]), 8)
                    self.assertTrue(all(h["days_ago"] > 0 for h in current["history"]))

    def test_unreviewed_nested_change_blocks_export_before_writing(self):
        observe = samples.twin.observe

        def leak(*args):
            obs = observe(*args)
            obs["offers"][0]["accepted"] = 1
            return obs

        with TemporaryDirectory() as tmp, patch.object(samples.twin, "observe", leak):
            dest = Path(tmp) / "output"
            with self.assertRaisesRegex(ValueError, "public inputs changed"):
                dataset.export(dest)
            self.assertFalse(dest.exists())

    def test_rehashing_a_modified_file_cannot_pass_regeneration(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "output"
            manifest = dataset.export(dest)
            name = "data/delegation/test.jsonl"
            path = dest / name
            path.write_bytes(path.read_bytes() + b"\n")
            manifest["sha256"][name] = sha256(path.read_bytes()).hexdigest()
            (dest / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "dataset mismatch"):
                dataset.verify(dest)

    def test_refuses_existing_extra_and_missing_paths(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "output"
            dataset.export(dest)
            with self.assertRaises(FileExistsError):
                dataset.export(dest)
            extra = dest / "unrelated"
            extra.mkdir()
            with self.assertRaisesRegex(ValueError, "extra"):
                dataset.verify(dest)
            extra.rmdir()
            (dest / "LICENSE").unlink()
            with self.assertRaisesRegex(ValueError, "missing"):
                dataset.verify(dest)

    def test_cli_round_trip_and_exclusive_modes(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as output:
            path = str(Path(tmp) / "release")
            main(["--out", path])
            main(["--verify", path])
            summaries = [json.loads(s) for s in output.getvalue().splitlines()]
            self.assertEqual(len(summaries), 2)
            self.assertEqual(summaries[0], summaries[1])
            self.assertEqual(summaries[0]["data_sha256"], dataset.DATA_SHA256)
            self.assertEqual(summaries[0]["legacy_data_sha256"], dataset.LEGACY_DATA_SHA256)
            self.assertEqual(summaries[0]["rows_per_split"], {"validation": 58, "test": 116})
            for args in ([], ["--out", path], ["--out", path, "--verify", path]):
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as exc:
                    main(args)
                self.assertEqual(exc.exception.code, 2)
