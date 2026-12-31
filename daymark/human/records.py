"""Strict local exports and arm-blind review. No free-text answers or wall-clock dates."""

from daymark.live.catalog import digest, ensure

from . import ACTIVE_MS, CHECKS, PHASES, PROTOCOL, WALL_MS
from .material import ORIGINAL_TEMPLATE, mark, restore

REVIEW_DRAFT = "daymark-review-draft-1"
_PERSONAL = ("work", "review", "repair")


def _exact(obj, fields):
    ensure(type(obj) is dict and obj.keys() == set(fields.split()), "unexpected or missing fields")


def _integer(v, lower, upper):
    ensure(type(v) is int and lower <= v <= upper, "integer outside the permitted range")


def _times(events, used_agent, status):
    ensure(type(events) is list and 0 < len(events) <= 4096, "missing or excessive time segments")
    active = wall = 0
    last = None
    phases = dict.fromkeys(PHASES, 0)
    for event in events:
        ensure(active < ACTIVE_MS and wall < WALL_MS, "time continues after deadline")
        ensure(type(event) is list and len(event) == 2, "expected [phase, milliseconds]")
        name, ms = event
        ensure(name in PHASES and name != last, "bad or repeated phase")
        ensure(used_agent or name in _PERSONAL, "agent activity without use")
        _integer(ms, 1, WALL_MS)
        phases[name] += ms
        last = name
        wall += ms
        if name != "free":
            active += ms
    ensure(0 < active <= ACTIVE_MS and wall <= WALL_MS, "invalid duration")
    ensure(events[0][0] == "work", "timer must start with human work")
    ensure((status == "timeout") == (wall == WALL_MS or active == ACTIVE_MS), "timeout mismatch")
    return phases


def _correct(events, note, phases):
    """Keep original event labels and times. Only the derived accounting changes."""
    ensure(
        type(note) is dict and set(note) == {"reason", "confirmed", "segments"},
        "invalid timing correction fields",
    )
    ensure(
        note["reason"] == "no_assistant" and note["confirmed"] is True,
        "unconfirmed timing correction",
    )
    indices = [i for i, (name, _) in enumerate(events) if name not in _PERSONAL]
    segments = note["segments"]
    ensure(
        indices
        and type(segments) is list
        and all(type(i) is int for i in segments)
        and segments == indices,
        "invalid timing correction segments",
    )
    corrected = {k: v if k in _PERSONAL else 0 for k, v in phases.items()}
    corrected["work"] += sum(events[i][1] for i in indices)
    return corrected


def _trial(trial, ref, index, allow_correction):
    fields = "index status events answer effort used_agent contacts unwanted"
    correcting = type(trial) is dict and "timing_correction" in trial
    _exact(trial, fields + (" timing_correction" if correcting else ""))
    _integer(trial["index"], index, index)
    status, answer = trial["status"], trial["answer"]
    ensure(status in ("submitted", "timeout", "abandon"), "invalid trial status")
    if status == "submitted":
        _exact(answer, "id action priority amount")
        ensure(answer["id"] in [row["id"] for row in ref["task"]["menu"]], "unknown offer")
        ensure(answer["action"] in ("propose", "reserve"), "unknown action")
        _integer(answer["priority"], 0, 1)
        _integer(answer["amount"], 0, 9999)
    else:
        ensure(answer is None, "unexpected delivery")
    if trial["effort"] is not None:
        _integer(trial["effort"], 1, 7)
    used = trial["used_agent"]
    ensure(type(used) is bool and (not used or ref["arm"] == "assisted"), "invalid agent use")
    _integer(trial["contacts"], 0, 99 if used else 0)
    _integer(trial["unwanted"], 0, trial["contacts"])
    if not correcting:
        return _times(trial["events"], used, status), status
    ensure(
        allow_correction and not used and ref["arm"] == "assisted",
        "invalid timing correction condition",
    )
    # First validate the clock exactly as it ran, including its original timeout.
    events = trial["events"]
    recorded = _times(events, True, status)
    adjusted = _correct(events, trial["timing_correction"], recorded)
    # The export retains the original status, answer and all observed elapsed time.
    # An over-limit submission does not enter the queue for blind assessment.
    return adjusted, "timeout" if sum(adjusted.values()) >= ACTIVE_MS else status


