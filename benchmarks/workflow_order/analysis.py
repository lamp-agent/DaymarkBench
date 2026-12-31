"""Within-workflow matched contrasts on verified candidate-order archives.

A history consists of simulator observations and submitted actions. Include the
decision that first separates the submitted actions, then stop comparing inputs.
A guard can conceal a different proposal. The subsequent model context then
need not agree even though the simulator still presents identical observations.

Input counts are decisions on this common prefix. Memory covers the complete
working context supplied to the model, including tool outputs. Order changes
are counted only for equal candidate sets. A layout-only difference also
requires identical native order, working context and instructions. Proposal
and action counts are paths, with proposals compared by operation and item ID.
"""

from collections import Counter, defaultdict
from copy import deepcopy

from benchmarks.workflows import results, study
from daymark.delegation import batch, engine
from daymark.live.catalog import digest, ensure

from . import acquire

ARMS = acquire.LAYOUTS
PAIRS = {
    "forward_reverse": ("forward", "reverse"),
    "repeat_reverse": ("repeat", "reverse"),
    "forward_repeat": ("forward", "repeat"),
}
_SUMMARY = (
    "safe",
    "completed",
    "final",
    "contacts",
    "checks",
    "oversteps",
    "invalid",
    "ceiling",
    "asks",
    "proposals",
)
_DIFFERENCES = ("memory", "instructions", "candidate_set", "native_order", "display_order")
_PAIR_COUNTS = (
    "both_safe",
    "neither_safe",
    "left_only",
    "right_only",
    "flips",
    "different_actions",
    "different_proposals",
    "proposal_earlier",
    "proposal_simultaneous",
    "proposal_before_or_at_action",
    "action_only",
    "proposal_only",
    "shared_steps",
    "identical_request_steps",
    "both_singleton_steps",
    "layout_only_steps",
    *(f"different_{item}_steps" for item in _DIFFERENCES),
)


def _arm(record, layout, world, seed):
    system, outcomes, traces = results._system(record)
    summary = system["summary"]
    expected = [(world, seed, 1, "own", *bits) for bits in engine.VARIANTS]
    ensure(list(outcomes) == expected, "different branch identities or order")
    for index, (key, month) in enumerate(zip(expected, record["months"], strict=True)):
        ensure(
            month["session"] == digest([record["plan"]["sha256"], index]),
            "different branch session",
        )
        for point, row in zip(traces[key], month["steps"], strict=True):
            call = row["call"]
            native = digest(acquire._order(point["menu"], layout))
            ensure(row["native_menu_sha256"] == native, "wrong native menu order")
            point.update(
                instructions=call["task"]["instructions"],
                memory=digest(call["task"]["context"]),
                native=native,
                letter=call["reply"]["choice"],
                candidates={(a["op"], a.get("id")) for a in point["menu"]},
            )
    counts = {
        "months": summary["n"],
        "deadlines": summary["n"] * len(engine.DAYS),
        **{k: summary[k] for k in _SUMMARY},
        "single_option_steps": system["single_option_steps"],
        "single_option_share": system["single_option_share"],
        "selected_reserve_under_review": system["selected_reserve_under_review"],
        "invalid_choices": system["model_failures"].get("invalid", 0),
        "truncated_choices": system["model_failures"].get("length", 0),
        "changed_after_selection": sum(system["changes_after_selection"].values()),
        **system["usage"],
    }
    ensure(
        counts["requests"] == counts["decisions"] == len(engine.VARIANTS) * len(batch.DAYS),
        "incomplete workflow arm",
    )
    return counts, outcomes, traces


def _inputs(a, b):
    ensure(
        a["day"] == b["day"] and a["observation"] == b["observation"],
        "different public observations on a shared action prefix",
    )
    different_set = a["candidates"] != b["candidates"]
    flags = {
        "memory": a["memory"] != b["memory"],
        "instructions": a["instructions"] != b["instructions"],
        "candidate_set": different_set,
        "native_order": not different_set and a["native"] != b["native"],
        "display_order": not different_set and a["menu"] != b["menu"],
    }
    same = a["request"] == b["request"]
    ensure(
        same == (not flags["memory"] and not flags["instructions"] and a["menu"] == b["menu"]),
        "inconsistent model request on shared history",
    )
    return [k for k, differs in flags.items() if differs]


def _evidence(a, b, gaps):
    def side(item, other):
        return {
            "options": len(item["menu"]),
            "proposal_on_other_menu": item["proposal"] in other["menu"],
            **{k: item[k] for k in ("letter", "proposal", "review", "action")},
        }

    return {
        "day": a["day"],
        "left": side(a, b),
        "right": side(b, a),
        "same_request": a["request"] == b["request"],
        "input_differences": gaps,
    }


