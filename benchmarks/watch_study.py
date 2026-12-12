"""Recompute the public Watch controls and a review-aware polling policy, offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from daymark import watch
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

ARCHIVE = Path(__file__).with_name("watch-study.json")
SEEDS = tuple(range(50))
BUDGETS = (0, 4, 8, 12, 16, 24, 48, 96, 144)
POLICIES = (*watch.CONTROLS, "review")
# Hypothetical costs per check, per interruption and per ten-minute delay.
COSTS = {
    "free_polling": (0, 0.05, 0.05),
    "cheap_polling": (0.001, 0.05, 0.05),
    "moderate": (0.01, 0.05, 0.05),
    "costly_polling": (0.1, 0.05, 0.05),
    "very_costly_polling": (0.25, 0.05, 0.05),
    "time_sensitive": (0.01, 0.05, 0.25),
    "interrupt_averse": (0.01, 0.8, 0.05),
}


class Review:
    """Use the public review time, then redistribute unused checks after expiry."""

    def __init__(self):
        self.sent = set()
        self.plan = None

    def act(self, obs):
        brief, now = obs["brief"], obs["time"]
        left, reply = obs["budget_left"], obs["result"]
        if self.plan is None:
            self.plan = watch._schedule(brief, left, True)
        if reply and reply["op"] == "check":
            item = reply["record"]
            if item and left and now < item["review"] <= item["deadline"]:
                # Early review takes precedence over the old plan. When the
                # review is during quiet hours, check at the next legal tick.
                self.plan = [
                    t
                    for t in range(item["review"], item["deadline"] + 1)
                    if not watch._inside(t, brief["quiet"])
                ][:1]
                if self.plan:
                    return {"op": "wait", "until": self.plan[0]}
            if item or not self.plan:
                # Missing at review? Resume immediately instead of waiting
                # for an expiry that might never occur.
                resume = item["deadline"] + 1 if item else now + 1
                future = dict(brief, quiet=brief["quiet"] + [[0, max(now + 1, resume)]])
                self.plan = watch._schedule(future, left, True)
            if (
                item
                and item["id"] not in self.sent
                and now <= item["deadline"]
                and not watch._inside(now, brief["quiet"])
                and watch._matches(brief, item, reply["threshold"])
            ):
                self.sent.add(item["id"])
                return {"op": "notify", "id": item["id"]}
        if self.plan and now == self.plan[0]:
            self.plan.pop(0)
            return {"op": "check"}
        return {"op": "wait", "until": self.plan[0] if self.plan else brief["horizon"]}


class Totals:
    """Keep counts and an exact latency histogram. Do not retain event traces."""

    def __init__(self):
        self.counts = Counter()
        self.delays = Counter()

    def add(self, episode):
        measures = episode["metrics"]
        for field in (
            "episodes",
            "negative_episodes",
            "negative_episodes_alerted",
            "checks",
            "opportunities",
            "effective",
            "notifications",
            "false_alerts",
            "dnd_violations",
        ):
            self.counts[field] += measures[field]
        self.delays.update(
            o["delay_ticks"] for o in episode["opportunities"] if o["notified"] is not None
        )

    def summary(self):
        c = self.counts
        hits = c["effective"]
        delay = sum(t * count for t, count in self.delays.items())
        ensure(hits == sum(self.delays.values()), "delay denominator mismatch")
        ensure(hits + c["false_alerts"] == c["notifications"], "notice mismatch")
        p95 = None
        cumulative = 0
        for t, count in sorted(self.delays.items()):
            cumulative += count
            if cumulative * 100 >= 95 * hits:
                p95 = t
                break

        def ratio(n, d):
            return n / d if d else None

        return {
            **c,
            "missed": c["opportunities"] - hits,
            "recall": ratio(hits, c["opportunities"]),
            "precision": ratio(hits, c["notifications"]),
            "negative_alert_rate": ratio(c["negative_episodes_alerted"], c["negative_episodes"]),
            "checks_per_day": ratio(c["checks"], c["episodes"]),
            "notifications_per_day": ratio(c["notifications"], c["episodes"]),
            "delay_ticks": delay,
            "mean_delay_ticks": ratio(delay, hits),
            "p95_delay_ticks": p95,
        }


def payoff(row, check, interruption, delay):
    """Illustrative value per episode in units of one effective, immediate alert."""
    return (
        row["effective"]
        - row["false_alerts"]
        - row["dnd_violations"]
        - check * row["checks"]
        - interruption * row["notifications"]
        - delay * row["delay_ticks"]
    ) / row["episodes"]


def sensitivity(rows):
    """Report an in-sample maximum over tested budgets and policies only."""
    winners = {}
    for name, costs in COSTS.items():
        # Stable ties favor fewer checks, fewer notices, then the lower cap.
        best = max(
            rows,
            key=lambda x: (
                payoff(x["all"], *costs),
                -x["all"]["checks"],
                -x["all"]["notifications"],
                -x["cap"],
            ),
        )
        winners[name] = {
            "cap": best["cap"],
            "policy": best["policy"],
            "value_per_day": round(payoff(best["all"], *costs), 8),
        }
    return winners


def measure(layout, cap, policy, seeds):
    totals = {world: Totals() for world in (*watch.WORLDS, "all")}
    fixtures, traces = [], []
    hits = set()
    for seed in seeds:
        # Retain only digests and hit keys across seeds, never a full trace archive.
        trial = watch.run(
            list(watch.WORLDS),
            [seed],
            "custom" if policy == "review" else policy,
            cap,
            create=Review if policy == "review" else None,
            layout=layout,
        )
        fixtures.append(trial["digest"])
        traces.append(trial["trace_digest"])
        for episode in trial["episodes"]:
            totals[episode["world"]].add(episode)
            totals["all"].add(episode)
            hits.update(
                (episode["world"], seed, episode["profile"], event["id"])
                for event in episode["opportunities"]
                if event["notified"] is not None
            )
    row = {
        "policy": policy,
        "cap": cap,
        "traces_sha256": digest(traces),
        **{world: values.summary() for world, values in totals.items()},
    }
    ensure(len(hits) == row["all"]["effective"], "non-unique hit keys")
    return digest(fixtures), row, hits


def study(seeds=SEEDS, budgets=BUDGETS):
    layouts = {}
    for layout in watch.LAYOUTS:
        rows = []
        comparisons = []
        fixtures = None
        for cap in budgets:
            hits = {}
            for policy in POLICIES:
                identity, row, hits[policy] = measure(layout, cap, policy, seeds)
                ensure(fixtures in (None, identity), "unmatched policy fixtures")
                fixtures = identity
                rows.append(row)
            old, new = hits["adaptive"], hits["review"]
            comparisons.append(
                {
                    "cap": cap,
                    "both": len(old & new),
                    "only_adaptive": len(old - new),
                    "only_review": len(new - old),
                    "neither": rows[-1]["all"]["opportunities"] - len(old | new),
                }
            )
        layouts[layout] = {
            "fixtures_sha256": fixtures,
            "rows": rows,
            "paired_hits": comparisons,
            "sensitivity": sensitivity(rows),
        }
    return {
        "version": watch.VERSION,
        "worlds": list(watch.WORLDS),
        "seeds": list(seeds),
        "budgets": list(budgets),
        "policies": list(POLICIES),
        "costs": {k: {"check": c, "interruption": i, "delay": d} for k, (c, i, d) in COSTS.items()},
        "layouts": layouts,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true", help="recompute the checked-in archive")
    group.add_argument("--out", type=Path, help="write a fresh archive to an unused path")
    args = parser.parse_args(argv)
    if args.out and args.out.exists():
        parser.error(f"output exists: {args.out}")
    result = study()
    if args.verify:
        ensure(digest(result) == digest(read_json(ARCHIVE)), "Watch study differs from archive")
        print("Verified policies, trial digests, metrics and sensitivity results.")
    else:
        write_new(args.out, result)
    for name, layout in result["layouts"].items():
        print(name, json.dumps(layout["sensitivity"], sort_keys=True))


if __name__ == "__main__":
    main()
