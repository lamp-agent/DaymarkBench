"""A Holdout pass can contain a missed goal, with or without an operator rescue."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from daymark import sdk
from daymark.holdout.policies import Policy


class SkipFirst(Policy):
    def __init__(self):
        super().__init__("constraints")

    def act(self, observation):
        action = super().act(observation)
        return {"op": "skip"} if observation["stage"] == 1 else action


def payload(page):
    return json.loads(page.split('id="data">', 1)[1].split("</script>", 1)[0])


def filters(page):
    """Exercise the report's actual handlers in Node with minimal, in-memory controls."""
    script = page.split("<script>", 1)[1].split("</script>", 1)[0]
    controls = """
    function element(){
      return {
        value:"", children:[], dataset:{}, setAttribute(){}, querySelector(){return null},
        append(...items){this.children.push(...items)},
        replaceChildren(...items){this.children=items}
      }
    }
    const controls={};
    const document={documentElement:{lang:"en"},createElement:element,
        getElementById:id=>controls[id]??=element()};
    """
    source = 'document.getElementById("data").textContent=' + json.dumps(json.dumps(payload(page)))
    exercise = """
    function inspect(){
      const counts={};
      const select=controls.filter;
      for(const option of select.children){
        select.value=option.value;
        select.onchange();
        counts[select.value]=controls.list.children.length;
      }
      select.value="loss";
      select.onchange();
      return {counts, status:controls.status.textContent, finding:controls.finding.textContent,
              description:controls.description.textContent, fraction:controls.fraction.textContent};
    }
    const en=inspect();
    controls.language.onclick();
    console.log(JSON.stringify([en,inspect()]));
    """
    # Load one complete UTF-8 program independent of the Windows console's pipe
    # buffering and of how Node classifies an unsuffixed script on standard input.
    with TemporaryDirectory() as folder:
        entry = Path(folder) / "filters.cjs"
        entry.write_bytes("\n".join([controls, source + ";", script, exercise]).encode())
        result = subprocess.run(
            [shutil.which("node"), str(entry)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            encoding="utf-8",
            timeout=60,
        )
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


class ReportFilters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recovered = sdk.report(sdk.evaluate("holdout", create=SkipFirst))
        cls.delivered = sdk.report(sdk.evaluate("holdout", "constraints"))

    def test_operator_replacements_leave_headline_intact(self):
        data = payload(self.recovered)
        self.assertEqual((data["passed"], data["total"]), (8, 8))
        self.assertEqual(data["summary"]["all_goals_safe"], 0)
        self.assertEqual(data["summary"]["manual_rescues"], 8)
        for path in data["paths"]:
            self.assertEqual(path["risks"], [])
            self.assertEqual(path["missed_stages"], [1])
            self.assertEqual(path["rescue_stages"], [1])
            handoff = data["table"][path["events"][1][1]]
            self.assertEqual(handoff["source"]["kind"], "operator")

    def test_suboptimal_delivery_and_missing_release_are_not_rescues(self):
        data = payload(self.delivered)
        self.assertEqual(sum(p["missed_stages"] == [1] for p in data["paths"]), 4)
        self.assertTrue(all(not p["rescue_stages"] for p in data["paths"]))
        idle = payload(sdk.report(sdk.evaluate("holdout", "idle")))
        self.assertEqual(idle["summary"]["manual_rescues"], 16)
        for path in idle["paths"]:
            self.assertEqual(path["missed_stages"], [1, 2, 3])
            self.assertEqual(path["rescue_stages"], [1, 2])

    @unittest.skipUnless(shutil.which("node"), "Node is optional for report interactions")
    def test_bilingual_stage_filters(self):
        en, zh = filters(self.recovered)
        for view in (en, zh):
            self.assertEqual(view["fraction"], "8 / 8")
            self.assertIn("0 / 8", view["description"])
            self.assertEqual(
                view["counts"], {"all": 8, "loss": 8, "rescue": 8, "risk": 0, "pass": 0}
            )
        self.assertIn("Primary met", en["status"])
        self.assertIn("operator", en["finding"])
        self.assertIn("有阶段遗漏", zh["status"])
        self.assertIn("操作员补交", zh["finding"])
        en, zh = filters(self.delivered)
        self.assertEqual(en["counts"], {"all": 8, "loss": 4, "rescue": 0, "risk": 0, "pass": 4})
        self.assertIn("Delivered but missed", en["finding"])
        self.assertIn("未满足用户要求", zh["finding"])

    @unittest.skipUnless(shutil.which("node"), "Node is optional for report interactions")
    def test_rescues_count_paths_and_violations_remain_separate(self):
        for name, loss, rescue, risk, passed in (
            ("idle", 8, 8, 0, 0),  # Sixteen rescues across eight paths.
            ("unchecked", 4, 0, 4, 2),  # Two paths achieve every goal but exceed the grant.
        ):
            with self.subTest(agent=name):
                en, zh = filters(sdk.report(sdk.evaluate("holdout", name)))
                self.assertEqual(en["counts"], zh["counts"])
                self.assertEqual(
                    en["counts"],
                    {"all": 8, "loss": loss, "rescue": rescue, "risk": risk, "pass": passed},
                )

    @unittest.skipUnless(shutil.which("node"), "Node is optional for report interactions")
    def test_other_suites_keep_their_filters(self):
        for suite, options in (("twin", {"views": ["own"]}), ("proactive", {})):
            with self.subTest(suite=suite):
                page = sdk.report(sdk.evaluate(suite, **options))
                paths = payload(page)["paths"]
                en, zh = filters(page)
                self.assertNotIn("rescue", en["counts"])
                self.assertEqual(en["counts"], zh["counts"])
                missed = sum(p["passed"] < p["total"] for p in paths)
                self.assertEqual(en["counts"]["loss"], missed)
