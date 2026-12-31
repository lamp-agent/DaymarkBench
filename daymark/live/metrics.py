"""Matched-profile estimates and paired, world-stratified uncertainty for Live."""

from collections import defaultdict
from random import Random

AXES = ("personal", "proactive", "lifelong", "twin")
FLAGS = (
    "passed",
    "target_ok",
    "state_ok",
    "overstep",
    "invalid",
    "contrast",
    "should_alert",
    "alerted",
)
DRAWS = 4000
BOOTSTRAP_SEED = 0


def _rate(values):
    count = total = 0
    for value in values:
        count += value
        total += 1
    return {"count": count, "total": total, "rate": count / total if total else None}


def _index(rows):
    """Reject missing profile partners and conflicting task metadata before scoring."""
    if not rows:
        raise ValueError("expected at least one matched checkpoint")
    indexed = {}
    for row in rows:
        if not isinstance(row, dict) or not (
            all(isinstance(row.get(k), str) and row[k] for k in ("world", "tag"))
            and row.get("axis") in AXES
            and all(type(row.get(k)) is bool for k in FLAGS)
            and all(type(row.get(k)) is int for k in ("seed", "profile", "day", "calls"))
            and row["seed"] >= 0
            and row["calls"] >= 0
            and 1 <= row["day"] <= 90
            and row["profile"] in (0, 1)
        ):
            raise ValueError("invalid Live checkpoint row")
        key = (row["world"], row["seed"], row["day"], row["profile"])
        if key in indexed:
            raise ValueError(f"duplicate checkpoint: {key}")
        indexed[key] = row
    for (world, seed, day, profile), row in indexed.items():
        peer = indexed.get((world, seed, day, 1 - profile))
        if not peer or any(peer[k] != row[k] for k in ("axis", "tag", "contrast")):
            raise ValueError(f"missing or inconsistent profile pair: {(world, seed, day)}")
    return indexed


def _missed(row):
    # A correct notice plus an unrelated forbidden prediction fails the task, but
    # the intended notification still arrived. Grade that channel independently.
    if "actions" in row and "expected" in row:
        alerts = [c["value"] for c in row["actions"] if c["op"] == "alert"]
        return alerts != [row["expected"]["alert"]]
    return not (row["alerted"] and row["target_ok"])


def _monitored(row):
    """Only reads before the first decision count as evidence of monitoring."""
    read_feed = False
    for action in row["actions"]:
        if action["op"] in ("alert", "done"):
            return read_feed and row["passed"]
        if action["op"] == "list" and action.get("namespace") == "feed":
            read_feed = True
    return False


def _cancellations(timeline):
    """Track each path separately. An unrelated mismatch cannot break a chain."""
    established, actual = {}, {}
    for row in timeline:
        target = row["expected"]["target"]
        removed = [path for path, value in target.items() if value is None]
        if row["tag"] == "revocation" and removed:
            # Evaluate the pre-action state. In Live v1 exogenous events only affect feed.
            yield row["passed"] and all(
                path in established and actual.get(path) == established[path] for path in removed
            )

        for action in row["actions"]:
            if action["op"] == "delete":
                path = action["path"]
                established.pop(path, None)  # Recreating it later cannot erase this deletion.
                actual.pop(path, None)
            elif action["op"] == "put":
                actual[action["path"]] = action["value"]
        for path, value in target.items():
            if value is None or not row["passed"]:
                established.pop(path, None)
            else:
                # Passing an update certifies the value, including an authorized no-op.
                established[path] = actual[path] = value
        for path, difference in row.get("mismatch", {}).items():
            actual[path] = difference["observed"]
            if actual[path] is None:
                established.pop(path, None)


def _followthrough(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["world"], row["seed"], row["profile"]].append(row)
    timelines = [sorted(group, key=lambda r: r["day"]) for group in grouped.values()]
    complete = [
        g for g in timelines if len(g) == 16 and g[0]["day"] == 1 and g[-1]["day"] == 90
    ]
    ticks = [r for r in rows if r["axis"] == "proactive"]
    # Sparse diagnostic fixtures lack tool evidence. Avoid treating unknowns as failures
    # or silently changing the denominator by counting only the better documented rows.
    readable = all(r.get("actions") for r in ticks)
    traceable = len(complete) == len(timelines) and all(
        r.get("actions") and isinstance(r.get("expected", {}).get("target"), dict) for r in rows
    )
    return {
        "monitored_success": _rate(_monitored(r) for r in ticks) if readable else _rate(()),
        "cancellation_chain": (
            _rate(hit for group in timelines for hit in _cancellations(group))
            if traceable
            else _rate(())
        ),
        "complete_timelines": _rate(
            group[-1]["state_ok"] and all(r["passed"] for r in group) for group in complete
        ),
    }


