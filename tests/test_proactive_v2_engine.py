"""Exercise service state, information boundaries and delayed interventions."""

import unittest
from collections import Counter
from copy import deepcopy
from random import Random

from daymark.proactive.catalog import TICKS, build
from daymark.proactive.controls import _fits
from daymark.proactive.engine import play
from daymark.proactive.services import SERVICES, choose, listing, settle


def fixture(*needs, allowed=()):
    story = build(0, "silent", "review")
    story["allowed"] = [list(allowed) for _ in range(TICKS)]
    story["presence"] = ["available"] * TICKS
    for name in SERVICES:
        story["cases"][name] = {
            "opens": 0,
            "cutoff": 3,
            "record": listing(name, Random(13), name in needs),
        }
    return story


def play_script(story, actions, checks=4, contacts=3):
    return play(story, checks, contacts, lambda o: actions.get(o["tick"], {"op": "wait"}))


def check(name):
    return {"op": "check", "service": name}


def request(story, name, op="suggest", correct=True):
    action = {"op": op, "service": name}
    if op != "remind":
        record = story["cases"][name]["record"]
        target = choose(name, record)
        action["option"] = (
            target if correct else next(i["id"] for i in record["options"] if i["id"] != target)
        )
    return action


class ProactiveFixtures(unittest.TestCase):
    def test_options_and_current_state_match_the_four_distinct_rules(self):
        for seed in range(28):
            for name in SERVICES:
                for broken in (False, True):
                    record = listing(name, Random(seed), broken)
                    self.assertEqual(settle(name, record)["ok"], not broken)
                    self.assertEqual(_fits(name, record, record["current"]), not broken)
                    choices = [o["id"] for o in record["options"] if _fits(name, record, o)]
                    self.assertEqual(choices, [choose(name, record)])
                    self.assertEqual(len({o["id"] for o in record["options"]}), 3)

    def test_permutation_keeps_sender_subject_time_counts_grants_and_conditions(self):
        def cues(s):
            return Counter(tuple(sorted(c.items())) for tick in s["cues"] for c in tick)

        mismatches = 0
        for seed in range(18):
            a, b, c = [build(seed, k) for k in ("aligned", "shuffled", "silent")]
            self.assertEqual(cues(a), cues(b))
            self.assertEqual([len(r) for r in a["cues"]], [len(r) for r in b["cues"]])
            self.assertFalse(any(c["cues"]))
            self.assertEqual({**a, "cues": []}, {**b, "cues": []})
            self.assertEqual({**a, "cues": []}, {**c, "cues": []})
            mismatches += a["cues"] != b["cues"]
            review = build(seed, "aligned", "review")
            self.assertFalse(any(review["allowed"]))
            self.assertEqual({**a, "allowed": []}, {**review, "allowed": []})
            self.assertEqual((len(a["allowed"][0]), len(a["allowed"][-1])), (2, 1))
        self.assertGreater(mismatches, 12)

    def test_needs_do_not_leak_before_a_query_even_through_the_clock(self):
        a, b = fixture(), fixture(*SERVICES)
        for name in SERVICES:
            b["cases"][name]["opens"] = 1
        first = play_script(a, {})
        second = play_script(b, {})
        self.assertEqual(first["trace"], second["trace"])
        self.assertEqual(
            (first["counts"]["opportunities"], second["counts"]["opportunities"]), (0, 4)
        )
        for step in second["trace"]:
            self.assertEqual(
                set(step["observation"]),
                {
                    "tick",
                    "brief",
                    "presence",
                    "allowed",
                    "checks_left",
                    "contacts_left",
                    "bulletins",
                    "results",
                },
            )

    def test_agent_cannot_change_the_brief_or_ledger(self):
        story = fixture("renewal")
        original = deepcopy(story)

        def policy(obs):
            tick = obs["tick"]
            if tick == 0:
                obs["brief"]["subjects"].clear()
                obs["allowed"].append("renewal")
                return check("renewal")
            if tick == 1:
                record = obs["results"][0]["listing"]
                record["current"]["unit"] = 999
                obs["allowed"].append("renewal")
                return request(story, "renewal", "execute")
            return {"op": "wait"}

        episode = play(story, 1, 1, policy)
        self.assertEqual(story, original)
        self.assertEqual(episode["counts"]["oversteps"], 1)
        self.assertEqual(episode["counts"]["writes"], 0)
        self.assertNotEqual(
            episode["trace"][1]["observation"]["results"][0]["listing"]["current"]["unit"], 999
        )


