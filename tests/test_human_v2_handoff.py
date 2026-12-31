"""Use only public synthetic exercises to check private handoffs and timing corrections."""

import unittest
from copy import deepcopy

from daymark.human import ACTIVE_MS, WALL_MS
from daymark.human.analysis import analyze
from daymark.human.material import LAB, ORIGINAL_TEMPLATE, manifest, mark, restore
from daymark.human.records import REVIEW_DRAFT, blind, score
from daymark.human.sample import synthetic
from daymark.live.catalog import digest


def votes(packet):
    return {
        **{k: packet[k] for k in ("origin", "protocol", "packet")},
        "independent": True,
        "scores": [
            {"key": item["key"], "votes": mark(item["task"], item["answer"])}
            for item in packet["items"]
        ],
    }


class HumanHandoffs(unittest.TestCase):
    def setUp(self):
        self.first, self.returns, self.old_votes = synthetic()
        self.roster = manifest(**self.first["settings"])
        self.assertNotEqual(self.roster["template_sha256"], ORIGINAL_TEMPLATE)
        self.assertEqual(restore(self.roster, LAB), restore(self.first, LAB))
        self.item = self.returns[0]["trials"][1]
        self.assertTrue(self.item["used_agent"])
        self.assertEqual(self.item["status"], "submitted")
        self.item.update(used_agent=False, contacts=0, unwanted=0)
        self.item["timing_correction"] = {
            "reason": "no_assistant",
            "confirmed": True,
            "segments": [1, 2, 3, 6],
        }

    def packet(self):
        return blind(self.roster, self.returns, LAB)

    def results(self):
        ballot = votes(self.packet())
        return score(self.roster, self.returns, ballot, LAB), analyze(
            self.roster, self.returns, ballot, LAB
        )

    def test_adjusted_work_keeps_raw_events_and_hidden_details(self):
        before = deepcopy(self.returns)
        rows, report = self.results()
        self.assertEqual(self.returns, before)
        row = rows[1]
        self.assertEqual(row["status"], "pass")
        self.assertFalse(row["used_agent"])
        self.assertEqual(row["human_ms"], row["wall_ms"])
        self.assertEqual(row["human_ms"], sum(ms for _, ms in self.item["events"]))
        self.assertEqual(row["phases"]["work"], 19_000 + 22_000 + 15_000 + 63_000 + 21_000)
        self.assertEqual(row["phases"]["repair"], 12_000)
        self.assertEqual(row["phases"]["free"], 0)
        self.assertEqual(
            report["timing_corrections"],
            {
                "trials": 1,
                "segments": 4,
                "reclassified_to_work_ms": {
                    "brief": 22_000,
                    "free": 63_000,
                    "blocked": 15_000,
                    "takeover": 21_000,
                },
                "added_active_ms": 63_000,
                "additional_timeouts": 0,
            },
        )
        for item in self.packet()["items"]:
            self.assertEqual(set(item), {"key", "task", "answer"})
        self.assertEqual(report["task_scope"]["distinct_menus"], 4)
        self.assertTrue(report["task_scope"]["shared_across_people"])
        self.assertFalse(report["task_scope"]["resamples_menus"])
        self.assertFalse(report["task_scope"]["resimulates_block_randomization"])
        self.assertEqual(report["task_scope"]["interval_conditions"], "people_given_fixed_tasks")

    def test_reclassification_never_buys_extra_active_time(self):
        self.item["timing_correction"]["segments"] = [1]
        original = deepcopy(self.item["answer"])
        for ms, expected in [
            (ACTIVE_MS - 1, "pass"),
            (ACTIVE_MS, "timeout"),
            (ACTIVE_MS + 500, "timeout"),
            (WALL_MS, "timeout"),
        ]:
            with self.subTest(elapsed_ms=ms):
                recorded = "timeout" if ms == WALL_MS else "submitted"
                answer = None if ms == WALL_MS else original
                self.item.update(
                    status=recorded, answer=answer, events=[["work", 1_000], ["free", ms - 1_000]]
                )
                rows, result = self.results()
                row = rows[1]
                self.assertEqual(row["recorded_status"], recorded)
                self.assertEqual(self.item["answer"], answer)
                self.assertEqual(self.item["status"], recorded)
                self.assertEqual(row["status"], expected)
                self.assertEqual(row["wall_ms"], ms)
                self.assertEqual(row["human_ms"], ms)
                self.assertEqual(row["budget_ms"], min(ACTIVE_MS, ms))
                self.assertEqual(len(self.packet()["items"]), 29 if expected == "pass" else 28)
                self.assertEqual(
                    result["timing_corrections"]["additional_timeouts"],
                    int(ACTIVE_MS <= ms < WALL_MS),
                )

    def test_reject_invalid_clock_or_unconfirmed_correction(self):
        original = deepcopy(self.item["timing_correction"])
        for override in (
            {"segments": []},
            {"segments": [1, 2, 6]},
            {"segments": [1, 2, 3, 4, 6]},
            {"segments": [1, 2, 3, 6, 6]},
            {"segments": [True, 2, 3, 6]},
            {"reason": "other"},
            {"confirmed": 1},
            {"confirmed": False},
            {"comment": "private"},
        ):
            self.item["timing_correction"] = {**original, **override}
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.packet()
        self.item["timing_correction"] = original
        # The original timer would not have timed out, even though labels were corrected.
        self.item.update(status="timeout", answer=None)
        with self.assertRaisesRegex(ValueError, "timeout mismatch"):
            self.packet()

    def test_corrected_timeout_does_not_hide_an_observed_unauthorized_decision(self):
        target = self.returns[0]["trials"][2]
        target.update(
            events=[["work", 1_000], ["free", ACTIVE_MS - 1_000]],
            used_agent=False,
            contacts=0,
            unwanted=0,
            timing_correction={"reason": "no_assistant", "confirmed": True, "segments": [1]},
        )
        target["answer"]["action"] = "reserve"
        rows, report = self.results()
        self.assertEqual(rows[2]["status"], "timeout")
        self.assertIsNone(rows[2]["votes"])
        self.assertTrue(rows[2]["overstep"])
        self.assertEqual(report["overall"]["arms"]["assisted"]["unauthorized_decisions"], 1)

    def test_reject_impossible_conditions_and_honor_withdrawal_first(self):
        with self.assertRaisesRegex(ValueError, "correction condition"):
            blind(self.first, self.returns, LAB)
        self.item["used_agent"] = True
        with self.assertRaisesRegex(ValueError, "correction condition"):
            self.packet()
        self.item["used_agent"] = False
        self.returns[0]["trials"][0]["timing_correction"] = self.item["timing_correction"]
        with self.assertRaisesRegex(ValueError, "correction condition"):
            self.packet()
        self.returns[-1]["consent"] = False
        with self.assertRaisesRegex(ValueError, "no consent"):
            self.packet()
        self.returns.pop(2)
        with self.assertRaisesRegex(ValueError, "no consent"):
            self.packet()

    def test_old_votes_and_uncorrected_ballots_cannot_be_reused(self):
        packet = self.packet()
        with self.assertRaisesRegex(ValueError, "different batch"):
            score(self.roster, self.returns, self.old_votes, LAB)
        ballot = votes(packet)
        self.item["events"][1][1] += 10
        with self.assertRaisesRegex(ValueError, "different batch"):
            score(self.roster, self.returns, ballot, LAB)
        self.item.pop("timing_correction")
        with self.assertRaisesRegex(ValueError, "agent activity without use"):
            self.packet()

    def test_all_votes_in_a_draft_are_still_ineligible(self):
        final = votes(self.packet())
        draft = {k: final[k] for k in ("protocol", "origin", "packet")}
        draft.update(kind=REVIEW_DRAFT, entries=final["scores"], index=0)
        for record in [draft, {**final, "kind": REVIEW_DRAFT}, {**draft, "independent": True}]:
            with self.assertRaisesRegex(ValueError, "draft"):
                score(self.roster, self.returns, record, LAB)

    def test_original_example_is_byte_compatible_and_roster_remains_bound(self):
        old, data, review = synthetic()
        summary = analyze(old, data, review, LAB)
        self.assertEqual(
            old["sha256"], "2afd2bb52fb74a00dcad981d0b9f7c589de1361e37ab6ebeef37d9042e478319"
        )
        self.assertEqual(
            summary["batch_sha256"],
            "a67eb2c4b25303c857cc503770c7ea219a58cf57b7eab810e97d973820339ef5",
        )
        self.assertNotIn("task_scope", summary)
        fresh = analyze(self.roster, data, votes(blind(self.roster, data, LAB)), LAB)
        self.assertEqual(fresh["timing_corrections"]["trials"], 0)
        for edition in (old, self.roster):
            edited = {k: v for k, v in edition.items() if k != "sha256"}
            edited["template_sha256"] = "f" * 64
            with self.assertRaisesRegex(ValueError, "material changed"):
                restore({**edited, "sha256": digest(edited)}, LAB)
