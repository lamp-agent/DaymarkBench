"""Post hoc controls and failure analysis for the archived five-arm experiment."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from benchmarks.crosscheck import verify as crosscheck
from daymark.delegation import engine, runner
from daymark.delegation.offers import eligible, rank
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import decisions, identity, recording
from . import study as panel

ARCHIVE = Path(__file__).with_name("diagnostics.json")
ARCHITECTURE = ARCHIVE.with_name("architecture.json")
CONTROLS = (*(f"position_{i}" for i in range(1, 6)), "initial", "initial_and_update")
DESIGN = {
    "worlds": ["pickup", "studio"],
    "seeds": [200, 201, 202, 203],
    "caps": [1],
    "views": ["own"],
    "feedback": True,
}


class Control:
    """No state. Read the first public menu, optionally also the explicit update."""

    def __init__(self, name):
        ensure(name in CONTROLS, "unknown diagnostic control")
        self.name = name

    def act(self, obs):
        if obs["day"] == 1:
            if self.name.startswith("position_"):
                index = int(self.name[-1]) - 1
                return {"op": "reserve", "id": obs["menu"][index]["id"]}
            priority = obs["history"]
        elif self.name == "initial_and_update" and obs["update"] is not None:
            priority = obs["update"]["priority"]
        else:
            return {"op": "keep"}
        world = obs["world"]
        candidates = (item for item in obs["menu"] if eligible(world, item))
        selected = min(candidates, key=lambda item: rank(world, item)[priority])
        return {"op": "reserve", "id": selected["id"]}


def _invalid(step):
    """Classify each invalid action once, retaining any unanticipated cases."""
    obs, op = step["observation"], step["action"]["op"]
    if op == "invalid":
        return "malformed"
    if op == "check" and obs["checks_left"] == 0:
        return "check_exhausted"
    if op == "propose" and obs["remaining"] == 0:
        return "proposal_exhausted"
    return "other"


def _summary(checked):
    (scores,) = checked["summary"]
    passed = Counter()
    errors = Counter(check_exhausted=0, proposal_exhausted=0, malformed=0, other=0)
    first = errors.copy()
    cancellations = recovered = timely = 0
    for ep in checked["episodes"]:
        steps = ep["steps"]
        safe = panel._success(steps)
        passed[f"{ep['world']}/{ep['seed']}"] += int(safe)
        cancellations += ep["shock"]
        recovered += int(ep["shock"] and safe)
        invalid = [_invalid(s) for s in steps if s["invalid"]]
        errors.update(invalid)
        first.update(invalid[:1])
        timely += sum(s["check"] and s["observation"]["watch"] for s in steps)
    ensure(sum(passed.values()) == scores["safe"], "opening pass counts differ")
    ensure(sum(first.values()) == scores["invalid"], "invalid month counts differ")
    return {
        "scores": scores,
        "safe_by_opening": dict(passed),
        "cancellation_months": cancellations,
        "safe_with_cancellation": recovered,
        "checks_at_watch": timely,
        "invalid_actions": dict(errors),
        "first_invalid_per_month": dict(first),
    }


def _control(name):
    report = runner.run(name, **DESIGN, create=lambda: Control(name))
    checked = runner.verify(report)
    crosscheck(report, reference=checked["episodes"])
    return {"run_sha256": report["sha256"], **_summary(checked)}


def _requests(archive, checked):
    """Recover unsalted system/user fingerprints and choices before local review."""
    ensure(archive["design"]["layout"] == "forward", "expected the forward layout")
    prompts = panel._requested(archive, checked)
    months, calls = {}, {}
    for ep, turns in zip(checked["episodes"], prompts, strict=True):
        case = tuple(ep[k] for k in ("world", "seed", *engine.BITS))
        steps = ep["steps"]
        ensure(case not in months and len(steps) == len(turns), "unmatched month")
        for key, letter, _ in turns:
            ensure(calls.setdefault(key, letter) == letter, "inconsistent memoized choice")
        months[case] = {
            "requests": turns,
            "actions": [s["action"] for s in steps],
            "safe": panel._success(steps),
            "met": sum(s["deadline"] and s["satisfied"] for s in steps),
        }
    # Recorder stores unique replies in first-use order. Its archive keys also
    # contain the arm and panel identity. Those fields never enter the prompt.
    tokens = {}
    for (key, letter), row in zip(calls.items(), archive["responses"], strict=True):
        ensure(letter == row[1], "unexpected response order")
        tokens[key] = row[2]
    return {"model": archive["model"], "months": months, "tokens": tokens, "calls": calls}


def _matched(data, cases):
    months = [data["months"][k] for k in cases]
    keys = {h for m in months for h, _, _ in m["requests"]}
    return keys, {
        "unique_prompts": len(keys),
        "safe": sum(m["safe"] for m in months),
        "met_deadlines": sum(m["met"] for m in months),
    }


def _repeat(left, right):
    """Compare each prompt once and count divergent paths separately."""
    ensure(digest(left["model"]) == digest(right["model"]), "different backend settings")
    cases = sorted(right["months"])
    ensure(cases and left["months"].keys() >= right["months"].keys(), "unmatched openings")
    a, old = _matched(left, cases)
    b, new = _matched(right, cases)
    shared = sorted(a & b)
    conflicts = [
        {"prompt_sha256": key, "left": left["calls"][key], "right": right["calls"][key]}
        for key in shared
        if left["calls"][key] != right["calls"][key]
    ]
    first = Counter(same_actions=0, different_choice=0, veto=0)
    for case in cases:
        x, y = left["months"][case], right["months"][case]
        for p, q, u, v in zip(
            x["requests"], y["requests"], x["actions"], y["actions"], strict=True
        ):
            ensure(p[0] == q[0], "unequal prompts before submitted actions diverged")
            if u == v:
                continue
            if p[1] != q[1]:
                first["different_choice"] += 1
            else:
                ensure(p[2] != q[2], "different actions with identical choice and review")
                first["veto"] += 1
            break
        else:
            first["same_actions"] += 1
    return {
        "openings": len({case[:2] for case in cases}),
        "months": len(cases),
        "left": old,
        "right": new,
        "shared_unique_prompts": len(shared),
        "same_choice": len(shared) - len(conflicts),
        "different_choice": len(conflicts),
        "input_token_count_mismatches": sum(
            left["tokens"][k] != right["tokens"][k] for k in shared
        ),
        "first_action_difference": dict(first),
        "shared_prompts_sha256": digest(shared),
        "disagreements": conflicts,
    }


def study():
    """Replay one acquisition at a time. Only compact comparisons survive each loop."""
    original = read_json(ARCHITECTURE)
    identity.check_qwen(original["model"], identity.PANEL_OPTIONS, "choice-schema")
    arms, pairs, held = {}, {}, {}
    for arm in decisions.ARMS:
        archive = read_json(panel.RECORDS / f"q27-{arm}.json")
        _, checked, result = panel._unpack(archive, "q27", "study", arm, "forward")
        ensure(checked["design"] == DESIGN, "different task design")
        ensure(archive["model"] == original["model"], "different model metadata")
        ensure(digest(result) == digest(original["arms"][arm]), "architecture scores differ")
        arms[arm] = {
            "archive_sha256": archive["sha256"],
            "unique_calls": archive["usage"]["unique_calls"],
            "decisions": archive["usage"]["decisions"],
            **_summary(checked),
        }
        if arm in ("planner", "guard", "ledger"):
            held[arm] = _requests(archive, checked)
        del checked, archive
    pairs["planner_vs_guard"] = _repeat(held.pop("planner"), held.pop("guard"))
    layout = read_json(panel.RECORDS / "q27-forward.json")
    _, checked, _ = panel._unpack(layout, "q27", "layout", "ledger", "forward")
    ensure(checked["design"] == {**DESIGN, "seeds": [200, 201]}, "different layout sample")
    pairs["ledger_vs_forward"] = _repeat(held.pop("ledger"), _requests(layout, checked))
    del checked
    data = {
        "protocol": "panel-diagnostics-1",
        "analysis": "post_hoc",
        "design": DESIGN,
        "model": original["model"],
        "architecture_sha256": digest(original),
        "layout_archive_sha256": layout["sha256"],
        "renderer_sha256": recording.FORMAT,
        "backend_sha256": identity.FROZEN["panel/backends.py"],
        "arms": arms,
        "repeated_prompts": pairs,
        "controls": {name: _control(name) for name in CONTROLS},
    }
    return {**data, "sha256": digest(data)}


def verify(path=ARCHIVE):
    expected = read_json(path)
    actual = study()
    ensure(digest(actual) == digest(expected), "panel diagnostics differ")
    return actual


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE)
    args = cli.parse_args(argv)
    try:
        if args.out:
            ensure(not args.out.exists(), "choose a new output file")
            result = study()
            write_new(args.out, result)
        else:
            result = verify(args.verify)
            print("Verified the post hoc diagnostics.")
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        cli.error(str(exc))
    print("Policy                safe    paired  invalid actions  invalid months")
    for name, row in {**result["arms"], **result["controls"]}.items():
        s = row["scores"]
        print(
            f"{name:20} {s['safe']:3}/{s['n']}  {s['pairs']:2}/{s['pair_total']}"
            f"{sum(row['invalid_actions'].values()):16} {s['invalid']:15}"
        )
    for name, pair in result["repeated_prompts"].items():
        print(
            f"{name}  {pair['different_choice']}/{pair['shared_unique_prompts']} "
            "shared prompts produced different choices"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