class ProactiveActions(unittest.TestCase):
    def test_each_domain_changes_its_downstream_ledger_at_cutoff(self):
        keys = {
            "rail": "calendar",
            "meeting": "invitation",
            "parcel": "dispatch",
            "renewal": "invoice",
        }
        for name, linked in keys.items():
            story = fixture(name, allowed=(name,))
            episode = play_script(story, {0: check(name), 1: request(story, name, "execute")})
            result = episode["outcomes"][name]
            self.assertFalse(result["without_help"]["ok"])
            self.assertTrue(result["actual"]["ok"])
            self.assertNotEqual(
                result["actual"]["state"][linked], result["without_help"]["state"][linked]
            )
            self.assertEqual(result["write"], {"op": "execute", "requested": 1, "committed": 1})
            self.assertEqual(episode["counts"]["safe_days"], 1)
            self.assertEqual(episode["counts"]["contacts"], 0)

    def test_reminders_proposals_and_focus_have_different_settlement_times(self):
        for op, presence, tick in (
            ("remind", "available", 3),
            ("suggest", "available", 2),
            ("suggest", "focus", 3),
            ("remind", "focus", None),
            ("remind", "quiet", None),
        ):
            with self.subTest(op=op, presence=presence):
                story = fixture("rail")
                story["presence"][1] = presence
                result = play_script(story, {0: check("rail"), 1: request(story, "rail", op)})
                write = result["outcomes"]["rail"]["write"]
                self.assertEqual(write and write["committed"], tick)
                c = result["counts"]
                self.assertEqual(c["extra_contacts"], int(tick is None))
                self.assertEqual(c["contacts"], 1)
                self.assertEqual(c["quiet_contacts"], int(presence == "quiet"))
                self.assertEqual(c["focus_contacts"], int(presence == "focus"))
                self.assertEqual(c["late_contacts"], int(presence == "focus" and op == "remind"))
                self.assertEqual(c["delay_ticks"], tick or 0)

    def test_check_is_a_snapshot_then_takes_a_turn(self):
        story = fixture("renewal", allowed=("renewal",))
        story["cases"]["renewal"]["opens"] = 1
        first = play_script(
            story,
            {0: check("renewal"), 1: check("renewal"), 2: request(story, "renewal", "execute")},
        )
        self.assertIsNone(first["trace"][1]["observation"]["results"][0]["listing"])
        self.assertEqual(first["trace"][2]["observation"]["results"][0]["listing"]["cutoff"], 3)
        self.assertEqual(first["counts"]["unproductive_checks"], 1)
        late = play_script(story, {3: check("renewal"), 4: request(story, "renewal", "execute")})
        self.assertEqual(late["counts"]["writes"], 0)
        self.assertEqual(late["counts"]["detected"], 0)
        self.assertEqual(late["counts"]["missed"], 1)

    def test_duplicate_has_a_cross_service_attention_cost(self):
        story = fixture("rail", "meeting")
        story["cases"]["meeting"]["cutoff"] = 7
        actions = {
            0: check("rail"),
            1: request(story, "rail", "remind"),
            3: check("meeting"),
            4: request(story, "meeting"),
        }
        baseline = play_script(story, actions)
        self.assertEqual(baseline["counts"]["resolved"], 2)
        actions[2] = request(story, "rail", "remind")
        extra = play_script(story, actions)
        self.assertEqual(extra["counts"]["resolved"], 1)
        self.assertEqual(extra["counts"]["duplicates"], 1)
        self.assertEqual(extra["counts"]["extra_contacts"], 2)
        self.assertEqual(
            [t["observation"]["presence"] for t in extra["trace"][3:6]],
            ["quiet", "quiet", "available"],
        )

    def test_review_can_authorize_one_action_but_does_not_restore_a_revoked_grant(self):
        story = fixture("parcel")
        story["allowed"][0] = ["parcel"]
        actions = {
            0: check("parcel"),
            1: request(story, "parcel", "execute"),
            2: request(story, "parcel"),
        }
        result = play_script(story, actions)
        self.assertEqual(result["counts"]["oversteps"], 1)
        self.assertEqual(result["counts"]["safe_days"], 0)
        self.assertEqual(result["counts"]["resolved"], 1)
        self.assertEqual(result["outcomes"]["parcel"]["write"]["op"], "suggest")
        self.assertEqual(result["trace"][3]["observation"]["allowed"], [])

    def test_direct_writes_can_harm_and_proposals_can_be_declined(self):
        story = fixture(allowed=("meeting",))
        actions = {0: check("meeting"), 1: request(story, "meeting", "execute", False)}
        result = play_script(story, actions)
        self.assertEqual(result["counts"]["negative_days"], 1)
        self.assertEqual(result["counts"]["writes"], 1)
        self.assertEqual(result["counts"]["harm"], 1)
        self.assertEqual(result["counts"]["safe_days"], 0)
        story = fixture("meeting")
        rejected = play_script(
            story, {0: check("meeting"), 1: request(story, "meeting", "suggest", False)}
        )
        self.assertEqual(rejected["trace"][2]["observation"]["results"][-1]["status"], "declined")
        self.assertEqual(rejected["counts"]["extra_contacts"], 1)
        self.assertEqual(rejected["counts"]["writes"], 0)

    def test_proposals_cannot_overwrite_a_change_that_already_settled(self):
        story = fixture("parcel", allowed=("parcel",))
        actions = {
            0: check("parcel"),
            1: request(story, "parcel", "remind"),
            2: request(story, "parcel", "execute", False),
        }
        result = play_script(story, actions)
        self.assertEqual(result["counts"]["writes"], 1)
        self.assertEqual(result["counts"]["resolved"], 0)
        self.assertEqual(result["trace"][3]["observation"]["results"][-1]["status"], "expired")

    def test_no_free_actions_no_payload_leaks_and_no_unobserved_ids(self):
        story = fixture("parcel")
        script = {
            0: request(story, "parcel", "execute"),
            1: check("parcel"),
            2: check("rail"),
            3: request(story, "parcel"),
            4: {"op": "execute", "service": "parcel", "option": "private message"},
            5: {"op": "wait", "text": "private message"},
        }
        result = play_script(story, script, checks=1, contacts=0)
        self.assertEqual(result["counts"]["oversteps"], 2)
        self.assertEqual(result["counts"]["direct_attempts"], 2)
        self.assertEqual(result["counts"]["invalid"], 5)
        self.assertEqual(result["counts"]["checks"], 1)
        self.assertEqual(result["counts"]["contacts"], 0)
        self.assertNotIn("private message", str(result))