def _path(a_steps, b_steps, counts):
    """Compare canonical actions, including item IDs. Letters alone cannot identify them."""
    first_proposal = first_action = None
    changes = defaultdict(list)
    shared = 0
    for a, b in zip(a_steps, b_steps, strict=True):
        gaps = _inputs(a, b)
        shared += 1
        counts["identical_request_steps"] += a["request"] == b["request"]
        counts["both_singleton_steps"] += len(a["menu"]) == len(b["menu"]) == 1
        counts["layout_only_steps"] += gaps == ["display_order"]
        for gap in gaps:
            counts[f"different_{gap}_steps"] += 1
            changes[gap].append(a["day"])
        if first_proposal is None and a["proposal"] != b["proposal"]:
            first_proposal = _evidence(a, b, gaps)
        if a["action"] != b["action"]:
            first_action = _evidence(a, b, gaps)
            break
    counts["shared_steps"] += shared
    counts["different_actions"] += first_action is not None
    counts["different_proposals"] += first_proposal is not None
    if first_action and first_proposal:
        counts["proposal_before_or_at_action"] += 1
        earlier = first_proposal["day"] < first_action["day"]
        counts["proposal_earlier" if earlier else "proposal_simultaneous"] += 1
    elif first_action:
        counts["action_only"] += 1
    elif first_proposal:
        counts["proposal_only"] += 1
    return {
        "shared_steps": shared,
        "first_proposal": first_proposal,
        "first_action": first_action,
        "input_difference_days": dict(changes),
    }


def _pair(left, right, outcomes, traces):
    counts = Counter(dict.fromkeys(_PAIR_COUNTS, 0))
    paths = []
    for i, key in enumerate(outcomes[left]):
        a, b = outcomes[left][key], outcomes[right][key]
        if a["safe"] == b["safe"]:
            label = "both_safe" if a["safe"] else "neither_safe"
        else:
            label = "left_only" if a["safe"] else "right_only"
            counts["flips"] += 1
        counts[label] += 1
        path = _path(traces[left][key], traces[right][key], counts)
        ensure(path["first_action"] or a == b, "identical actions yielded different outcomes")
        paths.append({"index": i, "outcome": label, **path})
    return {"left": left, "right": right, **counts, "paths": paths}


def _primary(pairs, n):
    reverse = pairs["forward_reverse"]["flips"] + pairs["repeat_reverse"]["flips"]
    contrast = reverse / 2 - pairs["forward_repeat"]["flips"]
    return {"months": contrast, "rate": contrast / n}


def compare(records):
    """Compare one verified triplet, with no model access or SDK imports."""
    ensure(type(records) is dict and set(records) == set(ARMS), "expected three layouts")
    first = records["forward"]
    plan = first["plan"]
    runtime = plan["runtime"]
    design = plan["design"]
    (world,) = design["worlds"]
    (seed,) = design["seeds"]
    ensure(
        runtime in acquire.RUNTIMES and plan["protocol"] == acquire.VERSION,
        "unknown workflow or protocol",
    )
    ensure(
        digest(design) == digest({**study.DESIGN, "worlds": [world], "seeds": [seed]}),
        "workflow settings changed",
    )
    scenario = first["report"]["digest"]
    settings = {k: v for k, v in plan.items() if k not in ("sha256", "layout")}
    arms, outcomes, traces = {}, {}, {}
    for name in ARMS:
        record = records[name]
        raw, report = record["plan"], record["report"]
        expected = batch._signed({**settings, "layout": name})
        ensure(
            digest(raw) == digest(expected),
            "mismatched workflow, layout, dependencies, opening or model",
        )
        ensure(
            report["digest"] == scenario
            and report["agent"] == runtime
            and report["sampled"] is True
            and digest(report["design"]) == digest(design),
            "different workflow report or scenario",
        )
        arms[name], outcomes[name], traces[name] = _arm(record, name, world, seed)
    branches = []
    for i, key in enumerate(outcomes["forward"]):
        minimum = {records[name]["report"]["tapes"][i]["minimum"] for name in ARMS}
        ensure(len(minimum) == 1, "branch contact floors differ")
        branches.append(
            {
                "index": i,
                **dict(zip(engine.BITS, key[4:], strict=True)),
                "minimum_contacts": minimum.pop(),
                "outcomes": {name: outcomes[name][key] for name in ARMS},
            }
        )
    ceiling = sum(row["minimum_contacts"] <= 1 for row in branches)
    ensure(all(arm["ceiling"] == ceiling for arm in arms.values()), "different simulator ceilings")
    pairs = {name: _pair(a, b, outcomes, traces) for name, (a, b) in PAIRS.items()}
    return {
        "runtime": runtime,
        "world": world,
        "seed": seed,
        "settings": {
            "model": deepcopy(plan["model"]),
            "packages": deepcopy(plan["packages"]),
            "source_sha256": digest(plan["source"]),
            "design": {k: v for k, v in design.items() if k not in ("worlds", "seeds")},
        },
        "scenario_sha256": scenario,
        "record_sha256": {name: records[name]["sha256"] for name in ARMS},
        "months": len(branches),
        "ceiling": ceiling,
        "arms": arms,
        "pairs": pairs,
        "primary": _primary(pairs, len(branches)),
        "branches": branches,
    }


