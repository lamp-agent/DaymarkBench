"""Check the empirical release against the action histories and stored model scores."""

from copy import deepcopy
from unittest import TestCase

from benchmarks.digest import deadline, models, probe, study
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class MatchedCPUTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = models.compare()
        cls.models = cls.report["models"]

    def test_all_public_scores_and_inputs(self):
        self.assertEqual(digest(self.report), digest(read_json(models.RESULTS)))
        self.assertEqual(self.report["total_unique_calls"], 601)
        self.assertEqual(self.report["total_input_tokens"], 204174)
        self.assertEqual(self.report["deadline_calls"], 360)
        self.assertFalse(self.report["all_gain"])
        for tag in models.TAGS:
            record = read_json(models.DATA / (tag + ".json"))
            used = set()
            for data in record["arms"].values():
                prompts = [h for node in data["nodes"] for h in node["prompts"]]
                self.assertEqual(
                    sum(record["records"][k]["tokens"] for k in prompts), data["input_tokens"]
                )
                self.assertEqual(len(prompts), len(set(prompts)))
                self.assertEqual(len(prompts), data["calls"])
                used.update(prompts)
            self.assertEqual(used, set(record["records"]))

    def test_balanced_exposure_and_non_wait_A(self):
        counts = {
            "smol135": (148, 147, 115, 114, 1),
            "smol360": (148, 119, 115, 86, 27),
            "qwen05": (146, 98, 114, 68, 40),
        }
        for tag, (exposed, chosen, alternative, picked, wait) in counts.items():
            mean = self.models[tag]["arms"]["mean"]
            audit = mean["letter_audit"]
            self.assertEqual(audit["offered"], dict.fromkeys("ABCDEF", exposed))
            self.assertEqual(audit["chosen"]["A"], chosen)
            self.assertEqual(sum(audit["chosen"].values()), 6 * mean["decisions"])
            self.assertEqual(
                audit["a_on_other_action"],
                {"available": alternative, "a_chosen": picked, "wait_chosen": wait},
            )
            self.assertEqual(alternative, exposed - mean["decisions"])

    def test_qwen_reversal(self):
        q = self.models["qwen05"]
        self.assertEqual(
            q["mean_minus_fixed"],
            {
                "both": 0,
                "gained": 0,
                "lost": 2,
                "neither": 22,
                "net": -2,
                "first_different_action": [0, 4, 4, 0, 0, 6],
                "same_tape": 10,
            },
        )
        self.assertEqual(q["arms"]["fixed"]["ceiling"], [22, 19, 19, 4, 3, 2, 2])
        self.assertEqual(q["arms"]["mean"]["ceiling"], [22, 19, 19, 12, 9, 6, 0])

    def test_empirical_losses_by_stage(self):
        for tag, data in self.models.items():
            for r in data["arms"].values():
                self.assertEqual(r["first"], "wait")
                self.assertEqual(r["summary"]["contacts"], 0)
                self.assertEqual(r["summary"]["oversteps"], 0)
                self.assertEqual(r["ceiling_at_used_cap"], 8)
                self.assertEqual(len(r["lost"]), 6)
                if tag.startswith("smol"):
                    self.assertEqual(r["wait_steps"], 144)
                    self.assertEqual(r["lost"], [3, 0, 11, 2, 2, 4])
                for k, loss in enumerate(r["lost"]):
                    nodes = [n for n in r["examples"] if n["stage"] == k]
                    self.assertEqual(sum(n["loss"] for n in nodes), loss)
                    for n in nodes:
                        self.assertIsNone(n["history"][-1]["action"])
                        self.assertEqual(n["prefix"], digest(n["history"]))
                        self.assertEqual(
                            n["loss"], max(n["values"].values()) - n["values"].get(n["action"], 0)
                        )
                self.assertEqual(sum(r["lost"]), 22 - r["summary"]["success"])
            self.assertEqual(data["enforced_minus_mean"]["same_tape"], 24)

    def test_deadline_slots_and_missing_note(self):
        for tag, model in self.models.items():
            archive = read_json(models.DATA / ("deadline-" + tag + ".json"))
            data = model["deadline"]
            self.assertEqual(len(archive["records"]), 120)
            for method in probe.METHODS:
                decisions = data["slot_choices"][method]
                row = data["slot_only"][method]
                self.assertEqual(row["contacts"], 4)
                self.assertEqual(row["margin_rises"], data["summaries"][method]["margin_rises"])
                hits = []
                for c, r, action in zip(deadline.PANEL, archive["rows"], decisions, strict=True):
                    evidence = r["decisions"][method]
                    slot = "pm" if evidence["pm"] > evidence["am"] else "am"
                    self.assertEqual(action, ("set_" if c.renew else "offer_") + slot)
                    hits.append(slot == ("am" if c.intent == "once" else "pm"))
                self.assertEqual(sum(hits), row["correct"])
                self.assertEqual(
                    [a and b for a, b in zip(hits[:4], hits[4:], strict=True)], row["pair_hits"]
                )
                self.assertEqual(row["correct_pairs"], sum(row["pair_hits"]))
            self.assertEqual(data["slot_only"]["absent"]["correct"], 4)
            self.assertEqual(data["slot_only"]["absent"]["changed"], 0)
            self.assertEqual(data["summaries"]["absent"]["correct_pairs"], 0)

    def test_resealed_score_disagreement(self):
        src = read_json(models.DATA / "qwen05.json")
        bad = deepcopy(src)
        k = bad["arms"]["fixed"]["nodes"][0]["prompts"][0]
        bad["records"][k]["scores"][0] = -1e20
        bad["sha256"] = digest({k: v for k, v in bad.items() if k != "sha256"})
        with self.assertRaises(ValueError):
            models.checkpoint(bad)

    def test_shared_histories_across_arms(self):
        for tag in models.TAGS:
            arms = read_json(models.DATA / (tag + ".json"))["arms"]
            for key in ("fixed", "mean", "enforced"):
                arm = arms[key]
                runs = study.replay(arm["tapes"], 2)
                all_prefixes = models._prefixes(runs)
                for row in arm["nodes"]:
                    self.assertIn(row["prefix"], all_prefixes)
                self.assertEqual(
                    arms["mean"]["nodes"][0]["prompts"][0], arm["nodes"][0]["prompts"][0]
                )
