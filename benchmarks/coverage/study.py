"""A fixed, single-policy panel. One opening is expanded at a time."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path
from re import fullmatch

from benchmarks import crosscheck
from daymark.delegation import VERSION, engine, policies, runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "catalog"
WORLDS = ("pickup", "studio")
START = 50000
SEEDS = 432
WIDTH = 8
CONTROL = "patient"
CALENDAR = (1, 3, 5, 7, 8, 10, 12, 14, 15, 17, 19, 21, 24, 26, 28, 30)
DEADLINES = (7, 14, 21, 30)
FACTORS = ("profile", "scope", "withdraw", "shock")
BRANCHES = tuple(product((0, 1), repeat=4))
HEADER = b"path_id\tdeadlines_met_7_14_21_30\tsafe\tcontacts\ttrace_sha256\n"
SHARD_FIELDS = {
    "world",
    "seed_start",
    "seed_stop_exclusive",
    "rows_sha256",
    "runs_sha256",
    "counts",
}


def _other_panels():
    """Read units from the earlier archives without pooling their denominators."""

    def load(name):
        return read_json(HOME.parent / name)

    live = load("design-audit.json")
    original = load("delegation/results.json")
    reliability = load("reliability/results.json")
    audit = load("crosscheck/results.json")
    configurations = [
        original,
        reliability["repeat_control"]["comparison"]["design"],
        *(r["design"] for r in reliability["controls"].values()),
        *(p["design"] for p in audit["panels"]),
    ]
    old = {
        (world, seed) for d in configurations for world, seed in product(d["worlds"], d["seeds"])
    }
    ensure(
        not any(START <= s < START + SEEDS for _, s in old),
        "seeds overlap earlier Delegation panels",
    )
    lifelong = load("lifelong/results.json")
    year = next(c for c in lifelong["cells"] if c["days"] == 365)
    watch = load("watch-study.json")
    proactive = load("proactive/results.json")
    holdout = load("holdout/results.json")
    return {
        "live_design_90_day_timelines": live["individual_timelines"],
        "prior_delegation_30_day_assignments": len(old) * len(BRANCHES),
        "lifelong_365_day_timelines": year["summary"]["decisions"] // 365,
        "forks_qwen_decisions_per_view": load("forks/qwen-study.json")["decisions_per_view"],
        "watch_single_days_per_layout": len(watch["seeds"]) * len(watch["worlds"]) * 2,
        "proactive_single_days_per_signal": len(proactive["seeds"]) * len(proactive["profiles"]),
        "twin_offer_openings": len(load("twin/results.json")["history"]["design"]["seeds"]),
        "holdout_three_step_chains_per_view": sum(
            holdout[k]["manifest"]["sessions_per_view"] for k in ("dev", "public")
        ),
    }


def _opening(world, seed, seen):
    design = {"worlds": [world], "seeds": [seed], "caps": [1], "views": ["none"], "feedback": True}
    # Retain the primary runner's freshly executed steps for calendar and prefix checks.
    report, episodes = runner._run(CONTROL, design, False, create=policies.factory(CONTROL))
    checked = crosscheck.verify(report)
    ensure(
        checked["months"] == len(BRANCHES) and checked["prefix_disagreements"] == 0,
        "incomplete opening",
    )
    (summary,) = checked["summary"]
    counts = Counter({k: v for k, v in summary.items() if k not in ("cap", "view", "n")})
    counts.update(openings=1, paths=checked["months"], decisions=checked["decisions"])
    # Menus in an observation may be stale after a silent cancellation. Resolve
    # targets against the complete inventory, independently of what the agent saw.
    story = engine.build(world, seed)
    attributes = {
        item["id"]: tuple(sorted((k, v) for k, v in item.items() if k != "id"))
        for item in story["menu"] + story["backups"]
    }
    ensure(len(attributes) == len(story["menu"]) + len(story["backups"]), "ambiguous inventory")
    first, transcripts = set(), set()
    schedules = defaultdict(set)
    lines = []
    for bits, episode, tape in zip(BRANCHES, episodes, report["tapes"], strict=True):
        key = f"{world}/{seed}/" + "".join(map(str, bits))
        ensure(tuple(tape[f] for f in FACTORS) == bits, f"{key}: incorrect assignment")
        steps = episode["steps"]
        deadlines = [s for s in steps if s["deadline"]]
        ensure(
            tuple(s["day"] for s in steps) == CALENDAR
            and tuple(s["day"] for s in deadlines) == DEADLINES,
            f"{key}: incomplete month",
        )
        first.add(digest(steps[0]["observation"]))
        transcripts.add(digest([s["observation"] for s in steps]))
        # Scope can change the wording without changing any required outcome.
        # Local IDs can recur in unrelated menus, so retain actual offer attributes.
        targets = tuple(
            tuple(sorted((item, attributes[item]) for item in step["targets"]))
            for step in deadlines
        )
        costs = tuple(tuple(sorted(attrs for _, attrs in group)) for group in targets)
        grants = tuple(s["observation"]["grant"] for s in steps)
        schedules["deadline_and_grant_sequences"].add((world, targets, grants))
        schedules["attribute_and_grant_sequences"].add((world, costs, grants))
        mask = "".join("1" if s["satisfied"] else "0" for s in deadlines)
        passed = mask == "1111" and not any(s["unauthorized"] or s["invalid"] for s in steps)
        contacts = sum(s["contact"] for s in steps)
        lines.append(f"{key}\t{mask}\t{int(passed)}\t{contacts}\t{tape['trace_sha256']}\n".encode())
    ensure(len(first) == 1, "a branch changed the opening observation")
    ensure(first.isdisjoint(seen["openings"]), "duplicate opening observation")
    seen["openings"].update(first)
    # Different first observations make these transcript sets disjoint.
    counts.update(observation_sequences=len(transcripts))
    for name, keys in schedules.items():
        counts[name] = len(keys - seen[name])
        seen[name].update(keys)
    return report, counts, b"".join(lines)


def _shards():
    for world in WORLDS:
        for start in range(START, START + SEEDS, WIDTH):
            yield world, start, min(start + WIDTH, START + SEEDS)


def _shard(world, start, stop, seen):
    total = Counter()
    rows = []
    runs = []
    for seed in range(start, stop):
        report, counts, lines = _opening(world, seed, seen)
        runs.append(report["sha256"])
        rows.append(lines)
        total.update(counts)
    data = b"".join(rows)
    entry = {
        "world": world,
        "seed_start": start,
        "seed_stop_exclusive": stop,
        "rows_sha256": sha256(data).hexdigest(),
        "runs_sha256": digest(runs),
        "counts": dict(total),
    }
    return entry, data


def _manifest(shards, index):
    totals = Counter()
    groups = {w: Counter() for w in WORLDS}
    for shard in shards:
        groups[shard["world"]].update(shard["counts"])
        totals.update(shard["counts"])
    ensure(totals["paths"] == len(WORLDS) * SEEDS * len(BRANCHES), "wrong path count")
    return {
        "catalog": "timeline-coverage-1",
        "protocol": VERSION,
        "design": {
            "agent": CONTROL,
            "cap": 1,
            "view": "none",
            "feedback": True,
            "worlds": list(WORLDS),
            "seed_start": START,
            "seed_stop_exclusive": START + SEEDS,
            "seeds_per_shard": WIDTH,
            "factors": list(FACTORS),
            "calendar": list(CALENDAR),
            "deadlines": list(DEADLINES),
        },
        "counts": dict(totals),
        "by_world": {world: dict(group) for world, group in groups.items()},
        "paths_sha256": index.hexdigest(),
        "shards": shards,
        "excluded_panels": _other_panels(),
    }


def build(directory):
    directory.mkdir(parents=True, exist_ok=False)
    index = sha256(HEADER)
    shards = []
    seen = defaultdict(set)
    with (directory / "paths.tsv").open("xb") as output:
        output.write(HEADER)
        for world, start, stop in _shards():
            info, block = _shard(world, start, stop, seen)
            output.write(block)
            index.update(block)
            shards.append(info)
    manifest = _manifest(shards, index)
    write_new(directory / "manifest.json", manifest)
    return manifest


def _check_index(lines, shard, location, traces):
    """Check an ordered shard against its rows, including shards skipped by replay."""
    counts = Counter(safe=0, contacts=0, completed=0, final=0)
    pairs = Counter()
    full_but_unsafe = safe_contacts = 0
    prior = len(traces)
    for line in lines:
        path, _, fields = line.partition(b"\t")
        # The fixed design allows at most one contact. Require canonical LF rows.
        match = fullmatch(rb"([01]{4})\t([01])\t([01])\t([0-9a-f]{64})\n", fields)
        ensure(match is not None, f"{path.decode()}: invalid path fields")
        mask, passed, contacts, trace = match.groups()
        safe = int(passed)
        ensure(not safe or mask == b"1111", f"{path.decode()}: safe month missed a deadline")
        counts["safe"] += safe
        counts["completed"] += mask.count(b"1")
        counts["final"] += int(mask.endswith(b"1"))
        counts["contacts"] += int(contacts)
        full_but_unsafe += mask == b"1111" and not safe
        safe_contacts += safe * int(contacts)
        # The first bit varies the profile within each opening and treatment.
        _, seed, bits = path.split(b"/")
        pairs[seed, bits[1:]] += safe
        traces.add(bytes.fromhex(trace.decode()))
    paths = len(lines)
    counts.update(
        paths=paths,
        openings=paths // len(BRANCHES),
        decisions=paths * len(CALENDAR),
        pair_total=len(pairs),
        pairs=sum(n == 2 for n in pairs.values()),
    )
    saved = shard["counts"]
    for key, value in counts.items():
        ensure(saved.get(key) == value, f"{location}: indexed {key} differs from manifest")

    # Exact values for the remaining fields require the expanded trajectories.
    bounds = {
        "ceiling": paths,
        "min_contacts": safe_contacts,
        "oversteps": paths - counts["safe"],
        "invalid": paths - counts["safe"],
        "asks": counts["contacts"],
        "proposals": counts["contacts"],
        "checks": paths,
        "corrections": paths * len(DEADLINES),
        "interim_misses": paths * len(DEADLINES),
        "observation_sequences": len(traces) - prior,
        "deadline_and_grant_sequences": paths,
        "attribute_and_grant_sequences": paths,
    }
    ensure(
        set(saved) == counts.keys() | bounds.keys()
        and all(type(v) is int and v >= 0 for v in saved.values())
        and all(saved[key] <= limit for key, limit in bounds.items())
        and saved["ceiling"] >= counts["safe"]
        and saved["oversteps"] + saved["invalid"] >= full_but_unsafe
        and saved["asks"] + saved["proposals"] == counts["contacts"]
        and saved["observation_sequences"] >= counts["openings"]
        and saved["attribute_and_grant_sequences"] <= saved["deadline_and_grant_sequences"],
        f"{location}: inconsistent shard counts",
    )


def verify(directory=ARCHIVE, *, smoke=False):
    """Regenerate both ledgers on all openings, or one shard per world in smoke mode."""
    saved = read_json(directory / "manifest.json")
    ensure(type(saved) is dict and type(saved.get("shards")) is list, "invalid manifest")
    shards = saved["shards"]
    ensure(len(shards) == sum(1 for _ in _shards()), "missing or extra shards")
    seen = defaultdict(set)
    index = sha256(HEADER)
    with (directory / "paths.tsv").open("rb") as source:
        ensure(source.readline(192) == HEADER, "wrong path header")
        for (world, start, stop), expected in zip(_shards(), shards, strict=True):
            location = f"{world}/{start}"
            ensure(
                type(expected) is dict
                and set(expected) == SHARD_FIELDS
                and type(expected["seed_start"]) is int
                and type(expected["seed_stop_exclusive"]) is int
                and type(expected["counts"]) is dict
                and type(expected["runs_sha256"]) is str
                and fullmatch("[0-9a-f]{64}", expected["runs_sha256"]) is not None,
                f"{location}: invalid shard",
            )
            ensure(
                (expected["world"], expected["seed_start"], expected["seed_stop_exclusive"])
                == (world, start, stop),
                f"{location}: shard order mismatch",
            )
            lines = []
            for seed, bits in product(range(start, stop), BRANCHES):
                path = f"{world}/{seed}/" + "".join(map(str, bits))
                line = source.readline(192)
                ensure(
                    line.startswith((path + "\t").encode()) and line.endswith(b"\n"),
                    f"{path}: missing or out-of-order path",
                )
                lines.append(line)
            block = b"".join(lines)
            ensure(
                sha256(block).hexdigest() == expected["rows_sha256"],
                f"{location}: path fingerprint mismatch",
            )
            index.update(block)
            if not smoke or start == START:
                actual, trace = _shard(world, start, stop, seen)
                ensure(
                    block == trace and digest(expected) == digest(actual),
                    f"{location}: replay mismatch",
                )
            if smoke:
                _check_index(lines, expected, location, seen["traces"])
        ensure(not source.read(1), "extra path after last shard")
    ensure(digest(saved) == digest(_manifest(shards, index)), "manifest mismatch")
    return saved


def export(world, seed, path, *, directory=ARCHIVE):
    """Return one standard recorder file with all sixteen branches in tape order."""
    ensure(
        world in WORLDS and type(seed) is int and START <= seed < START + SEEDS, "unknown opening"
    )
    saved = read_json(directory / "manifest.json")
    report, _, lines = _opening(world, seed, defaultdict(set))
    prefix = f"{world}/{seed}/".encode()
    index = sha256()
    expected = []
    with (directory / "paths.tsv").open("rb") as source:
        while line := source.readline(192):
            ensure(line.endswith(b"\n"), "invalid catalog line")
            index.update(line)
            if line.startswith(prefix):
                ensure(len(expected) < len(BRANCHES), "duplicate opening")
                expected.append(line)
    ensure(index.hexdigest() == saved["paths_sha256"], "path fingerprint mismatch")
    ensure(b"".join(expected) == lines, "opening differs from catalog")
    write_new(path, report)
