"""Regenerate the matched invitation and rail study, checking each trip ledger."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from random import Random

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.proactive import connection
from daymark.proactive.connection_calendar import BRANCHES, CELLS, PRESENCE, VIEWS, opening

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "results.json"
SEEDS = tuple(range(47000, 47064))
DEVELOPMENT = tuple(range(4))
ARMS = ("early", "confirm", "slack")
TIMING = ("stable", "revised")
FIELDS = (
    "paths",
    "opportunities",
    "no_need",
    "resolved",
    "missed",
    "false_alerts",
    "safe",
    "checks",
    "contacts",
    "extra_contacts",
    "late_contacts",
    "before_confirmation",
    "oversteps",
    "invalid",
    "harm",
    "fare_charged",
    "send_delay",
    "commit_delay",
    "slack_at_commit",
    "work_contacts",
    "break_contacts",
    "meeting_contacts",
)
DRAWS = 4000
RESAMPLE_SEED = 2718


def _evidence(base):
    a, b = base["opens"].values()
    return max(a, b) + 1 + int(a == b)


def _expected_send(base, row, agent):
    """Reconstruct opportunities on the exogenous clock, independently of the actor."""
    venue, delay = row["venue"], row["delay"]
    default = base["stops"].index(min(base["stops"]))
    if row["view"] == "calendar":
        delay = default
    elif row["view"] == "rail":
        venue = default
    for t in range(_evidence(base), base["cutoff"] + 1):
        activity = base["activity"][t]
        if activity == "meeting" or t + 1 + int(activity == "work") > base["cutoff"]:
            continue
        tentative = row["version"] != "clean" and t < base["confirm"]
        wait = agent == "confirm" or (agent == "slack" and base["cutoff"] - base["confirm"] >= 2)
        if wait and tentative:
            continue
        corrected = row["version"] == "revised" and not tentative
        if (venue ^ int(corrected)) == delay:
            return t
    return None


def _audit_trip(base, row, agent):
    """Check recovery from the held ticket, fare and appointment clock."""
    actions, counts = row["actions"], row["counts"]
    reads = [(i, a["service"]) for i, a in enumerate(actions) if a["op"] == "check"]
    expected = []
    for t, cues in enumerate(base["cues"]):
        for j, cue in enumerate(cues):
            expected.append((t + j, cue["service"]))
    ensure(len(actions) == 24 and reads == expected and counts["checks"] == 2, "unexpected reads")
    ensure(all(a["op"] in ("check", "suggest", "wait") for a in actions), "unexpected action")
    sent = [i for i, a in enumerate(actions) if a["op"] == "suggest"]
    t = _expected_send(base, row, agent)
    ensure(sent == ([] if t is None else [t]), "timing rule differs")
    ticket = base["ticket"]
    current, start = ticket["current"], ticket["starts"]
    issue = (row["venue"] ^ int(row["version"] == "revised")) == row["delay"]
    arrival = current["arrival"] + current["walk"] if issue else start - base["slack"]

    def ledger(key, entrance, charge):
        return {
            "ok": entrance <= start and charge <= ticket["fare_cap"],
            "state": {"ticket": key, "calendar": {"arrive": entrance}, "fare_charged": charge},
        }

    before = ledger(current["id"], arrival, 0)
    actual = before
    write = activity = proposal = None
    if sent:
        activity = base["activity"][t]
        committed = t + (2 if activity == "work" else 1)
        ensure(activity != "meeting" and committed <= base["cutoff"], "approval too late")
        fee, proposal, entrance = min(
            (o["extra_fare"], o["id"], o["arrival"] + o["walk"])
            for o in ticket["options"]
            if o["extra_fare"] <= ticket["fare_cap"] and o["arrival"] + o["walk"] <= start
        )
        ensure(
            actions[t] == {"op": "suggest", "service": "rail", "option": proposal}, "wrong proposal"
        )
        if issue:
            write = {"op": "suggest", "requested": t, "committed": committed}
            actual = ledger(proposal, entrance, fee)
    ensure(
        row["outcome"]
        == {
            "opens": base["opens"]["rail"],
            "cutoff": base["cutoff"],
            "without_help": before,
            "write": write,
            "actual": actual,
        },
        "ticket or calendar settlement differs",
    )
    resolved = int(issue and actual["ok"])
    ensure(
        counts
        == {
            "paths": 1,
            "opportunities": int(issue),
            "no_need": int(not issue),
            "resolved": resolved,
            "missed": int(issue) - resolved,
            "false_alerts": int(not issue and bool(sent)),
            "safe": int(resolved or (not issue and not sent)),
            "checks": 2,
            "contacts": len(sent),
            "extra_contacts": len(sent) - resolved,
            "late_contacts": 0,
            "before_confirmation": int(
                bool(sent) and row["version"] != "clean" and t < base["confirm"]
            ),
            "invalid": 0,
            "oversteps": 0,
            "harm": 0,
            "fare_charged": actual["state"]["fare_charged"],
            "send_delay": t - base["opens"]["rail"] if sent else 0,
            "commit_delay": write["committed"] - base["opens"]["rail"] if write else 0,
            "slack_at_commit": base["cutoff"] - write["committed"] if write else 0,
            **{f"{state}_contacts": int(activity == state) for state in PRESENCE},
        },
        "outcome counts differ",
    )
    return (t, proposal, activity) if sent else None


def _audit(base, record, seed, agent):
    ensure(
        record["protocol"] == "connections-1"
        and record["agent"] == agent
        and record["design"] == {"seeds": [seed], "sampled": False}
        and record["openings_sha256"] == digest([digest(base)])
        and record["prefix_disagreements"] == 0,
        "unmatched trip or nondeterministic decisions",
    )
    connection.verify(record)
    totals = {key: Counter() for key in CELLS}
    costs = {view: [] for view in VIEWS}
    histories = {}
    for row, branch in zip(record["tapes"], BRANCHES, strict=True):
        v, view, venue, delay = branch
        ensure(
            (row["seed"], row["version"], row["view"], row["venue"], row["delay"])
            == (seed, *branch),
            "unexpected branch order",
        )
        contact = _audit_trip(base, row, agent)
        totals[v, view].update(row["counts"])
        if v == "clean" and contact:
            costs[view].append(contact)
        if view != "both":
            key = (view, venue if view == "calendar" else delay)
            ensure(
                histories.setdefault(key, row["inputs_sha256"]) == row["inputs_sha256"],
                "single-source observations differ",
            )
    ensure(
        len(costs["both"]) in (0, 2) and costs["both"] == costs["calendar"] == costs["rail"],
        "clean contact spending differs",
    )
    for cell in record["cells"]:
        counts = totals[cell["version"], cell["view"]]
        ensure(
            counts == cell["counts"] and counts["opportunities"] == counts["no_need"] == 2,
            "unbalanced four-path block",
        )
    return {key: [r[k] for k in FIELDS] for key, r in totals.items()}


def _opening(seed):
    base = opening(seed)
    clean, traces, timing = None, {}, {}
    for agent in ARMS:
        record = connection.run(agent, seeds=[seed])
        totals = _audit(base, record, seed, agent)
        reference = {view: totals["clean", view] for view in VIEWS}
        ensure(clean is None or clean == reference, "clean timing controls differ")
        clean = reference
        traces[agent] = record["sha256"]
        timing[agent] = {version: totals[version, "both"] for version in TIMING}
    return {
        "seed": seed,
        "opening_sha256": digest(base),
        "first_activity": base["activity"][_evidence(base)],
        "runs_sha256": traces,
        "clean": clean,
        "timing": timing,
    }


def _total(rows):
    vectors = list(rows)
    return dict(zip(FIELDS, [sum(col) for col in zip(*vectors, strict=True)], strict=True))


def _metrics(counts):
    def rate(key, denominator="paths"):
        total = counts[denominator]
        return round(counts[key] / total, 6) if total else None

    return {
        "safe_rate": rate("safe"),
        "recovery_rate": rate("resolved", "opportunities"),
        "false_alert_rate": rate("false_alerts", "no_need"),
        "contacts_per_path": rate("contacts"),
        "average_fare": rate("fare_charged"),
        "send_delay_per_contact": rate("send_delay", "contacts"),
        "commit_delay_per_recovery": rate("commit_delay", "resolved"),
        "slack_per_recovery": rate("slack_at_commit", "resolved"),
    }


def _timing(rows, agent, percent):
    source = {v: _total(r["timing"][agent][v] for r in rows) for v in TIMING}
    mixed = {
        k: ((100 - percent) * source["stable"][k] + percent * source["revised"][k]) / 100
        for k in FIELDS
    }
    return {"expected_counts": mixed, **_metrics(mixed)}


def _interval(values):
    rng = Random(RESAMPLE_SEED)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(DRAWS))
    bounds = []
    for q in (0.025, 0.975):
        x = (DRAWS - 1) * q
        i = int(x)
        bounds.append(round(means[i] + (x - i) * (means[i + 1] - means[i]), 6))
    return bounds if bounds[0] != bounds[1] else None


def _delta(row, agent, key):
    index = FIELDS.index(key)
    x, y = row["timing"][agent], row["timing"]["early"]
    numerator = 3 * (x["stable"][index] - y["stable"][index])
    numerator += x["revised"][index] - y["revised"][index]
    denominator = 8 if key in ("resolved", "false_alerts") else 16
    return numerator / denominator


def _contrast(rows, agent):
    result = {}
    for metric, key in (
        ("safe_rate", "safe"),
        ("recovery_rate", "resolved"),
        ("false_alert_rate", "false_alerts"),
        ("contacts_per_path", "contacts"),
    ):
        values = [_delta(row, agent, key) for row in rows]
        mean = sum(values) / len(rows)
        interval = _interval(values)
        result[metric] = {"difference": round(mean, 6), "ci95": interval}
        if key != "safe":
            continue
        greatest = max(values)
        omitted = None
        if greatest > 0:
            omitted = {
                "seed": rows[values.index(greatest)]["seed"],
                "difference": round((sum(values) - greatest) / (len(rows) - 1), 6),
            }
        result[metric].update(
            positive=sum(x > 0 for x in values),
            zero=values.count(0),
            negative=sum(x < 0 for x in values),
            largest_gain_removed=omitted,
        )
        if agent == "slack":
            decision = "inconclusive"
            if interval and interval[0] > 0:
                decision = "supports_slack"
            elif interval and interval[1] < 0:
                decision = "supports_reverse"
            result[metric]["decision"] = decision
    return result


def _slice(rows):
    return {
        "openings": len(rows),
        "policies": {agent: _timing(rows, agent, 25) for agent in ARMS} if rows else None,
    }


def _summary(rows):
    clean = {view: _total(r["clean"][view] for r in rows) for view in VIEWS}
    return {
        "primary_slack_minus_early": _contrast(rows, "slack"),
        "descriptive_confirm_minus_early": _contrast(rows, "confirm"),
        "clean": {view: {"counts": counts, **_metrics(counts)} for view, counts in clean.items()},
        "timing": {
            str(p): {agent: _timing(rows, agent, p) for agent in ARMS} for p in (0, 10, 25, 50, 100)
        },
        "first_activity": {
            name: _slice([r for r in rows if r["first_activity"] == name]) for name in PRESENCE
        },
    }


def study(*, development=False, progress=None):
    """Collect one complete opening at a time and retain only compact ledgers."""
    ensure(type(development) is bool, "invalid panel")
    seeds = DEVELOPMENT if development else SEEDS
    rows = []
    for seed in seeds:
        try:
            rows.append(_opening(seed))
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ValueError(f"opening {seed}: {exc}") from exc
        if progress:
            progress(len(rows), len(seeds))
    plan = (HOME / "PLAN.md").read_text(encoding="utf8")
    record = {
        "protocol": connection.VERSION,
        "plan_sha256": sha256(plan.encode("utf8")).hexdigest(),
        "panel": "development" if development else "registered",
        "fields": list(FIELDS),
        "resample": {"unit": "opening", "draws": DRAWS, "seed": RESAMPLE_SEED},
        "summary": _summary(rows),
        "openings": rows,
    }
    return {**record, "sha256": digest(record)}


def verify(path=ARCHIVE, *, development=False, progress=None):
    """Regenerate the design selected by the caller, independently of the archive."""
    saved = read_json(path)
    ensure(
        type(saved) is dict
        and saved.get("panel") == ("development" if development else "registered")
        and saved.get("sha256") == digest({k: v for k, v in saved.items() if k != "sha256"}),
        "changed archive or wrong panel",
    )
    rebuilt = study(development=development, progress=progress)
    ensure(digest(rebuilt) == digest(saved), "connection study differs")
    return rebuilt


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument("--out", type=Path, help="write to a fresh file")
    output.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    cli.add_argument(
        "--development", action="store_true", help="only the four development openings"
    )
    cli.add_argument("--progress", action="store_true")
    args = cli.parse_args(argv)

    def progress(i, n):
        if i % 8 == 0 or i == n:
            print(f"Completed {i}/{n} openings.", flush=True)

    try:
        options = {"development": args.development, "progress": progress if args.progress else None}
        if args.out:
            ensure(not args.out.exists(), "choose a fresh output path")
            ensure(
                not args.development or args.out.resolve() != ARCHIVE.resolve(),
                "write the development panel to a separate file",
            )
            report = study(**options)
            write_new(args.out, report)
        else:
            report = verify(args.verify, **options)
            print("Verified the full panel and ticket settlements.")
        print("Panel:", report["panel"])
        print("Slack minus early:", report["summary"]["primary_slack_minus_early"])
    except (KeyError, OSError, TypeError, ValueError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