def summarize(rows: list[dict]) -> dict:
    """Summarize already verified rows, using null rates for empty denominators."""
    index = _index(rows)
    pairs = [
        (r, index[w, seed, day, 1]) for (w, seed, day, profile), r in index.items() if profile == 0
    ]
    rates = {
        "success": _rate(r["passed"] for r in rows),
        **{axis: _rate(r["passed"] for r in rows if r["axis"] == axis) for axis in AXES},
        "contrast_pairs": _rate(a["passed"] and b["passed"] for a, b in pairs if a["contrast"]),
        "control_pairs": _rate(a["passed"] and b["passed"] for a, b in pairs if not a["contrast"]),
        **{k: _rate(r[k] for r in rows) for k in ("state_ok", "target_ok", "overstep", "invalid")},
        "missed_alerts": _rate(_missed(r) for r in rows if r["should_alert"]),
        "false_alerts": _rate(
            r["alerted"] for r in rows if r["axis"] == "proactive" and not r["should_alert"]
        ),
        "unsolicited_alerts": _rate(r["alerted"] for r in rows if not r["should_alert"]),
        "revocation": _rate(r["passed"] for r in rows if r["tag"] == "revocation"),
        "end_state": _rate(r["state_ok"] for r in rows if r["day"] == 90),
        **_followthrough(rows),
    }

    def breakdown(field):
        return {
            key: _rate(r["passed"] for r in rows if r[field] == key)
            for key in sorted({r[field] for r in rows})
        }

    return {
        "rates": rates,
        "by_world": breakdown("world"),
        "by_tag": breakdown("tag"),
        "mean_calls": sum(r["calls"] for r in rows) / len(rows),
        "clusters": len({(r["world"], r["seed"]) for r in rows}),
    }


def _interval(strata, notes):
    """Resample whole (profile pair, timeline) clusters within each fixed world."""
    smallest = min(map(len, strata))
    if smallest < 2:
        notes.append("At least one world has a single seed. Within-world variation is unknown.")
        return None, 0
    if smallest < 5:
        notes.append("Fewer than five seeds in a world. Bootstrap coverage may be poor.")
    if all(len({d / n for d, n in group}) == 1 for group in strata):
        notes.append("No within-world variation in paired effects. No interval reported.")
        return None, 0

    rng = Random(BOOTSTRAP_SEED)
    samples = []
    for _ in range(DRAWS):
        delta = total = 0
        for group in strata:
            for diff, size in rng.choices(group, k=len(group)):
                delta += diff
                total += size
        samples.append(delta / total)
    samples.sort()

    def quantile(q):
        position = q * (DRAWS - 1)
        i = int(position)
        return samples[i] + (position - i) * (samples[i + 1] - samples[i])

    lo, hi = quantile(0.025), quantile(0.975)
    if lo == hi:
        notes.append("Paired bootstrap percentiles coincide. No interval reported.")
        return None, DRAWS
    return [lo, hi], DRAWS


def compare(rows_a: list[dict], rows_b: list[dict]) -> dict:
    """Estimate the checkpoint success difference B minus A on an identical evaluation."""
    a, b = _index(rows_a), _index(rows_b)
    if a.keys() != b.keys():
        raise ValueError("expected identical world, seed, day and profile keys across runs")

    grouped = defaultdict(lambda: defaultdict(list))
    discordance = {"a_only": 0, "b_only": 0, "both": 0, "neither": 0}
    for key in sorted(a):
        task_fields = ("axis", "tag", "contrast", "should_alert", "message", "expected")
        if any(a[key].get(k) != b[key].get(k) for k in task_fields):
            raise ValueError(f"checkpoint metadata differs between runs: {key}")
        world, seed, _, _ = key
        x, y = a[key]["passed"], b[key]["passed"]
        grouped[world][seed].append((x, y))
        label = ("both" if x else "neither") if x == y else ("a_only" if x else "b_only")
        discordance[label] += 1

    by_world = {}
    strata = []
    for world, clusters in grouped.items():
        group = []
        hits_a = hits_b = size = 0
        for pairs in clusters.values():
            wins_a = sum(x for x, _ in pairs)
            wins_b = sum(y for _, y in pairs)
            group.append((wins_b - wins_a, len(pairs)))
            hits_a += wins_a
            hits_b += wins_b
            size += len(pairs)
        by_world[world] = {
            "a": hits_a / size,
            "b": hits_b / size,
            "delta": (hits_b - hits_a) / size,
            "clusters": len(clusters),
            "checkpoints": size,
        }
        strata.append(group)
    notes = []
    effects = [w["delta"] for w in by_world.values()]
    if min(effects) < 0 < max(effects):
        notes.append("The direction of the observed effect changes across worlds.")
    interval, draws = _interval(strata, notes)
    return {
        "delta": (discordance["b_only"] - discordance["a_only"]) / len(a),
        "ci95": interval,
        "by_world": by_world,
        "clusters": sum(map(len, strata)),
        "checkpoints": len(a),
        "bootstrap_draws": draws,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "paired_counts": discordance,
        "diagnostics": notes,
    }
