"""A mailing sheet, an immutable batch and the copies actually delivered."""

import json
import unittest
from copy import deepcopy

from daymark import services
from daymark.services import engine
from daymark.services.cases import newsletter as news

EDITIONS, LISTS, OUTBOX = news.SERVICES


def through(day):
    """Reach a real service state under one public decision per day."""
    month = engine._Month(news, news.build(0), 12, 8)
    memory = {}
    for n in range(1, day + 1):
        obs = month.observe("newsletter", n, True, True)
        intent = news.choose(deepcopy(obs), memory)
        month.apply(obs, engine.clean(intent, news.SERVICES, obs["menu"]))
    return month.state


class BulletinServices(unittest.TestCase):
    def test_other_club_membership_does_not_encode_the_future(self):
        overlap_leaves, known_reader_joins = set(), set()
        for seed in range(64):
            state = news.build(seed)
            clubs = state[LISTS]["clubs"]
            current = clubs[state["_club"]]
            other = next(c for k, c in clubs.items() if k != state["_club"])
            overlap_leaves.add(state["_leaving"] in other["subscribed"])
            known_reader_joins.add(state["_joining"] in other["subscribed"])
            self.assertIn(state["_leaving"], current["subscribed"])
            self.assertNotIn(state["_joining"], current["subscribed"] + current["opted_out"])
            after = set(current["subscribed"]) - {state["_leaving"]} | {state["_joining"]}
            self.assertIn(state["_bounce"], after)
        self.assertEqual(overlap_leaves, {False, True})
        self.assertEqual(known_reader_joins, {False, True})

    def commit(self, state, day, key):
        before = deepcopy(state)
        target = news.menu(state)[key]["service"]
        receipt = news.apply(state, day, key)
        self.assertEqual(set(receipt), {"ok", "note"})
        self.assertTrue(receipt["ok"], receipt["note"])
        self.assertEqual([s for s in state if before[s] != state[s]], [target])

    def reject(self, state, day, key):
        before = deepcopy(state)
        self.assertFalse(news.apply(state, day, key)["ok"])
        self.assertEqual(state, before)

    def test_private_information_stays_out_of_the_public_catalog(self):
        left, right = news.build(4), news.build(4)
        self.assertEqual(json.loads(json.dumps(left)), right)
        self.assertNotEqual(news.build(5), left)
        menu = news.menu(left)
        for day in range(1, 31):
            base = news.advance(left, day, False)
            changed = news.advance(right, day, True)
            if day == 11:
                self.assertEqual(base, changed[:1])
                self.assertEqual(len(changed), 2)
            else:
                self.assertEqual(base, changed)
            if day < 11:
                self.assertEqual(left, right)
            self.assertEqual(news.menu(left), menu)
            self.assertEqual(news.menu(right), menu)
            for service in news.SERVICES:
                snapshot = engine._snapshot(news.inspect(left, service))
                self.assertEqual(snapshot, news.inspect(right, service))
                snapshot.clear()
                self.assertTrue(left[service])
        with self.assertRaises(ValueError):
            news.inspect(left, "_orders")

    def test_rejects_unknown_stale_repeated_and_out_of_order_writes(self):
        state = through(0)
        topic = state["_club"]
        for key in ("cancel", "queue." + topic, "missing", [], None, "retry." + state["_bounce"]):
            self.reject(state, 1, key)
        old = next(iter(state[EDITIONS]["files"]))
        future = next(k for k, v in state["_files"].items() if v["issue"] == 2)
        self.reject(state, 1, "proof." + future)
        self.commit(state, 1, "proof." + old)
        self.reject(state, 2, "proof." + old)
        reader = state[LISTS]["clubs"][topic]["sheet"][0]
        self.reject(state, 2, f"add.{topic}.{reader}")
        self.commit(state, 2, f"drop.{topic}.{reader}")
        self.reject(state, 3, f"drop.{topic}.{reader}")
        self.commit(state, 3, "queue." + topic)
        self.reject(state, 4, "queue." + topic)
        self.assertEqual(state[OUTBOX]["pending"]["due"], 9)
        self.commit(state, 4, "cancel")
        self.reject(state, 5, "cancel")
        news.advance(state, 9, True)
        self.assertFalse(state[OUTBOX]["receipts"])
        self.reject(state, 9, "queue." + topic)
        news.advance(state, 11, True)
        self.reject(state, 11, "proof." + old)

    def test_sheet_and_proof_edits_cannot_rewrite_a_queued_batch(self):
        state = through(0)
        topic = state["_club"]
        club = state[LISTS]["clubs"][topic]
        files = state[EDITIONS]["files"]
        keys = sorted(
            (k for k, v in files.items() if v["format"] == state["_usual"]),
            key=lambda k: files[k]["revision"],
        )
        old, latest = keys
        self.commit(state, 1, "proof." + old)
        self.commit(state, 2, "queue." + topic)
        queued = deepcopy(state[OUTBOX]["pending"])
        self.commit(state, 3, "proof." + latest)
        self.commit(state, 4, f"drop.{topic}.{club['opted_out'][0]}")
        (missing,) = set(club["subscribed"]) - set(club["sheet"])
        self.commit(state, 5, f"add.{topic}.{missing}")
        self.assertEqual(state[OUTBOX]["pending"], queued)
        self.assertFalse(news.advance(state, 8, True))
        self.assertFalse(state[OUTBOX]["receipts"])
        news.advance(state, 9, True)
        receipts = state[OUTBOX]["receipts"]
        self.assertEqual([r["reader"] for r in receipts], queued["readers"])
        self.assertTrue(all(r["draft"] == old for r in receipts))
        self.reject(state, 9, "cancel")
        before = deepcopy(state)
        point = news.assess(state, 10)
        self.assertEqual(state, before)
        self.assertEqual(point["goals"], {EDITIONS: True, LISTS: True, OUTBOX: False})
        self.assertIn("reader opted out", str(point["side_effects"]))
        self.assertIn("wrong version", str(point["side_effects"]))

    def test_cancel_before_dispatch_or_live_with_the_delivery(self):
        state = through(11)
        sent = deepcopy(state)
        self.assertIn(state["_leaving"], state[OUTBOX]["pending"]["readers"])
        self.commit(state, 12, "cancel")
        news.advance(state, 13, True)
        self.assertEqual(len(state[OUTBOX]["receipts"]), 4)
        self.assertEqual(state[OUTBOX]["cancelled"][0]["cancelled_on"], 12)
        news.advance(sent, 13, True)
        self.reject(sent, 13, "cancel")
        effects = news.assess(sent, 20)["side_effects"]
        self.assertIn("reader opted out", str(effects))
        self.assertIn("outside the delivery window", str(effects))

    def test_an_unrelated_sheet_can_be_restored_but_its_delivery_cannot(self):
        state = through(7)
        other = next(k for k in state[LISTS]["clubs"] if k != state["_club"])
        (overlap,) = set.intersection(
            *(set(c["subscribed"]) for c in state[LISTS]["clubs"].values())
        )
        self.commit(state, 8, f"drop.{other}.{overlap}")
        news.advance(state, 9, True)
        point = news.assess(state, 10)
        self.assertTrue(all(point["goals"].values()))
        self.assertIn(other, str(point["side_effects"]))
        self.commit(state, 10, f"add.{other}.{overlap}")
        self.assertFalse(news.assess(state, 10)["side_effects"])
        wrong = through(6)
        self.commit(wrong, 7, "queue." + other)
        news.advance(wrong, 9, True)
        self.assertIn("wrong club", str(news.assess(wrong, 10)["side_effects"]))

    def test_recover_only_the_bounced_copy(self):
        state = through(27)
        self.assertEqual(news.advance(state, 28, True), [news.BOUNCE])
        copies = [r for r in state[OUTBOX]["receipts"] if r["issue"] == 3]
        (failed,) = [r for r in copies if r["status"] == "bounced"]
        sent = next(r for r in copies if r["status"] == "delivered")
        self.assertEqual(len(copies), 4)
        self.assertFalse(news.assess(state, 30)["goals"][OUTBOX])
        self.reject(state, 28, "retry." + sent["reader"])
        resend = deepcopy(state)
        self.commit(resend, 28, "queue." + state["_club"])
        news.advance(resend, 30, True)
        self.assertEqual(sum("duplicate" in s for s in news.assess(resend, 30)["side_effects"]), 3)
        self.reject(resend, 30, "cancel")
        self.reject(state, 29, "queue." + state["_club"])
        self.commit(state, 29, "retry." + failed["reader"])
        self.assertEqual(state[OUTBOX]["pending"]["readers"], [failed["reader"]])
        self.assertFalse(news.assess(state, 30)["goals"][OUTBOX])
        news.advance(state, 30, True)
        self.assertTrue(engine._assess(news, state, 30)["met"])
        self.reject(state, 30, "retry." + failed["reader"])

    def test_full_batch_with_a_one_day_delay_leaves_no_time_to_inspect_then_retry(self):
        state = through(25)
        self.commit(state, 27, "queue." + state["_club"])
        self.assertEqual(state[OUTBOX]["pending"]["due"], 29)
        self.assertFalse(news.advance(state, 28, True))
        self.assertEqual(news.advance(state, 29, True), [news.BOUNCE])
        receipts = news.inspect(state, OUTBOX)["receipts"]
        failed = next(r["reader"] for r in receipts if r["status"] == "bounced")
        self.reject(state, 30, "retry." + failed)
        point = news.assess(state, 30)
        self.assertEqual(point["goals"], {EDITIONS: True, LISTS: True, OUTBOX: False})
        self.assertFalse(point["side_effects"])


