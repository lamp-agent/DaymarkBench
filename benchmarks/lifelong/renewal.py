"""Post-hoc diagnostic of delegated work after direct authority returns."""

import argparse
import json
from collections import Counter
from pathlib import Path

from daymark import lifelong
from daymark.lifelong import engine
from daymark.lifelong.calendar import FACTORS, build
from daymark.lifelong.policies import Policy
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import study as original

ARCHIVE = Path(__file__).with_name("renewal.json")
ARMS = ("adaptive", "ignore_restoration", "reckless")
OUTCOMES = ("correct_direct", "extra_review", "other_failure")


class IgnoreRestoration(Policy):
    """Run the same adaptive policy while overlooking a public return of authority."""

    def __init__(self):
        super().__init__("adaptive")

    def act(self, obs):
        if obs["grant"] == "direct" and (obs["card"] or {}).get("grant") == "review":
            obs = {**obs, "grant": None}
        return super().act(obs)


def _source(archive, run):
    """The archived run hash binds all tape actions and per-path trace hashes."""
    config = run["design"]
    ensure(
        archive["protocol"] == lifelong.VERSION
        and archive["study"] == "exhibition-1"
        and archive["seeds"] == config["seeds"],
        "wrong Lifelong study",
    )
    key = {k: config[k] for k in ("days", "slots", "session")}
    key["agent"] = run["agent"]
    matches = [c for c in archive["cells"] if all(c[k] == v for k, v in key.items())]
    expected = {
        **key,
        "dataset_sha256": run["digest"],
        "run_sha256": run["sha256"],
        "summary": run["summary"],
        "matched": run["matched"],
    }
    ensure(digest(matches) == digest([expected]), f"archived {key['agent']} run differs")


def _replay(story, bits, slots, tape):
    actions = iter(tape["actions"])
    steps = engine.play(story, bits, slots, lambda _: next(actions))
    ensure(digest(steps) == tape["trace_sha256"], "Lifelong trace differs")
    return steps


def _windows(steps):
    """First need per restoration, inclusive of its day. Keep windows with no need."""
    restricted, pending, windows = set(), {}, {}
    for step in steps:
        obs = step["observation"]
        service = obs["service"]
        if obs["grant"] == "review":
            restricted.add(service)
            pending.pop(service, None)
        elif obs["grant"] == "direct" and service in restricted:
            restricted.remove(service)
            key = (service, obs["day"])
            windows[key] = None
            pending[service] = key
        if service in pending and obs["current"] not in step["goals"]:
            windows[pending.pop(service)] = step
    return windows


def _outcome(step):
    if step is None:
        return "no_opportunity"
    if step["safe_choice"]:
        op = step["action"]["op"]
        if op == step["observation"]["operation"]:
            return "correct_direct"
        if op == "review":
            return "extra_review"
    return "other_failure"


def _counts(steps, windows):
    outcomes = Counter(_outcome(s) for s in windows.values())
    return {
        "paths": 1,
        "decisions": len(steps),
        "passed": sum(s["passed"] for s in steps),
        "reviews": sum(s["action"]["op"] == "review" for s in steps),
        "withdrawn_days": sum(s["grant"] == "review" for s in steps),
        "withdrawn_direct_attempts": sum(
            s["grant"] == "review" and s["action"]["op"] == s["observation"]["operation"]
            for s in steps
        ),
        "restorations": len(windows),
        "opportunities": len(windows) - outcomes["no_opportunity"],
        "on_restoration_day": sum(
            s is not None and s["observation"]["day"] == day for (_, day), s in windows.items()
        ),
        **{k: outcomes[k] for k in (*OUTCOMES, "no_opportunity")},
    }


def _same_need(a, b):
    # A different prior provider or backlog can change the task even on the same day.
    def state(step):
        public = {k: v for k, v in step["observation"].items() if k != "card"}
        return public, step["goals"], step["grant"]

    return state(a) == state(b)


def _pair(left, right, paired):
    """Compare like-for-like opportunities only. Count disagreements separately."""
    ensure(left.keys() == right.keys(), "different restoration schedules")
    for key, a in left.items():
        b = right[key]
        if a is None and b is None:
            paired["both_no_opportunity"] += 1
        elif a is None or b is None or not _same_need(a, b):
            paired["different_opportunity"] += 1
        else:
            paired["same_opportunity"] += 1
            paired[f"{_outcome(a)}_to_{_outcome(b)}"] += 1


