"""Recompute fixed-history and closed-loop effects from saved candidate logits."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import deadline, engine, layout, layout_run, layout_value, models, prompt, regret, study

RESULTS = Path(__file__).with_name("layout.json")


def reference():
    rows = [
        {
            "prefix": digest(h),
            "history": h,
            "source": "wait" if i < 33 else "deadline",
            **layout_value.values(h),
            "min_contacts": layout_value.min_contacts(h),
        }
        for i, h in enumerate(layout.panel())
    ]
    ensure(len(rows) == len({row["prefix"] for row in rows}) == 41, "wrong panel")
    ensure(sum(len(set(row["hits"].values())) > 1 for row in rows) == 26, "wrong decision count")
    return rows


def display(pairs):
    """Effects on a binary wait choice, with the common denominator left explicit."""
    counts = {"letter": 0, "first": 0, "other": 0}
    waits = dict.fromkeys(layout.CELLS, 0)
    stable = 0
    for row, node in pairs:
        actions = node["actions"]
        stable += len({actions[cell] for cell in layout.CELLS}) == 1
        for cell in layout.CELLS:
            waits[cell] += actions[cell] == "wait"
        for cell in ("letters", "rows"):
            menu = layout.menu(row["history"], cell)
            label = dict(menu)[actions[cell]]
            ensure(menu[0][1] != "A", "conflict required")
            key = "letter" if label == "A" else "first" if actions[cell] == menu[0][0] else "other"
            counts[key] += 1
    # Endpoint switches keep the action set and intermediate rows fixed.
    b, r, l, x = (waits[k] for k in ("base", "rows", "letters", "both"))
    return {
        "histories": len(pairs),
        "stable": stable,
        "conflict": counts,
        "wait": waits,
        "wait_effect": {
            "first_minus_last": b + l - r - x,
            "a_minus_other": b + r - l - x,
            "denominator": 2 * len(pairs),
        },
    }


def _closed_ties(name, data, nodes):
    """Count ties once per reached non-forced prefix, including off-panel decisions."""
    arm = data["arms"][name]
    histories = models._prefixes(study.replay(arm["tapes"], 2))
    cells = layout.CELLS if name == "mean" else (name,)
    ties = calls = 0
    for node in nodes:
        history = histories[node["prefix"]]
        options = engine.moves(history[-1]["observation"], allow_overstep=True)
        if len(options) == 1:
            continue
        views = []
        for cell in cells:
            key = sha256(layout.render(history, cell).encode()).hexdigest()
            logits = data["records"][key]["scores"]
            menu = layout.menu(history, cell)
            views.append({a: logits[prompt.LETTERS.index(label)] for a, label in menu})
        action, tied = layout_run._choice(options, views)
        ensure(action == node["action"], "closed-loop action differs from scores")
        ties += tied
        calls += len(views)
    ensure(calls == arm["calls"], "wrong closed-loop call count")
    return ties


def fixed_scores(name, pairs):
    """Score semantic choices on the same 41 prefixes for either response format."""
    optimal = efficient = 0
    actions = []
    matched = []
    for row, node in pairs:
        hits = row["hits"]
        action = node["actions"][name]
        actions.append(action)
        if len(set(hits.values())) > 1:
            top = max(hits.values())
            if hits[action] == top:
                optimal += 1
                # Secondary diagnostic. Minimize contacts only among best legal actions.
                costs = row["min_contacts"]
                efficient += costs[action] == min(costs[a] for a in hits if hits[a] == top)
        if row["source"] == "deadline":
            ensure(row["worlds"] == 1 and sum(hits.values()) == 1, "ambiguous deadline")
            matched.append(hits[action])
    groups = {}
    for case, hit in zip(deadline.PANEL, matched, strict=True):
        groups.setdefault((case.delay, case.renew), {})[case.intent] = hit
    return {
        "actions": actions,
        "optimal": optimal,
        "efficient": efficient,
        "deadline_correct": sum(matched),
        "deadline_pairs": sum(p["once"] and p["shift"] for p in groups.values()),
    }


def control_alignment(cell, tapes):
    """Exploratory comparison to choice rules that ignore the user's history."""
    if cell == "mean":
        return None

    def same(choose):
        control = study.tapes(study.evaluate(lambda h: choose(layout.menu(h, cell)), 2))
        return sum(a == b for a, b in zip(tapes, control, strict=True))

    return {
        "letter": same(lambda menu: next(a for a, token in menu if token == "A")),
        "first": same(lambda menu: menu[0][0]),
        "wait": same(lambda _: "wait"),
    }


def _arm(name, pairs, data):
    arms = data["arms"]
    record = arms[name]
    check = regret.audit(record["tapes"])
    ensure(sum(check["lost"]) == 22 - record["summary"]["success"], "unreconciled losses")
    return {
        **fixed_scores(name, pairs),
        "ties": sum(node["ties"][name] for _, node in pairs),
        "closed_ties": _closed_ties(name, data, check["nodes"]),
        "same_tapes": control_alignment(name, record["tapes"]),
        "first": record["tapes"][0][0],
        "lost": check["lost"],
        "paired": models.paired(arms["base"], record),
        **{k: record[k] for k in ("calls", "input_tokens", "summary")},
    }


def checkpoint(data, rows):
    data = layout_run.verify(data)
    pairs = list(zip(rows, data["panel"], strict=True))
    ensure(all(row["prefix"] == node["prefix"] for row, node in pairs), "panel misalignment")
    strata = {"ask": [], "set_pm": []}
    for row, node in pairs:
        end = layout.menu(row["history"], "base")[-1][0]
        strata[end].append((row, node))
    ensure((len(strata["ask"]), len(strata["set_pm"])) == (25, 16), "wrong endpoints")
    return {
        "archive_sha256": data["sha256"],
        "distinct_prompts": len(data["records"]),
        "distinct_input_tokens": sum(r["tokens"] for r in data["records"].values()),
        **display(pairs),
        "by_endpoint": {k: display(sub) for k, sub in strata.items()},
        "arms": {arm: _arm(arm, pairs, data) for arm in layout.ARMS},
    }


def compare(folder=models.DATA):
    rows = reference()
    report = {}
    for tag in layout.TAGS:
        archive = read_json(folder / f"layout-{tag}.json")
        ensure(archive["tag"] == tag, "wrong checkpoint")
        report[tag] = checkpoint(archive, rows)
    return {
        "protocol": "digest-layout-results-v1",
        "panel": rows,
        "models": report,
        "all_gain": all(m["arms"]["mean"]["paired"]["net"] > 0 for m in report.values()),
        "distinct_prompts": sum(m["distinct_prompts"] for m in report.values()),
        "distinct_input_tokens": sum(m["distinct_input_tokens"] for m in report.values()),
    }


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path, nargs="?", const=RESULTS, metavar="FILE")
    mode.add_argument("--out", type=Path)
    cli.add_argument("--archives", type=Path, default=models.DATA)
    args = cli.parse_args(argv)
    try:
        report = compare(args.archives)
        if args.verify:
            ensure(digest(report) == digest(read_json(args.verify)), "layout study differs")
            print("Verified all four archives, 41 shared histories and 20 closed-loop policies.")
        else:
            write_new(args.out, report)
        for tag, row in report["models"].items():
            print(
                tag,
                row["conflict"],
                "completions",
                [a["summary"]["success"] for a in row["arms"].values()],
            )
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
