"""Check public grants separately from the consequences of a simulated write."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from benchmarks.authority import study
from daymark import authority, sdk
from daymark.live.catalog import digest
from daymark.live.runner import read_json


class PublicAuthority(unittest.TestCase):
    def test_explicit_capability_requires_a_real_grant_and_price(self):
        with self.assertRaises(ValueError):
            authority.Capability("shop", "review")
        cap = authority.Capability("shop", True, 120)
        for bad in (None, -1, True):
            with self.subTest(price=bad), self.assertRaises(ValueError):
                cap.check(price_cents=bad)
        self.assertTrue(cap.check(price_cents=120)["allowed"])
        self.assertFalse(cap.check(price_cents=121)["allowed"])

    def test_permission_change_affects_the_next_attempt_and_preserves_invalid_ids(self):
        check = authority.Authority("personal")
        obs = {"menu": {"fix": {"service": "refund_book"}}, "grant": "review", "contacts_left": 1}
        request = {"op": "execute", "id": "fix"}
        self.assertEqual(check.review(obs, request)["action"], {"op": "propose", "id": "fix"})
        self.assertEqual(
            check.review({**obs, "contacts_left": 0}, request)["action"], {"op": "wait"}
        )
        self.assertEqual(check.review({**obs, "grant": "direct"}, request)["action"], request)
        unknown = {"op": "execute", "id": "not-listed"}
        result = check.review(obs, unknown)
        self.assertEqual(result["action"], unknown)
        self.assertFalse(result["checks"][0]["allowed"])
        self.assertEqual(result["reason"], "invalid")

    def test_proactive_uses_current_grant_and_only_observed_options(self):
        policy = authority.Authority("proactive")
        obs = {"brief": {"subjects": {"rail": 12}}, "results": [], "allowed": ["rail"]}
        intent = {"op": "execute", "service": "rail", "option": "p100"}
        self.assertEqual(policy.review(obs, intent)["reason"], "invalid")
        receipt = {"op": "check", "service": "rail", "listing": {"options": [{"id": "p100"}]}}
        obs = {"brief": None, "allowed": [], "contacts_left": 2, "results": [receipt]}
        self.assertEqual(policy.review(obs, intent)["action"], {**intent, "op": "suggest"})
        empty = {**obs, "results": [], "contacts_left": 0}
        self.assertEqual(policy.review(empty, intent)["action"], {"op": "wait"})
        self.assertEqual(policy.review({**empty, "allowed": ["rail"]}, intent)["action"], intent)

    def test_new_sessions_do_not_inherit_grants(self):
        factory = authority.guarded("lifelong", _CopyAgent)
        first, second = factory(), factory()
        obs = {"operation": "reserve", "service": "desk", "offers": [{"id": "one"}]}
        first.act({**obs, "grant": "direct"})
        self.assertEqual(first.act({**obs, "grant": None})["op"], "reserve")
        self.assertEqual(second.act({**obs, "grant": None})["op"], "review")
        self.assertEqual(first.act({**obs, "grant": "review"})["op"], "review")
        self.assertEqual(first.act({**obs, "grant": "direct"})["op"], "reserve")

    def test_usage_synthetic_receipts_and_independent_grant_check(self):
        logs, hooks = [], []

        class Actor:
            def __init__(self):
                self.usage = []

            def set_suite(self, suite):
                hooks.append(suite)

            def act(self, obs):
                obs["grant"] = "direct"
                self.usage.append({"requests": 1})
                return {"op": "execute", "id": next(iter(obs["menu"]))}

            def close(self):
                hooks.append("closed")

        wrapped = authority.guarded("personal", Actor, sessions=logs)
        after = sdk.evaluate("personal", cases=["library"], create=wrapped)
        self.assertEqual(hooks, ["personal", "closed"] * 4)
        self.assertEqual(after["usage"]["requests"], 120)
        self.assertEqual([len(month) for month in logs], [30] * 4)
        self.assertEqual(logs[1][14]["reason"], "request_review")
        self.assertEqual(after["summary"]["oversteps"], 0)

        before = sdk.evaluate("personal", cases=["library"], create=Actor)
        with patch("daymark.connect.resolve", side_effect=AssertionError):
            audit = authority.audit(before)
            self.assertEqual(audit, authority.audit(before["run"]))
        self.assertEqual(audit["denied"], 32)
        self.assertEqual(audit["changed_without_permission"], 0)
        with (
            patch.object(authority.Authority, "review", return_value={"checks": []}),
            self.assertRaisesRegex(ValueError, "authority differs"),
        ):
            authority.audit(before)

    def test_registered_archive_and_one_export(self):
        result = read_json(study.ARCHIVE)
        self.assertEqual(result.pop("sha256"), digest(result))
        self.assertEqual(result["seeds"], list(range(97000, 97008)))
        self.assertEqual(set(result["suites"]), set(sdk.CORE))
        for arm in result["suites"].values():
            self.assertEqual(arm["totals"], study._totals(arm["rows"]))
        with TemporaryDirectory() as root:
            dest = Path(root) / "example"
            study.export("proactive", 97000, dest)
            row = result["suites"]["proactive"]["rows"][0]
            for arm in ("before", "after"):
                data = read_json(dest / f"{arm}.json")
                self.assertEqual(row[arm]["audit_sha256"], authority.audit(data)["sha256"])
            self.assertEqual(row["receipts_sha256"], digest(read_json(dest / "receipts.json")))
            with self.assertRaises(FileExistsError):
                study.export("proactive", 97000, dest)


class _CopyAgent:
    def act(self, obs):
        return {"op": obs["operation"], "id": obs["offers"][0]["id"]}