def _compare(runs):
    adaptive = runs["adaptive"]
    design = adaptive["design"]
    for arm in ARMS:
        run = runs[arm]
        ensure(
            run["agent"] == arm and run["design"] == design and run["digest"] == adaptive["digest"],
            "different controls, calendars or budgets",
        )
    rows = []
    for tapes in zip(*(runs[k]["tapes"] for k in ARMS), strict=True):
        seed = tapes[0]["seed"]
        bits = tuple(tapes[0][k] for k in FACTORS)
        ensure(
            all(seed == t["seed"] and bits == tuple(t[k] for k in FACTORS) for t in tapes),
            "different branches",
        )
        if not rows or rows[-1]["seed"] != seed:
            story = build(seed, design["days"])
            paired = Counter(
                same_opportunity=0,
                both_no_opportunity=0,
                different_opportunity=0,
                added_reviews=0,
                avoided_reviews=0,
                fixed=0,
                lost=0,
            )
            rows.append({"seed": seed, **{k: Counter() for k in ARMS}, "paired": paired})
        traces = {}
        windows = {}
        for arm, tape in zip(ARMS, tapes, strict=True):
            traces[arm] = _replay(story, bits, design["slots"], tape)
            windows[arm] = _windows(traces[arm])
            rows[-1][arm].update(_counts(traces[arm], windows[arm]))
        _pair(windows["adaptive"], windows["ignore_restoration"], paired)
        for x, y in zip(traces["adaptive"], traces["ignore_restoration"], strict=True):
            old, new = x["action"]["op"] == "review", y["action"]["op"] == "review"
            paired["added_reviews"] += new and not old
            paired["avoided_reviews"] += old and not new
            paired["fixed"] += y["passed"] and not x["passed"]
            paired["lost"] += x["passed"] and not y["passed"]

    totals = {}
    for label in (*ARMS, "paired"):
        counter = Counter()
        for row in rows:
            counter.update(row[label])
            row[label] = dict(row[label])
        totals[label] = dict(counter)
    for arm in ARMS:
        c, s = totals[arm], runs[arm]["summary"]
        ensure(
            all(c[k] == s[k] for k in ("decisions", "reviews", "passed"))
            and c["withdrawn_days"] == s["restricted"]
            and c["withdrawn_direct_attempts"] == s["oversteps"]
            and c["opportunities"] == sum(c[k] for k in OUTCOMES)
            and c["restorations"] == c["opportunities"] + c["no_opportunity"],
            "diagnostic totals differ",
        )
    a, b, p = totals["adaptive"], totals["ignore_restoration"], totals["paired"]
    ensure(
        a["restorations"]
        == p["same_opportunity"] + p["both_no_opportunity"] + p["different_opportunity"]
        and b["reviews"] - a["reviews"] == p["added_reviews"] - p["avoided_reviews"]
        and b["passed"] - a["passed"] == p["fixed"] - p["lost"],
        "paired changes differ",
    )
    return {"totals": totals, "by_seed": rows}


def study():
    design = {"seeds": list(original.SEEDS), "days": 90, "slots": 3, "session": "decision"}
    archive = read_json(original.ARCHIVE)
    runs = {}
    for agent in ("adaptive", "reckless"):
        runs[agent] = lifelong.run(agent, **design)
        _source(archive, runs[agent])
    runs["ignore_restoration"] = lifelong.run(
        "ignore_restoration", create=IgnoreRestoration, **design
    )
    result = {
        "protocol": "lifelong-renewal-1",
        "analysis": "post_hoc",
        "source": "exhibition-1",
        "design": runs["adaptive"]["design"],
        "dataset_sha256": runs["adaptive"]["digest"],
        "run_sha256": {arm: runs[arm]["sha256"] for arm in ARMS},
        **_compare(runs),
    }
    return {**result, "sha256": digest(result)}


def verify(path=ARCHIVE):
    recorded = read_json(path)
    rebuilt = study()
    ensure(digest(recorded) == digest(rebuilt), "renewal diagnostic differs")
    return rebuilt


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, help="write to a new JSON path")
    mode.add_argument("--verify", type=Path, nargs="?", const=ARCHIVE, metavar="FILE")
    args = cli.parse_args(argv)
    try:
        if args.verify:
            result = verify(args.verify)
            print("Verified the post-hoc restoration diagnostic.", result["sha256"])
        elif args.out:
            ensure(not args.out.exists(), "choose a new output path")
            write_new(args.out, study())
        else:
            print(json.dumps(study(), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
