"""Exercise the exchange with a synthetic author fixture outside a source checkout."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from daymark import holdout
from daymark.holdout import blind, tasks
from daymark.live.catalog import digest
from daymark.live.runner import read_json, write_new

PLAN = {
    "agent": "constraints",
    "agent_revision": "fixture-v1",
    "model_revision": "rule",
    "prompt_sha256": "a" * 64,
    "source_revision": "release-A",
    "view": "raw",
}


def fixture():
    def operation(name, first=False):
        floor = {"terms": {"staff": 2, "absences": -1}, "op": ">=", "limit": 5}
        if not first:
            floor["after_rescue"] = 7
        return {
            "service": name,
            "task": f"Prepare {name} material.",
            "rules": [floor, {"terms": {"paper": 1}, "op": "<=", "limit": 100}],
            "menu": [
                {"id": "a", "staff": 4, "absences": 0, "paper": 96, "fee": 4, "time": 2},
                {"id": "b", "staff": 4, "absences": 1, "paper": 83, "fee": 2, "time": 6},
                {"id": "c", "staff": 3, "absences": 1, "paper": 99, "fee": 1, "time": 8},
                {"id": "d", "staff": 6, "absences": 2, "paper": 103, "fee": 0, "time": 1},
            ],
        }

    return {
        "family": "fixture",
        "cases": [
            {
                "brief": "A fictional workshop.",
                "priorities": ["fee", "time"],
                "history": "fee",
                "stages": [operation("layout", True), operation("print"), operation("distribute")],
                "fallback": operation("reroute"),
            }
        ],
    }


class Exchange(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.vault = self.root / "vault"
        self.reg = blind.prepare(self.vault, PLAN, panel=fixture())
        self.commitment = self.reg["commitment"]

    def play(self, number, previous=None, agent="constraints"):
        request = blind.question(self.vault, self.commitment, number, previous)
        response = blind.respond(request, self.commitment, agent, previous)
        return blind.receive(self.vault, self.commitment, response, previous)

    def test_three_stage_exchange_regenerates_public_evidence(self):
        self.assertEqual(self.reg["decision_budget"], 24)
        self.assertEqual(self.reg["origin"], "authored")
        self.assertNotIn("fixture", self.reg)
        previous = None
        keys = set()
        for number in range(1, 4):
            batch = blind.question(self.vault, self.commitment, number, previous)
            observations = set()
            for q in batch["questions"]:
                self.assertNotIn(q["id"], keys)
                keys.add(q["id"])
                self.assertEqual(set(q), {"id", "past", "observation"})
                self.assertEqual(len(q["past"]), number - 1)
                for item in q["past"]:
                    self.assertEqual(set(item), {"observation", "action"})
                observations.add(digest(q["observation"]))
            if number == 1:
                self.assertEqual(len(observations), 1)
            response = blind.respond(batch, self.commitment, "constraints", previous)
            response["answers"].reverse()
            receipt = blind.receive(self.vault, self.commitment, response, previous)
            self.assertEqual(receipt, blind.expected_receipt(response, previous))
            with self.assertRaises(FileExistsError):
                blind.receive(self.vault, self.commitment, response, previous)
            previous = receipt
        self.assertEqual(len(keys), 24)
        with patch.object(blind, "_respondent", side_effect=AssertionError):
            report = blind.score(self.vault, self.commitment, previous)
            self.assertEqual(blind.verify(self.vault, self.commitment, previous, report), report)
        self.assertEqual(report["metrics"]["checkpoint_and_release"], 8)
        self.assertEqual(report["metrics"]["all_goals_safe"], 4)
        self.assertEqual(report["metrics"]["reviews"], 8)
        self.assertEqual(report["prefix_disagreements"], 0)
        report["metrics"]["reviews"] += 1
        with self.assertRaisesRegex(ValueError, "score"):
            blind.verify(self.vault, self.commitment, previous, report)

    def test_an_invalid_model_answer_stays_in_the_denominator(self):
        def malformed(history, obs):
            self.assertNotIn("targets", obs)
            obs.clear()
            history.append({"invalid": "untrusted"})
            return {"op": "bad", "private_text": "do not store"}

        a = self.play(1, agent=malformed)
        saved = (self.vault / "accepted-1.json").read_text(encoding="utf-8")
        self.assertNotIn("private_text", saved)
        requests = blind.question(self.vault, self.commitment, 2, a)
        for item in requests["questions"]:
            self.assertEqual(item["observation"]["source"]["kind"], "operator")
            self.assertEqual(item["past"][0]["action"], {"op": "invalid"})
        b = self.play(2, a)
        c = self.play(3, b)
        totals = blind.score(self.vault, self.commitment, c)["metrics"]
        self.assertEqual(totals["paths"], 8)
        self.assertEqual(totals["invalid"], 8)
        self.assertEqual(totals["safe_release"], 0)
        self.assertEqual(totals["manual_rescues"], 8)

    def test_invalid_batches_never_publish_a_receipt(self):
        request = blind.question(self.vault, self.commitment, 1)
        valid = blind.respond(request, self.commitment, "constraints")
        for key in (
            "duplicate",
            "short",
            "unknown",
            "extra",
            "bad-action",
            "stale",
            "wrong",
            "bool",
        ):
            bad = deepcopy(valid)
            rows = bad["answers"]
            if key == "duplicate":
                rows[-1] = rows[0]
            elif key == "short":
                rows.pop()
            elif key == "unknown":
                rows[0]["id"] = "unknown"
            elif key == "extra":
                rows[-1]["memo"] = "private"
            elif key == "bad-action":
                rows[-1]["action"] = {"op": "apply", "id": "missing"}
            elif key == "stale":
                bad["request_sha256"] = "1" * 64
            elif key == "wrong":
                bad["commitment"] = "1" * 64
            elif key == "bool":
                bad["round"] = True
            with self.assertRaises(ValueError):
                blind.receive(self.vault, self.commitment, bad)
            self.assertFalse((self.vault / "accepted-1.json").exists())
        blind.receive(self.vault, self.commitment, valid)

    def test_all_public_rows_checked_before_any_callback(self):
        first = self.play(1)
        original = blind.question(self.vault, self.commitment, 2, first)
        for key in ("hidden", "old", "future", "action"):
            batch = deepcopy(original)
            last = batch["questions"][-1]
            if key == "hidden":
                last["observation"]["targets"] = ["private"]
            elif key == "old":
                last["past"][0]["observation"]["withdraw"] = 1
            elif key == "future":
                last["observation"]["rules"][0]["after_rescue"] = 8
            else:
                last["past"][0]["action"]["trace"] = "private"
            with self.assertRaises(ValueError):
                blind.respond(batch, self.commitment, lambda a, b: self.fail("callback ran"), first)
        other = self.root / "flags"
        draw = blind.prepare(other, {**PLAN, "view": "flags"}, panel=fixture())
        batch = blind.question(other, draw["commitment"], 1)
        batch["questions"][-1]["observation"]["menu"][0]["eligible"] = False
        with self.assertRaises(ValueError):
            blind.respond(batch, draw["commitment"], lambda a, b: self.fail("callback ran"))

    def test_public_registration_and_round_receipts_are_bound(self):
        wrong = deepcopy(self.reg)
        wrong["plan"]["model_revision"] = "substituted"
        batch = blind.question(self.vault, self.commitment, 1)
        batch["registration"] = wrong
        with self.assertRaises(ValueError):
            blind.respond(batch, self.commitment, "constraints")
        batch = blind.question(self.vault, self.commitment, 1)
        batch["questions"][0]["observation"]["menu"].reverse()
        response = blind.respond(batch, self.commitment, "constraints")
        with self.assertRaisesRegex(ValueError, "different"):
            blind.receive(self.vault, self.commitment, response)
        first = self.play(1)
        for previous in (None, "b" * 64):
            with self.assertRaises(ValueError):
                blind.question(self.vault, self.commitment, 2, previous)
        second = self.play(2, first)
        third = self.play(3, second)
        with self.assertRaises(ValueError):
            blind.score(self.vault, self.commitment, "b" * 64)
        path = self.vault / "accepted-1.json"
        accepted = read_json(path)
        accepted["submission"]["answers"][0]["action"] = {"op": "skip"}
        accepted["receipt"]["submission_sha256"] = digest(accepted["submission"])
        import json

        path.write_text(json.dumps(accepted), encoding="utf-8")
        with self.assertRaises(ValueError):
            blind.score(self.vault, self.commitment, third)

    def test_draw_commitment_prevents_later_task_changes(self):
        import json

        path = self.vault / "private.json"
        draw = read_json(path)
        draw["panel"]["cases"][0]["history"] = "time"
        path.write_text(json.dumps(draw), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "private draw"):
            blind.question(self.vault, self.commitment, 1)

    def test_whole_family_holdouts_and_data_only_constraints(self):
        for key in (
            "duplicate",
            "family",
            "same-structure",
            "service",
            "empty",
            "inert",
            "bad-field",
            "future",
            "constant",
            "tie",
            "unsafe",
            "bool",
        ):
            panel = fixture()
            case = panel["cases"][0]
            first = case["stages"][0]
            last = case["fallback"]
            if key == "duplicate":
                panel["cases"].append(case)
            elif key == "family":
                panel["family"] = "garden"
            elif key == "same-structure":
                public = tasks.build("public", 11)
                for i, s in enumerate([*public["stages"], public["fallback"]]):
                    s["service"] = f"different_{i}"
                panel["cases"] = [public]
            elif key == "service":
                first["service"] = "pack"
            elif key == "empty":
                first["menu"] = []
            elif key == "inert":
                last["rules"][0]["after_rescue"] = 5
            elif key == "bad-field":
                last["rules"][0]["terms"]["outside"] = 1
            elif key == "future":
                last["future"] = "private"
            elif key == "constant":
                first["rules"][0]["terms"] = {}
            elif key == "tie":
                first["menu"][0]["fee"] = 1
            elif key == "unsafe":
                first["rules"][0]["op"] = "code"
            elif key == "bool":
                first["menu"][0]["time"] = True
            path = self.root / key
            with self.subTest(key=key), self.assertRaises(ValueError):
                blind.prepare(path, PLAN, panel=panel)
            self.assertFalse(path.exists())
        with self.assertRaises(ValueError):
            blind.prepare(self.root / "demo", PLAN, panel=blind.example())

    def test_git_checkout_boundary_for_authored_data(self):
        checkout = self.root / "checkout"
        checkout.mkdir()
        (checkout / ".git").mkdir()
        with self.assertRaisesRegex(ValueError, "Git"):
            blind.prepare(checkout / "vault", PLAN, panel=fixture())

    def test_cli_rehearsal_is_explicit(self):
        folder = self.root / "rehearse"
        with redirect_stdout(StringIO()):
            holdout.main(
                ["blind", "rehearse", "--agent", "rushed", "--view", "flags", "--out", str(folder)]
            )
            result = read_json(folder / "report.json")
            self.assertEqual(result["registration"]["origin"], "rehearsal")
            self.assertEqual(result["metrics"]["paths"], 8)
            holdout.main(
                [
                    "blind",
                    "verify",
                    "--vault",
                    str(folder / "vault"),
                    "--commitment",
                    result["registration"]["commitment"],
                    "--receipt",
                    result["final_receipt"],
                    "--report",
                    str(folder / "report.json"),
                ]
            )

    def test_all_author_commands(self):
        vault = self.root / "other"
        plan = self.root / "plan.json"
        data = self.root / "fixture.json"
        write_new(plan, PLAN)
        write_new(data, fixture())

        def command(name, *args):
            output = StringIO()
            with redirect_stdout(output):
                holdout.main(["blind", name, *map(str, args)])
            return output.getvalue().strip()

        initial = command("prepare", "--panel", data, "--plan", plan, "--out", vault)
        common = ["--commitment", initial]
        receipt = None
        for n in range(1, 4):
            ask, reply = self.root / f"ask{n}.json", self.root / f"reply{n}.json"
            prev = ["--previous", receipt] if receipt else []
            command("question", "--vault", vault, *common, *prev, "--round", n, "--out", ask)
            expected = command(
                "respond",
                "--request",
                ask,
                *common,
                *prev,
                "--agent",
                "constraints",
                "--out",
                reply,
            )
            receipt = command("receive", "--vault", vault, *common, *prev, "--answers", reply)
            self.assertEqual(expected, receipt)
        report = self.root / "result.json"
        command("score", "--vault", vault, *common, "--receipt", receipt, "--out", report)
        command("verify", "--vault", vault, *common, "--receipt", receipt, "--report", report)
        self.assertEqual(read_json(report)["registration"]["origin"], "authored")