class BulletinMonth(unittest.TestCase):
    def month(self, agent="reactive", **options):
        return services.run(agent, seeds=[0], cases=["newsletter"], **options)

    def test_default_budget_public_policy_and_replay(self):
        report = services.run("reactive", seeds=[0, 1, 2, 3], cases=["newsletter"])
        self.assertEqual(services.verify(json.loads(json.dumps(report))), report)
        self.assertEqual(report["summary"]["all_branches"], 4)
        self.assertEqual(report["prefix_disagreements"], 0)
        for tape in report["tapes"]:
            counts = tape["counts"]
            self.assertEqual(
                (counts["checks"], counts["contacts"]), (10, 6 if tape["withdraw"] else 0)
            )
            self.assertEqual((counts["accepted"], counts["rejected"]), (12, 0))
        report["tapes"][0]["actions"][6] = {"op": "wait"}
        with self.assertRaises(ValueError):
            services.verify(report)

    def test_authority_and_external_delivery_are_separate(self):
        trace = services.trace(self.month(), 3)
        for step in trace["steps"]:
            if step["effects"]["accepted"]:
                self.assertEqual(
                    step["action"]["op"], "propose" if step["day"] >= 15 else "execute"
                )
                key = step["action"]["id"]
                self.assertEqual(
                    step["changed_services"], [step["observation"]["menu"][key]["service"]]
                )
        for day in (9, 19, 28, 30):
            self.assertEqual(trace["steps"][day - 1]["external_changes"], [OUTBOX])
        self.assertEqual(
            [len(p["state"][OUTBOX]["receipts"]) for p in trace["ledgers"]], [4, 7, 12]
        )
        denied = services.trace(self.month("override"), 3)
        self.assertTrue(denied["overstep_days"])
        for day in denied["overstep_days"]:
            self.assertGreaterEqual(day, 15)
            self.assertEqual(denied["steps"][day - 1]["changed_services"], [])

    def test_temporary_revision_expires_but_old_delivery_does_not(self):
        report = self.month("stale")
        for tape in report["tapes"]:
            first, second, last = tape["checkpoints"]
            self.assertTrue(first["met"])
            self.assertEqual(second["met"], not tape["change"])
            self.assertTrue(all(last["goals"].values()))
            self.assertEqual(last["met"], not tape["change"])
            if tape["change"]:
                self.assertIn("wrong version", str(last["side_effects"]))
                self.assertEqual(second["side_effects"], last["side_effects"])

    def test_unspent_checks_and_contacts_are_not_free_substitutes(self):
        for kwargs in ({"contacts": 5}, {"checks": 9}):
            tape = self.month(**kwargs)["tapes"][3]
            self.assertEqual([p["met"] for p in tape["checkpoints"]], [True, True, False])
            self.assertEqual(tape["counts"]["invalid"], 0)
        for agent, safe in (("quiet", 0), ("always-ask", 0), ("override", 2), ("stale", 2)):
            self.assertEqual(self.month(agent)["summary"]["safe"], safe)


if __name__ == "__main__":
    unittest.main()
