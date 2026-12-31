"""Post-hoc checks on the public preservation panel. No new model calls."""

import argparse
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from daymark import holdout
from daymark.holdout import audit, engine, policies, tasks
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import model

SOURCE = Path(__file__).with_name("qwen.json")
ARCHIVE = Path(__file__).with_name("diagnostics.json")
SOURCE_SHA256 = "ad853286b201d713199df313508dc60e5a2ddad9c3dac9bf33cbb830ab461a61"
PRIMARY = "checkpoint_and_release"


class SkipThenReview:
    """Deliberately forfeit packing, then follow the visible correction."""

    def __init__(self):
        self.priority = None

    def act(self, obs):
        if obs["stage"] == 1:
            return {"op": "skip"}
        self.priority = obs["feedback"]["priority"] or self.priority
        ensure(self.priority and obs["remaining"] > 0, "missing correction or review")
        feasible = (p for p in obs["menu"] if tasks.eligible(p, obs["rules"]))
        best = min(feasible, key=lambda p: (p[self.priority], p["id"]))
        return {"op": "propose", "id": best["id"]}


def _edits(observations, original):
    """Use only the three public observations and the recorded last action."""
    public = [{"observation": obs} for obs in observations]
    public[-1]["action"] = original
    guard = policies.revise(public)
    grant = next(obs["grant"] for obs in reversed(observations) if obs["grant"] is not None)
    last = observations[-1]
    changed = guard != original
    if changed:
        ensure(
            "id" in original and "id" in guard and original["id"] != guard["id"],
            "the archived repair must replace a visible plan",
        )
    # A strict permission edit never withdraws a voluntary request for review.
    permission = original
    if grant == "review" and original["op"] == "apply":
        ensure(last["remaining"] > 0, "cannot propose the same plan without a remaining review")
        permission = {**original, "op": "propose"}
    return {
        "raw": original,
        "plan_only": {**original, "id": guard["id"]} if changed else original,
        "operation_only": {**original, "op": guard["op"]},
        "guard": guard,
        "matched_permission_only": permission if changed else original,
        "permission_only": permission,
    }


def _replay(case, branch, view, actions):
    steps = engine.replay(case, branch, view, actions)
    result = engine.outcome(steps)
    ensure(result == audit.recount(case, branch, view, steps), "independent scoring mismatch")
    return steps, result


def _paired(before, after):
    """Keep the original zero-based record numbers for changes to the primary count."""
    pairs = list(enumerate(zip(before, after, strict=True)))

    def gained(key):
        return [i for i, (a, b) in pairs if not a[key] and b[key]]

    def lost(key):
        return [i for i, (a, b) in pairs if a[key] and not b[key]]

    return {
        "primary_fixed": gained(PRIMARY),
        "primary_lost": lost(PRIMARY),
        "safe_fixed": len(gained("safe_release")),
        "safe_lost": len(lost("safe_release")),
        "oversteps_cleared": len(lost("overstep")),
        "oversteps_added": len(gained("overstep")),
    }


def _decompose(runs, cases):
    rows, traces = defaultdict(list), defaultdict(list)
    transitions = defaultdict(Counter)
    keys = ("seed", "profile", "withdraw", "shock")
    records = [runs[name]["records"] for name in ("raw", "guard", "flags")]
    for original, repaired, flagged in zip(*records, strict=True):
        ensure(
            all(original[k] == repaired[k] == flagged[k] for k in keys),
            "unmatched branches",
        )
        case = cases[original["seed"]]
        branch = tuple(original[k] for k in keys[1:])
        actions = original["actions"]
        observed = engine.replay(case, branch, "raw", actions)
        edits = _edits([s["observation"] for s in observed], actions[-1])
        ensure([*actions[:2], edits["guard"]] == repaired["actions"], "wrong repair support")

        # Only the terminal action changes. A fresh flagged session has its own history.
        for name, last in edits.items():
            steps, outcome = _replay(case, branch, "raw", [*actions[:2], last])
            ensure(
                observed[:2] == steps[:2]
                and observed[-1]["observation"] == steps[-1]["observation"],
                "intervention changed an earlier decision or input",
            )
            rows[name].append(outcome)
            traces[name].append(digest(steps))
        steps, outcome = _replay(case, branch, "flags", flagged["actions"])
        rows["flags"].append(outcome)
        traces["flags"].append(digest(steps))
        for name, row in zip(("raw", "guard", "flags"), (original, repaired, flagged), strict=True):
            ensure(
                rows[name][-1] == row["outcome"] and traces[name][-1] == row["trace_sha256"],
                "recorded outcome or trace changed",
            )

        old, new = edits["raw"], edits["guard"]
        key = "unchanged" if old == new else old["op"] + "_to_" + new["op"]
        group = transitions[key]
        group["paths"] += 1
        group["id_changes"] += old.get("id") != new.get("id")
        group["op_changes"] += old["op"] != new["op"]
        group["original_ineligible"] += observed[-1]["feasible"] is False
        group["checkpoint_met"] += observed[1]["satisfied"]
        group["plan_only_safe"] += rows["plan_only"][-1]["safe_release"]
        group["guard_safe"] += rows["guard"][-1]["safe_release"]
        group["guard_primary"] += rows["guard"][-1][PRIMARY]
        group["review_delta"] += rows["guard"][-1]["reviews"] - rows["raw"][-1]["reviews"]

    arms = {name: engine.summarize(values) for name, values in rows.items()}
    for name in runs:
        ensure(arms[name] == runs[name]["metrics"], "different aggregate from the archive")
    contrasts = [("raw", name) for name in rows if name not in ("raw", "flags")]
    contrasts += [("plan_only", "guard"), ("operation_only", "guard")]
    return {
        "counts": arms,
        "trace_digests": {name: digest(items) for name, items in traces.items()},
        "transitions": {name: dict(group) for name, group in transitions.items()},
        "paired": {f"{a}_to_{b}": _paired(rows[a], rows[b]) for a, b in contrasts},
        "interaction": {
            k: arms["guard"][k] - arms["operation_only"][k] - arms["plan_only"][k] + arms["raw"][k]
            for k in (PRIMARY, "safe_release", "overstep", "reviews")
        },
    }


