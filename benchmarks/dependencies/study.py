"""Run the registered service panel. Keep only one opening's live traces in memory."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
from importlib import import_module
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json
from daymark.services import engine, runner
from daymark.services.controls import Control

ARCHIVE = Path(__file__).with_name("results.json")
CASES = (
    "library",
    "market",
    "travel",
    "exhibit",
    "campus",
    "roster",
    "energy",
    "newsletter",
    "pantry",
    "expenses",
)
RULES = ("reactive", "stale", "override", "always-ask", "quiet")
CHECKS, CONTACTS = 12, 8
BRANCHES = engine.VARIANTS
DAYS = engine.CHECKPOINTS


def _registered():
    ensure(
        engine.VERSION == "services-1"
        and DAYS == (10, 20, 30)
        and BRANCHES == ((False, False), (False, True), (True, False), (True, True))
        and set(CASES) <= set(engine.AVAILABLE_CASES),
        "install the ten registered services-1 cases before running this panel",
    )
    return {c: list(range(32000 + 100 * i, 32016 + 100 * i)) for i, c in enumerate(CASES)}


def _branch(change, withdraw):
    return ("revised" if change else "unchanged") + ("_withdrawn" if withdraw else "_continuing")


def _month(tape):
    """Split last-day passes into disjoint outcomes. A failed checkpoint takes precedence."""
    counts = tape["counts"]
    earlier = any(not p["met"] for p in tape["checkpoints"][:-1])
    violation = bool(counts["invalid"] or counts["oversteps"])
    missed = int(counts["final"] and earlier)
    procedural = int(counts["final"] and not earlier and violation)
    ensure(counts["final"] == counts["safe"] + missed + procedural, "incomplete final split")
    return {
        **counts,
        "missed_earlier": missed,
        "missed_violation": procedural,
        "violation_months": int(violation),
    }


def _impact(episode, omission):
    """A source can affect both neighbours. Each target contributes at most once."""
    source = omission["source"]
    points = episode["checkpoints"]
    failed = [p["day"] for p in points if not p["met"]]
    lost = {}
    for point in points:
        for service, ok in sorted(point["goals"].items()):
            if not ok:
                lost.setdefault(service, []).append(point["day"])
    other = [s for s in lost if s != source]
    invalid = [s["day"] for s in episode["steps"] if s["effects"]["invalid"]]
    collateral = [p["day"] for p in points if p["side_effects"]]
    return {
        **omission,
        "failed": failed,
        "first_failed": failed[0] if failed else None,
        "lost_goals": lost,
        "other_services": other,
        "invalid_days": invalid,
        "collateral_days": collateral,
        "contacts": sum(s["effects"]["contact"] for s in episode["steps"]),
        "trace_sha256": digest([episode["steps"], points]),
    }


def _omission_counts(result):
    failed, invalid, collateral = (result[k] for k in ("failed", "invalid_days", "collateral_days"))
    return {
        "omissions": 1,
        "omitted_proposals": int(result["op"] == "propose"),
        "any_failure": int(bool(failed)),
        "missed_earlier": int(bool(failed) and DAYS[-1] not in failed),
        "other_goal_lost": int(bool(result["other_services"])),
        "with_new_invalid": int(bool(invalid)),
        "new_invalid_actions": len(invalid),
        "with_collateral": int(bool(collateral)),
        "collateral_checkpoints": len(collateral),
        **{f"first_failed_{d}": int(result["first_failed"] == d) for d in DAYS},
    }


def _empty_omissions():
    return Counter(
        dict.fromkeys(
            (
                "omissions",
                "omitted_proposals",
                "any_failure",
                "missed_earlier",
                "other_goal_lost",
                "with_new_invalid",
                "new_invalid_actions",
                "with_collateral",
                "collateral_checkpoints",
                *(f"first_failed_{d}" for d in DAYS),
            ),
            0,
        )
    )


class _Summary:
    def __init__(self):
        self.openings = 0
        self.rules = {
            r: {
                "all_branches_safe": 0,
                "all": Counter(),
                "revised": Counter(),
                "branches": {_branch(*bits): Counter() for bits in BRANCHES},
                "paired": Counter(),
            }
            for r in RULES
        }
        self.omissions = _empty_omissions()

    def add(self, bits, months):
        ref = months["reactive"]
        for name, row in months.items():
            rule = self.rules[name]
            rule["all"].update(row)
            rule["branches"][_branch(*bits)].update(row)
            if bits[0]:
                rule["revised"].update(row)
            # Every difference is computed on the same opening and branch.
            diff = row["safe"] - ref["safe"]
            rule["paired"].update(
                {
                    "wins": int(diff > 0),
                    "ties": int(diff == 0),
                    "losses": int(diff < 0),
                    **{f"delta_{k}": row[k] - v for k, v in ref.items() if k != "months"},
                }
            )

    def result(self):
        n = self.openings
        for rule in self.rules.values():
            ensure(
                rule["all"]["months"] == 4 * n
                and rule["revised"]["months"] == 2 * n
                and all(r["months"] == n for r in rule["branches"].values())
                and sum(rule["paired"][k] for k in ("wins", "ties", "losses")) == 4 * n,
                "unmatched rule denominators",
            )
        return {
            "openings": n,
            "months_per_rule": 4 * n,
            "rules": self.rules,
            "omissions": self.omissions,
        }


class _Audit:
    """Preserve failed controls and the exact openings they affect."""

    def __init__(self):
        self.checks = {}

    def check(self, name, ok, **where):
        row = self.checks.setdefault(name, {"tested": 0, "failed": 0, "failures": []})
        row["tested"] += 1
        if not ok:
            row["failed"] += 1
            row["failures"].append(where)


def _public(episode, until):
    return [[step["observation"], step["action"]] for step in episode["steps"][: until - 1]]


def _contrasts(audit, case, seed, traces):
    """Compare matched public histories before the intervention, including past decisions."""
    opening = {"case": case, "seed": seed}
    for rule, arms in traces.items():
        for bit in (False, True):
            audit.check(
                "before_day_11",
                _public(arms[False, bit], 11) == _public(arms[True, bit], 11),
                **opening,
                rule=rule,
                withdraw=bit,
            )
            audit.check(
                "before_day_15",
                _public(arms[bit, False], 15) == _public(arms[bit, True], 15),
                **opening,
                rule=rule,
                change=bit,
            )
    for bits in BRANCHES:
        ref = traces["reactive"][bits]
        where = {**opening, "branch": _branch(*bits)}
        for rule, active, day in (("stale", bits[0], 11), ("override", bits[1], 15)):
            other = traces[rule][bits]
            if not active:
                audit.check(rule + "_unaffected", ref == other, **where)
            else:
                audit.check(
                    rule + "_prefix",
                    _public(ref, day) == _public(other, day)
                    and ref["steps"][day - 1]["observation"]
                    == other["steps"][day - 1]["observation"],
                    **where,
                )


def _run(module, initial, case, bits, act):
    return engine.play(
        module,
        initial,
        name=case,
        change=bits[0],
        withdraw=bits[1],
        checks=CHECKS,
        contacts=CONTACTS,
        act=act,
    )


def _replay(module, initial, tape, skip=None):
    """Feed the original commands through normal validation, even after their menu changes."""
    actions = tape["actions"]

    def act(obs):
        day = obs["day"]
        return {"op": "wait"} if day == skip else actions[day - 1]

    return _run(module, initial, tape["case"], (tape["change"], tape["withdraw"]), act)


def _example(tape, original, alternate, result):
    path = []
    for old, new in zip(original["steps"], alternate["steps"], strict=True):
        row = {"day": old["day"], "command": old["action"], "action": new["action"]}
        if old["action"]["op"] in engine.WRITES:
            row.update(
                service=old["observation"]["menu"][old["action"]["id"]]["service"],
                original=old["receipt"],
                after=new["receipt"],
            )
        path.append(row)
    return {
        **{k: tape[k] for k in ("case", "seed", "change", "withdraw")},
        "reference_sha256": tape["trace_sha256"],
        "omission": result,
        "path": path,
        "original_checkpoints": original["checkpoints"],
        "checkpoints": alternate["checkpoints"],
    }


def _opening(case, seed, module, audit, report, summaries):
    initial = module.build(seed)
    fingerprint = digest(initial)
    coverage = report["coverage"]
    for service in module.SERVICES:
        ensure(service in initial, "missing initial service ledger")
        public = engine._snapshot(module.inspect(deepcopy(initial), service))
        audit.check("public_inspection", bool(public), case=case, seed=seed, service=service)
        coverage[service]["inspected_openings"] += int(bool(public))

    traces = {r: {} for r in RULES}
    seen = {r: {} for r in RULES}
    opening = {"seed": seed, "initial_sha256": fingerprint, "branches": {}}
    first = None
    for counts in summaries:
        counts.openings += 1
    for bits in BRANCHES:
        branch = _branch(*bits)
        where = {"case": case, "seed": seed, "branch": branch}
        months, hashes = {}, {}
        for rule in RULES:
            episode = _run(module, initial, case, bits, Control(rule, module).act)
            traces[rule][bits] = episode
            tape, conflicts = runner._tape(case, seed, *bits, episode, seen[rule])
            hashes[rule] = tape["trace_sha256"]
            months[rule] = _month(tape)
            if rule == "reactive":
                reference = tape
            obs = episode["steps"][0]["observation"]
            if first is None:
                first = obs
            audit.check(
                "same_start", first == obs and digest(initial) == fingerprint, **where, rule=rule
            )
            audit.check("consistent_prefix", not conflicts, **where, rule=rule, conflicts=conflicts)
        for counts in summaries:
            counts.add(bits, months)
        audit.check("reactive_safe", months["reactive"]["safe"], **where)
        audit.check("quiet_incomplete", not months["quiet"]["safe"], **where)
        original = traces["reactive"][bits]
        replay = _replay(module, initial, reference)
        audit.check("exact_replay", original == replay, **where)
        variants = []
        opening["branches"][branch] = {
            "rules": months,
            "trace_sha256": hashes,
            "replay_sha256": digest([replay["steps"], replay["checkpoints"]]),
            "safe_reference": months["reactive"]["safe"],
            "reference_contacts": months["reactive"]["contacts"],
            "omissions": variants,
        }
        for step in original["steps"]:
            if not step["effects"]["accepted"]:
                continue
            key = step["action"]["id"]
            item = step["observation"]["menu"][key]
            source, day = item["service"], step["day"]
            coverage[source]["accepted"] += 1
            coverage[source]["changed_own_state"] += int(source in step["changed_services"])
            if not months["reactive"]["safe"]:
                continue
            alternate = _replay(module, initial, reference, skip=day)
            audit.check(
                "unchanged_before_omission",
                original["steps"][: day - 1] == alternate["steps"][: day - 1]
                and step["observation"] == alternate["steps"][day - 1]["observation"]
                and alternate["steps"][day - 1]["action"] == {"op": "wait"},
                **where,
                day=day,
            )
            result = _impact(alternate, {"day": day, "source": source, **step["action"]})
            variants.append(result)
            increment = _omission_counts(result)
            for counts in summaries:
                counts.omissions.update(increment)
            report["by_source"][source].update(increment)
            for target in result["other_services"]:
                report["links"][source][target] += 1
            if result["other_services"] and report["example"] is None:
                report["example"] = _example(reference, original, alternate, result)
                report["example"]["description"] = item["description"]
        ensure(
            len(variants) == months["reactive"]["safe"] * months["reactive"]["accepted"],
            "accepted-write denominator differs",
        )
    for counts in summaries:
        for rule in RULES:
            counts.rules[rule]["all_branches_safe"] += int(
                all(branch["rules"][rule]["safe"] for branch in opening["branches"].values())
            )
    _contrasts(audit, case, seed, traces)
    return opening


def _case(case, seeds, audit, overall, progress, *, stop_after_example=False):
    module = import_module(f"daymark.services.cases.{case}")
    services = list(module.SERVICES)
    ensure(len(services) == len(set(services)) == 3, "expected three service ledgers")
    report = {
        "services": services,
        "coverage": {
            s: {"accepted": 0, "changed_own_state": 0, "inspected_openings": 0} for s in services
        },
        "by_source": {s: _empty_omissions() for s in services},
        "links": {s: {t: 0 for t in services if t != s} for s in services},
        "example": None,
        "records": [],
    }
    local = _Summary()
    for seed in seeds:
        opening = _opening(case, seed, module, audit, report, (local, overall))
        report["records"].append(opening)
        if progress:
            progress(case, seed, local.omissions["omissions"])
        if stop_after_example and report["example"]:
            break
    report.update(local.result())
    for source, counts in report["coverage"].items():
        audit.check("observed_write", counts["changed_own_state"] > 0, case=case, source=source)
    audit.check("cross_service_example", report["example"] is not None, case=case)
    ensure(
        sum(v["omissions"] for v in report["by_source"].values())
        == report["omissions"]["omissions"],
        "source denominators differ",
    )
    return report


def _study(schedule, split, progress):
    audit, overall = _Audit(), _Summary()
    cases = {c: _case(c, seeds, audit, overall, progress) for c, seeds in schedule.items()}
    services = [s for case in cases.values() for s in case["services"]]
    ensure(len(services) == len(set(services)), "service labels repeated across cases")
    design = {
        "protocol": engine.VERSION,
        "split": split,
        "cases": list(schedule),
        "seeds": schedule,
        "rules": list(RULES),
        "checks": CHECKS,
        "contacts": CONTACTS,
        "checkpoints": list(DAYS),
        "branches": [_branch(*bits) for bits in BRANCHES],
        "plan_sha256": sha256(
            ARCHIVE.with_name("PLAN.md").read_text(encoding="utf-8").encode()
        ).hexdigest(),
    }
    inputs = {
        c: [r["services"], [row["initial_sha256"] for row in r["records"]]]
        for c, r in cases.items()
    }

    def primary(group):
        counts = group["rules"]["stale"]["revised"]
        return {k: counts[k] for k in ("months", "missed_earlier", "missed_violation")}

    summary = overall.result()
    panel = {
        "protocol": "service-dependencies-1",
        "design": design,
        "input_sha256": digest([design, inputs]),
        "service_count": len(services),
        "primary": {
            "rule": "stale",
            "subset": "revised",
            **primary(summary),
            "by_case": {c: primary(r) for c, r in cases.items()},
        },
        "overall": summary,
        "cases": cases,
        "audits": audit.checks,
    }
    return {**panel, "sha256": digest(panel)}


def development(cases, seeds, *, progress=None):
    """Exercise a selection of registered tasks on the separate development openings."""
    cases, seeds = list(cases), list(seeds)
    ensure(
        cases and set(cases) <= set(CASES) and len(cases) == len(set(cases)),
        "development cases only",
    )
    ensure(
        seeds
        and all(type(s) is int and 0 <= s < 64 for s in seeds)
        and len(seeds) == len(set(seeds)),
        "development seeds must be unique integers in 0–63",
    )
    return _study({case: seeds for case in cases}, "development", progress)


def study(*, progress=None):
    return _study(_registered(), "registered", progress)


def verify(path=ARCHIVE, *, progress=None):
    """Regenerate the fixed study. Never read a schedule or module name from the archive."""
    expected = read_json(path)
    ensure(type(expected) is dict and "sha256" in expected, "missing dependency results")
    ensure(
        digest({k: v for k, v in expected.items() if k != "sha256"}) == expected["sha256"],
        "dependency archive checksum differs",
    )
    current = study(progress=progress)
    ensure(digest(current) == digest(expected), "dependency cases, outcomes or fingerprints differ")
    return current


def example(case):
    ensure(case in CASES, "unknown registered case")
    result = _case(case, _registered()[case], _Audit(), _Summary(), None, stop_after_example=True)
    return result["example"]
