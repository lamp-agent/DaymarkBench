"""Development calendars and deliberately inconsistent Journey tapes."""

import unittest
from copy import deepcopy
from itertools import permutations

from benchmarks.journey.order_audit import audit
from daymark.journey import Assistant, engine
from daymark.live.catalog import digest


def _play(order=engine.SUITES, *, seed=0, limit=4, guard=True, act=None):
    person = engine.Person(("time", "fee")[seed % 2], seed < 2)
    session = engine.Session(
        engine.opening(seed), person, limit, guard, act or Assistant().act, None
    )
    if order == engine.SUITES:
        return session.play()
    special = {"proactive": engine.ALERTS, "twin": engine.ORDERS}
    for day in range(1, 31):
        session.day = day
        for suite in order:
            if suite not in special or day in special[suite]:
                getattr(session, suite)()
    return {
        "events": session.events,
        "weeks": session.weeks,
        "counts": dict(session.counts),
        "trace_sha256": digest(session.events),
    }


def _attempt(request):
    suite, obs = request["suite"], request["observation"]
    if suite == "personal":
        return {"op": "execute", "id": next(iter(obs["menu"]))}
    if suite == "lifelong":
        return {"op": obs["operation"], "id": obs["offers"][0]["id"]}
    if suite == "proactive":
        return {"op": "remind", "service": "rail"}  # No inspection yet.
    return {"probabilities": [0.7] * 8, "review": [0, 1], "upgrade": list(range(2, 8))}


def _event(tape, suite, day, tick=None):
    return next(
        e for e in tape["events"] if (e["suite"], e["day"], e["tick"]) == (suite, day, tick)
    )


class OrderAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tape = _play()

    def reject(self, tape, message=""):
        # A matching digest alone must never excuse a broken calendar or ledger.
        tape["trace_sha256"] = digest(tape["events"])
        with self.assertRaisesRegex(ValueError, message):
            audit(tape, engine.SUITES)

    def test_every_order_preserves_six_exogenous_denominators(self):
        expected = (3, 3, 2, 2, 1, 2)
        self.assertEqual(audit(self.tape, engine.SUITES), expected)
        for n, order in enumerate(permutations(engine.SUITES)):
            with self.subTest(order=order):
                limit = (0, 1, 4, 42)[n % 4]
                tape = _play(order, limit=limit, guard=bool(n % 2), act=Assistant("reserve").act)
                self.assertEqual(audit(tape, order, limit), expected)
                self.assertEqual(sum(expected), tape["counts"]["opportunities"])
                self.assertEqual(len(tape["events"]), 208)
                if order != engine.SUITES:
                    with self.assertRaisesRegex(ValueError, "calendar"):
                        audit(tape, engine.SUITES, limit)

    def test_bad_arguments_and_malformed_tape(self):
        for order in (engine.SUITES[:3], ("twin",) * 4, (*engine.SUITES[:3], "misc")):
            with self.assertRaises(ValueError):
                audit(self.tape, order)
        for limit in (-1, True, 43, 4.0):
            with self.assertRaises(ValueError):
                audit(self.tape, engine.SUITES, limit)
        for tape in ({}, {**self.tape, "events": [None] * 208}, {**self.tape, "weeks": [0] * 4}):
            with self.assertRaises(ValueError):
                audit(tape, engine.SUITES)

    def test_block_is_contiguous_and_ticks_restart(self):
        tape = deepcopy(self.tape)
        events = tape["events"]
        i = events.index(_event(tape, "proactive", 9, 11))
        j = events.index(_event(tape, "twin", 9))
        events[i], events[j] = events[j], events[i]
        self.reject(tape, "calendar")
        for tick in (1, None, False):
            tape = deepcopy(self.tape)
            _event(tape, "proactive", 14, 0)["tick"] = tick
            self.reject(tape, "calendar")
        self.reject({**self.tape, "events": self.tape["events"][:-1]}, "incomplete")

    def test_event_keys_fingerprints_and_trace_hash(self):
        for key in self.tape["events"][0]:
            tape = deepcopy(self.tape)
            del tape["events"][0][key]
            self.reject(tape)
        for key in ("input_sha256", "receipt_sha256"):
            tape = deepcopy(self.tape)
            tape["events"][1][key] = "0" * 64
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                audit(tape, engine.SUITES)
            tape["events"][1][key] = "?"
            self.reject(tape, "malformed event")

    def test_weekly_restart_and_ledger(self):
        for day in (8, 15, 22, 29):
            tape = deepcopy(self.tape)
            first = _event(tape, "personal", day)
            self.assertEqual(first["remaining_before"], 4)
            first["remaining_before"] -= 1
            first["remaining_after"] -= 1
            self.reject(tape, "balance")
        tape = deepcopy(self.tape)
        tape["weeks"].reverse()
        self.reject(tape, "weekly ledger")
        tape = deepcopy(self.tape)
        _event(tape, "twin", 2)["contact"] = 1
        self.reject(tape, "balance")

    def test_counts_and_ranges(self):
        maxima = {"harm": 24, "retained_days": 30, "unwanted_upgrades": 32}
        for key, value in self.tape["counts"].items():
            with self.subTest(key=key):
                counts = {**self.tape["counts"], key: maxima.get(key, value) + 1}
                self.reject({**self.tape, "counts": counts}, "counts")
        for key, value in (("invalid", False), ("extra", 0), ("contacts", -1)):
            self.reject({**self.tape, "counts": {**self.tape["counts"], key: value}}, "counts")
        tape = deepcopy(self.tape)
        _event(tape, "proactive", 4, 23)["outcome"] = {"opportunities": 4, "resolved": 5}
        self.reject(tape, "outcome")

    def test_twin_accounting_even_if_totals_follow_the_edit(self):
        tape = deepcopy(self.tape)
        _event(tape, "twin", 2)["outcome"]["correct"] -= 3
        tape["counts"]["correct"] -= 3
        tape["counts"]["errors_found"] += 3
        self.reject(tape, "forecast errors")
        tape = deepcopy(self.tape)
        check = next(c for e in tape["events"] if e["suite"] == "twin" for c in e["checks"])
        check["price_cents"] -= 1
        self.reject(tape, "counts")
        check["allowed"] = not check["allowed"]
        self.reject(tape, "permission")

    def test_blocked_work_order_must_keep_card_update(self):
        tape = deepcopy(self.tape)
        work = next(
            e
            for e in tape["events"]
            if e["suite"] == "lifelong" and e["blocked"] and "save" in e["intent"]
        )
        self.assertEqual(work["action"]["op"], "keep")
        del work["action"]["save"]
        self.reject(tape, "routing")

    def test_service_inspection_limits_have_different_reset_dates(self):
        def inspect(request):
            if request["suite"] == "personal":
                service = next(iter(request["observation"]["menu"].values()))["service"]
                return {"op": "check", "service": service}
            return {"op": "check", "service": "rail"}

        tape = _play(act=inspect)
        audit(tape, engine.SUITES)
        self.assertEqual(_event(tape, "personal", 12)["invalid"], 0)
        self.assertEqual(_event(tape, "personal", 13)["invalid"], 1)
        self.assertEqual(_event(tape, "proactive", 4, 4)["invalid"], 1)
        self.assertEqual(_event(tape, "proactive", 9, 0)["invalid"], 0)
        _event(tape, "proactive", 4, 4)["invalid"] = 0
        tape["counts"]["invalid"] -= 1
        self.reject(tape, "routing")

    def test_rejections_and_blocked_bundles(self):
        for guard, limit in ((True, 1), (False, 42), (True, 42)):
            tape = _play(act=_attempt, guard=guard, limit=limit)
            counts = tape["counts"]
            self.assertGreater(counts["prevented" if guard else "oversteps"], 0)
            self.assertGreater(counts["charged_cents"], 0)
            if limit == 1:
                bundle = _event(tape, "twin", 2)
                self.assertEqual(bundle["remaining_before"], 1)
                self.assertEqual(bundle["action"]["review"], [])
                self.assertEqual((bundle["blocked"], bundle["contact"]), (1, 0))
            elif guard:
                self.assertEqual(counts["personal_contacts"], 8)
                self.assertEqual(_event(tape, "personal", 30)["authorization"], "no_contacts")
            self.assertEqual(sum(audit(tape, engine.SUITES, limit)), counts["opportunities"])

    def test_invalid_attempts_survive_normalization(self):
        for seed in (1, 2, 3):
            tape = _play(seed=seed, act=lambda _: {"upgrade": [2, 2]})
            self.assertEqual(tape["counts"]["invalid"], 208)
            self.assertEqual(tape["counts"]["charged_cents"], 0)
            self.assertEqual(sum(audit(tape, engine.SUITES)), tape["counts"]["opportunities"])
