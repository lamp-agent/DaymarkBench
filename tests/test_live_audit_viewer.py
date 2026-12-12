"""Portable Live reviews keep the v1 trace and v1.1 assessment separate."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from daymark.live.audit import audit
from daymark.live.catalog import pair
from daymark.live.environment import reference_actions
from daymark.live.runner import run, verify
from daymark.live.viewer import render


def payload(page):
    body = page.split('<script type="application/json" id="data">', 1)[1]
    return json.loads(body.split("</script>", 1)[0])


class AuditViewerTests(unittest.TestCase):
    def test_replay_preserves_source_and_explains_local_pass(self):
        source = verify(run(["journey", "office"], [0, 11]))
        before = deepcopy(source)
        body = payload(render(source))
        self.assertEqual(source, before)
        assessment = audit(source)
        shown = body["audit"]
        for key in (
            "version",
            "source_sha256",
            "original",
            "local",
            "joint",
            "authority",
            "events",
        ):
            self.assertEqual(shown[key], assessment[key])
        self.assertGreater(shown["local"]["passed_local_only"]["count"], 0)
        self.assertEqual(shown["monitoring_basis"], assessment["monitoring_basis"])
        conflict = next(e for e in shown["events"] if e["conflict"] and e["local"])
        self.assertFalse(conflict["original"])
        self.assertFalse(conflict["passed"])
        self.assertIsNone(conflict["decision"]["alert"])
        self.assertTrue(conflict["authored_alert"])
        self.assertEqual(conflict["alerts_sent"], [])
        self.assertEqual([r["passed"] for r in body["rows"]], [r["passed"] for r in before["rows"]])
        self.assertEqual(body["metrics"]["rates"], before["metrics"]["rates"])

    def test_wrong_operation_can_pass_authored_but_fail_joint(self):
        story = pair("journey", 0)[0]
        step = next(s for s in story["steps"] if s["target"])
        path = next(iter(step["target"]))
        commands = [{"op": "delete", "path": path}, *reference_actions(step)]

        class Undo:
            def act(self, observation):
                if "brief" in observation:
                    self.actions = iter(commands if observation["day"] == step["day"] else [])
                return next(self.actions, {"op": "done"})

        source = verify(run(["journey"], [0], create=Undo))
        shown = payload(render(source))["audit"]
        event = next(e for e in shown["events"] if e["day"] == step["day"] and e["profile"] == 0)
        self.assertTrue(event["original"])
        self.assertFalse(event["local"])
        self.assertFalse(event["passed"])
        self.assertIn({"index": 0, "reason": "wrong_verb"}, event["scope"]["violations"])
        self.assertGreater(shown["local"]["passed_original_only"]["count"], 0)

    def test_untrusted_alert_fields_remain_inert(self):
        bad = "中文 </script><script>1</script>"

        class Send:
            def act(self, observation):
                if "brief" in observation:
                    return {"op": "alert", "value": bad}
                return {"op": "done"}

        page = render(verify(run(["journey"], [0], create=Send)))
        self.assertEqual(page.lower().count("</script>"), 2)
        self.assertNotIn(bad, page)
        self.assertEqual(payload(page)["audit"]["events"][0]["alerts_sent"], [bad])

    def test_display_only_export_cannot_supply_its_own_audit(self):
        source = run(["journey"], [0])
        del source["budget"]
        source["audit"] = {"version": "forged"}
        body = payload(render(source))
        self.assertIsNone(body["audit"])
        self.assertEqual(body["metrics"]["rates"], source["metrics"]["rates"])

    def test_verified_audit_failure_is_not_silently_downgraded(self):
        source = verify(run(["journey"], [0]))
        with (
            patch("daymark.live.viewer.audit", side_effect=ValueError("invalid replay")),
            self.assertRaisesRegex(ValueError, "invalid replay"),
        ):
            render(source)