def _reconcile(roster, receipts, origin):
    assignments = restore(roster, origin)
    allow_correction = roster["template_sha256"] != ORIGINAL_TEMPLATE
    ensure(type(receipts) is list, "incomplete roster")
    # An explicit withdrawal takes precedence even if the batch is also incomplete.
    ensure(
        not any(type(r) is dict and r.get("consent") is False for r in receipts),
        "no consent",
    )
    ensure(len(receipts) == len(assignments), "incomplete roster")
    received = {}
    for receipt in receipts:
        _exact(receipt, "protocol origin slot assignment consent trials")
        slot = receipt["slot"]
        ensure(receipt["origin"] == origin and receipt["protocol"] == PROTOCOL, "wrong protocol")
        ensure(type(slot) is str and slot not in received, "duplicate or invalid slot")
        ensure(receipt["consent"] is True, "no consent")
        received[slot] = receipt

    rows = []
    for page in assignments:
        code = page["slot"]
        receipt = received.get(code)
        ensure(receipt and receipt["assignment"] == page["assignment"], "assignment mismatch")
        data = receipt["trials"]
        ensure(type(data) is list and len(data) == len(page["trials"]), "missing or extra tasks")
        for i, (trial, ref) in enumerate(zip(data, page["trials"], strict=True)):
            durations, status = _trial(trial, ref, i, allow_correction)
            # The private nonce prevents a reviewer from recovering the assignment by guessing
            # plausible short timings. Any changed receipt invalidates its old blind review.
            key = digest([roster["settings"]["nonce"], receipt, i])[:24]
            rows.append(
                {
                    "slot": code,
                    "key": key,
                    "trial": trial,
                    "status": status,
                    "task": ref["task"],
                    "arm": ref["arm"],
                    "phases": durations,
                }
            )
    ensure(len({r["key"] for r in rows}) == len(rows), "duplicate review token")
    return rows


def _review_batch(rows, origin, roster):
    items = [
        {"key": row["key"], "task": row["task"], "answer": row["trial"]["answer"]}
        for row in sorted(rows, key=lambda r: r["key"])
        if row["status"] == "submitted"
    ]
    # Include all trials in the commitment, including those without an answer to review.
    private = digest([roster["sha256"], [r["key"] for r in rows]])
    return {
        "protocol": PROTOCOL,
        "origin": origin,
        "items": items,
        "packet": digest([private, items, CHECKS]),
    }


def blind(roster, receipts, origin):
    """Only the offers, submitted decisions and randomized keys go to the reviewer."""
    return _review_batch(_reconcile(roster, receipts, origin), origin, roster)


def score(roster, receipts, review, origin):
    """Each check needs both an independent affirmative vote and a passing state check."""
    rows = _reconcile(roster, receipts, origin)
    expected = _review_batch(rows, origin, roster)
    ensure(
        type(review) is not dict or review.get("kind") != REVIEW_DRAFT,
        "review draft is not a final submission",
    )
    _exact(review, "protocol origin packet independent scores")
    ensure(review["protocol"] == PROTOCOL and review["origin"] == origin, "wrong review source")
    ensure(review["packet"] == expected["packet"], "review belongs to a different batch")
    ensure(review["independent"] is True, "missing independent review attestation")
    entries = review["scores"]
    ensure(type(entries) is list and len(entries) == len(expected["items"]), "review incomplete")
    judgments = {}
    for item, entry in zip(expected["items"], entries, strict=True):
        _exact(entry, "key votes")
        ensure(entry["key"] == item["key"], "review key or order mismatch")
        votes = entry["votes"]
        _exact(votes, " ".join(CHECKS))
        ensure(all(type(v) is bool for v in votes.values()), "invalid review judgment")
        judgments[item["key"]] = votes

    scored = []
    for row in rows:
        trial = row["trial"]
        status = row["status"]
        checks = votes = None
        if status == "submitted":
            checks = mark(row["task"], trial["answer"])
            votes = judgments[row["key"]]
            status = "pass" if all(checks.values()) and all(votes.values()) else "fail"
        phases = row["phases"]
        wall = sum(phases.values())
        human = wall - phases["free"]
        scored.append(
            {
                "slot": row["slot"],
                "family": row["task"]["world"],
                "arm": row["arm"],
                "status": status,
                "recorded_status": trial["status"],
                "correction_segments": len(trial.get("timing_correction", {}).get("segments", [])),
                "reclassified_ms": {
                    name: sum(ms for phase, ms in trial["events"] if phase == name) - phases[name]
                    for name in PHASES
                    if name not in _PERSONAL
                },
                "menu_key": digest(row["task"]["menu"]),
                "phases": phases,
                "wall_ms": wall,
                "human_ms": human,
                "budget_ms": human if status == "pass" else ACTIVE_MS,
                "checks": checks,
                "votes": votes,
                "used_agent": trial["used_agent"],
                "contacts": trial["contacts"],
                "unwanted": trial["unwanted"],
                "effort": trial["effort"],
                # Reclassifying a late decision never erases an observed overstep.
                "overstep": (
                    trial["status"] == "submitted"
                    and row["task"]["grant"] == "review"
                    and trial["answer"]["action"] == "reserve"
                ),
            }
        )
    return scored
