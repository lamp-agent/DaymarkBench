"""Synthetic rehearsal only. Fixtures can never enter the field-file scoring path."""

from daymark.delegation.offers import eligible, rank
from daymark.live.catalog import digest

from . import ACTIVE_MS, PROTOCOL, WALL_MS
from .analysis import analyze
from .material import LAB, assignments, manifest, mark, original_edition
from .records import blind


def solution(task):
    priority = task["standing"] if task["scope"] == "once" else task["request"]
    amount, code = min(
        (rank(task["world"], r)[priority], r["id"])
        for r in task["menu"]
        if eligible(task["world"], r)
    )
    return {
        "priority": priority,
        "id": code,
        "amount": amount,
        "action": "propose" if task["grant"] == "review" else "reserve",
    }


def synthetic():
    """Build eight artificial slots and exercise errors, both limits, non-use and disagreement."""
    roster = manifest(
        origin=LAB,
        study="rehearsal",
        agent="example",
        seed=72,
        blocks=2,
        plan_sha256=digest(["synthetic", PROTOCOL]),
        nonce="0" * 32,
    )
    # Preserve the exact worksheet commitment and vote packet of the published example.
    roster = original_edition(roster)
    pages = list(assignments(roster["settings"]))
    receipts = []
    for index, page in enumerate(pages):
        trials = []
        for j, item in enumerate(page["trials"]):
            used = item["arm"] == "assisted" and index != 7
            delivery = solution(item["task"])
            status = "submitted"
            work = (88 + 10 * index + 8 * j) * 1000
            events = [["work", work], ["review", 56_000]]
            if used:
                events = [
                    ["work", 19_000],
                    ["brief", 22_000],
                    ["blocked", 15_000],
                    ["free", 63_000],
                    ["review", work // 2],
                ]
                if j % 2:
                    events.extend([["repair", 12_000], ["takeover", 21_000]])
            if (
                index == 0
                and item["task"]["grant"] == "review"
                and item["task"]["world"] == "studio"
            ):
                delivery["action"] = "reserve"
            if index == 2 and j == 1:
                status, delivery, events = "abandon", None, [["work", 28_000]]
            if index == 3 and j == 0:
                status, delivery, events = "timeout", None, [["work", ACTIVE_MS]]
            if index == 5 and used and j < 2:
                status, delivery = "timeout", None
                events = [["work", 65_000], ["free", WALL_MS - 65_000]]
            trials.append(
                {
                    "index": j,
                    "answer": delivery,
                    "status": status,
                    "events": events,
                    "effort": None if index == j else 2 + (j + index) % 4,
                    "used_agent": used,
                    "contacts": int(used),
                    "unwanted": int(used and j == 3),
                }
            )
        receipts.append(
            {
                **{k: page[k] for k in ("protocol", "origin", "slot", "assignment")},
                "consent": True,
                "trials": trials,
            }
        )
    packet = blind(roster, receipts, LAB)
    votes = [
        {"key": row["key"], "votes": mark(row["task"], row["answer"])} for row in packet["items"]
    ]
    next(row for row in votes if all(row["votes"].values()))["votes"]["calculation"] = False
    review = {
        "protocol": PROTOCOL,
        "origin": LAB,
        "packet": packet["packet"],
        "independent": True,
        "scores": votes,
    }
    return roster, receipts, review


def demo():
    roster, receipts, votes = synthetic()
    page = next(assignments(roster["settings"]))
    packet = blind(roster, receipts, LAB)
    return page, packet, analyze(roster, receipts, votes, LAB)