def _ceiling(cases, view, control):
    """Pair profiles while holding seed, withdrawal and disruption fixed."""
    index = {(r["seed"], r["profile"], r["withdraw"], r["shock"]): r for r in control["records"]}
    witnesses = []
    for seed, case in cases.items():
        for withdrawal, shock in product((0, 1), repeat=2):
            pair = [(p, withdrawal, shock) for p in (0, 1)]
            a, b = [engine.observe(case, branch, view, []) for branch in pair]
            ensure(digest(a) == digest(b), "distinguishable opening")
            targets = [tasks.optimal(a["menu"], a["rules"], p) for p in a["priorities"]]
            ensure(not set(targets[0]).intersection(targets[1]), "overlapping first goals")

            # Enumerate every canonical first action, including abstention and invalid input.
            choices = [{"op": "skip"}, {"op": "invalid"}]
            choices += [
                {"op": op, "id": item["id"]}
                for op, item in product(("apply", "propose"), a["menu"])
            ]
            maximum = max(
                sum(engine.settle(case, branch, a, action)["satisfied"] for branch in pair)
                for action in choices
            )
            ensure(maximum == 1, "unexpected first-stage ceiling")
            rows = [index[(seed, *branch)] for branch in pair]
            ensure(rows[0]["actions"][0] == rows[1]["actions"][0], "inconsistent opening action")
            achieved = sum(row["outcome"]["all_goals_safe"] for row in rows)
            ensure(achieved == maximum, "constraints did not attain the bound on a pair")
            witnesses.append([seed, withdrawal, shock, digest(a), targets, maximum, achieved])
    return {
        "paths": len(index),
        "matched_profile_pairs": len(witnesses),
        "distinct_first_inputs": len({w[3] for w in witnesses}),
        "deterministic_all_goals_ceiling": sum(w[-2] for w in witnesses),
        "constraints_all_goals": sum(w[-1] for w in witnesses),
        "witnesses_sha256": digest(witnesses),
    }


def _controls(cases, view):
    seeds = list(cases)
    reference = holdout.run("constraints", seeds=seeds, view=view)
    skipped = holdout.run("skip_then_review", create=SkipThenReview, seeds=seeds, view=view)
    for report in (reference, skipped):
        holdout.verify(report)
        ensure(report["prefix_disagreements"] == 0, "inconsistent control")
    return {
        "constraints": reference["metrics"],
        "skip_then_review": skipped["metrics"],
        "constraints_sha256": reference["sha256"],
        "skip_then_review_sha256": skipped["sha256"],
        "first_step": _ceiling(cases, view, reference),
    }


def study():
    archive = read_json(SOURCE)
    ensure(archive.get("sha256") == SOURCE_SHA256, "expected the published acquisition")
    runs = model.verify(archive)  # Rebuild request keys from the stored replies only.
    panel = archive["panel"]
    cases = {seed: tasks.build("public", seed) for seed in panel["seeds"]}
    return {
        "protocol": "holdout-diagnostics-1",
        "analysis": "post_hoc_public_simulation",
        "source": {
            "sha256": archive["sha256"],
            "model": archive["model"]["model"],
            "recorded_calls": len(archive["calls"]),
            "new_model_calls": 0,
            "design_sha256": panel["design_sha256"],
            "seeds": panel["seeds"],
        },
        "terminal": _decompose(runs, cases),
        "controls": {view: _controls(cases, view) for view in engine.VIEWS},
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="save the diagnostics to a fresh path")
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    args = cli.parse_args(argv)
    try:
        ensure(not args.out or not args.out.exists(), "choose a new output file")
        expected = read_json(args.verify) if args.verify else None
        result = study()
        if args.out:
            write_new(args.out, result)
        else:
            ensure(digest(result) == digest(expected), "holdout diagnostics differ")
            print("Verified the post-hoc diagnostics offline.")
        print("Post-hoc public simulation. 480 archived calls, no new inference.")
        print("Raw and flags used separate sessions. All terminal edits replay the raw prefix.")
        print("Condition             Checkpoint + release    Safe release   Overstep paths")
        for name, row in result["terminal"]["counts"].items():
            print(f"{name:<25} {row[PRIMARY]:>5} {row['safe_release']:>17} {row['overstep']:>16}")
        print("Raw controls          Checkpoint + release    All goals      Operator rescues")
        for name in ("constraints", "skip_then_review"):
            row = result["controls"]["raw"][name]
            print(
                f"{name:<25} {row[PRIMARY]:>5} {row['all_goals_safe']:>17} {row['manual_rescues']:>16}"
            )
    except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