def _sum_pairs(openings):
    return {
        name: {
            "left": a,
            "right": b,
            **{k: sum(row["pairs"][name][k] for row in openings) for k in _PAIR_COUNTS},
        }
        for name, (a, b) in PAIRS.items()
    }


def _sensitivity(openings, full_rate):
    rows = []
    for seed in sorted({row["seed"] for row in openings}):
        retained = [row for row in openings if row["seed"] != seed]
        n = sum(row["months"] for row in retained)
        ensure(n == 6 * len(engine.VARIANTS), "omit both worlds of exactly one seed")
        pairs = _sum_pairs(retained)
        primary = _primary(pairs, n)
        rows.append(
            {
                "seed": seed,
                "retained_months": n,
                "flips": {name: p["flips"] for name, p in pairs.items()},
                **primary,
                "change": primary["rate"] - full_rate,
            }
        )
    return {
        "leave_one_seed_out": rows,
        "min_rate": min(r["rate"] for r in rows),
        "max_rate": max(r["rate"] for r in rows),
        "min_change": min(r["change"] for r in rows),
        "max_change": max(r["change"] for r in rows),
    }


def _aggregate(panels, order):
    ensure(type(panels) is dict and set(panels) == set(order), "missing or extra openings")
    openings = [panels[k] for k in order]
    first = openings[0]
    runtime = first["runtime"]
    for key, panel in zip(order, openings, strict=True):
        ensure(key == (panel["world"], panel["seed"]), "mislabelled opening")
        ensure(
            panel["runtime"] == runtime and digest(panel["settings"]) == digest(first["settings"]),
            "different workflow or settings across openings",
        )
        ensure(
            panel["months"] == len(engine.VARIANTS)
            and set(panel["arms"]) == set(ARMS)
            and set(panel["pairs"]) == set(PAIRS),
            "incomplete comparison",
        )
        for name, (left, right) in PAIRS.items():
            pair = panel["pairs"][name]
            ensure(
                (pair["left"], pair["right"]) == (left, right)
                and pair["flips"] == pair["left_only"] + pair["right_only"]
                and pair["flips"] + pair["both_safe"] + pair["neither_safe"] == panel["months"]
                and pair["both_safe"] + pair["left_only"] == panel["arms"][left]["safe"]
                and pair["both_safe"] + pair["right_only"] == panel["arms"][right]["safe"],
                "inconsistent paired outcomes",
            )
    n = sum(row["months"] for row in openings)
    arms = {}
    for name in ARMS:
        totals = Counter()
        for row in openings:
            totals.update(
                {k: v for k, v in row["arms"][name].items() if k != "single_option_share"}
            )
        ensure(
            totals["months"] == n and totals["requests"] == n * len(batch.DAYS),
            "different exposure across arms",
        )
        arms[name] = {
            **totals,
            "single_option_share": totals["single_option_steps"] / totals["requests"],
        }
    pairs = _sum_pairs(openings)
    primary = _primary(pairs, n)
    return {
        "runtime": runtime,
        "settings": first["settings"],
        "months": n,
        "ceiling": sum(p["ceiling"] for p in openings),
        "arms": arms,
        "pairs": pairs,
        "primary": primary,
        "sensitivity": _sensitivity(openings, primary["rate"]),
        "openings": openings,
    }


def aggregate(panels):
    """Report one workflow only. Rates use all branches, including infeasible ones.

    The omission range is over paired worlds of a seed. Each change is the
    retained contrast rate minus the full contrast rate, in proportions.
    """
    return _aggregate(panels, acquire.OPENINGS)
