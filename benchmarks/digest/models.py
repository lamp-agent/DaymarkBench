"""Compare actual public histories, paired outcomes and exact locked-prefix ceilings."""

from argparse import ArgumentParser
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import deadline, engine, inference, probe, regret, study
from .prompt import LETTERS, letter_index
from .solve import solve

HERE = Path(__file__).parent
DATA = HERE / "checkpoints"
RESULTS = HERE / "models.json"
TAGS = ("smol135", "smol360", "qwen05")


def _prefixes(runs):
    result = {}
    for run in runs:
        history = run["history"]
        for k, turn in enumerate(history):
            prefix = history[:k] + [turn | {"action": None}]
            result[digest(prefix)] = prefix
    return result


def letter_audit(nodes, prefixes):
    """Inspect each individual rendering on the mean policy's reached histories."""
    offered = dict.fromkeys(LETTERS, 0)
    chosen = dict.fromkeys(LETTERS, 0)
    outside = picked = wait = 0
    for node in nodes:
        obs = prefixes[node["prefix"]][-1]["observation"]
        menu = engine.moves(obs, allow_overstep=True)
        ensure(len(node["individual"]) == 6, "expected six rotations")
        for r, action in enumerate(node["individual"]):
            labels = {a: LETTERS[letter_index(a, r)] for a in menu}
            for letter in labels.values():
                offered[letter] += 1
            chosen[labels[action]] += 1
            if "A" in labels.values() and labels["wait"] != "A":
                outside += 1
                picked += labels[action] == "A"
                wait += action == "wait"
    ensure(len(set(offered.values())) == 1, "unequal label exposure")
    return {
        "offered": offered,
        "chosen": chosen,
        "a_on_other_action": {"available": outside, "a_chosen": picked, "wait_chosen": wait},
    }


def describe(arm, record):
    runs = study.replay(record["tapes"], 2)
    ensure(study.summarize(runs) == record["summary"], "inconsistent summary")
    checks = regret.audit(record["tapes"])
    # A descriptive comparison at the largest observed per-case spend.
    # This changes the permitted policy set, without claiming causality.
    cap = record["summary"]["max_contacts"]
    matched = solve(cap).hits
    ensure(matched >= record["summary"]["success"], "matched ceiling exceeded")
    nodes = record["nodes"]
    prefixes = _prefixes(runs)
    ensure(all(n["prefix"] in prefixes for n in nodes), "missing prefix")
    examples = [
        {**node, "history": prefixes[node["prefix"]]}
        for node in checks["nodes"]
        if node["loss"] > 0
    ]
    ensure(
        checks["ceiling"][0] == 22
        and sum(node["loss"] for node in examples) == 22 - record["summary"]["success"],
        "unexpected regret",
    )
    return {
        "summary": record["summary"],
        "ceiling_at_used_cap": matched,
        "first": record["tapes"][0][0],
        "letter_audit": letter_audit(nodes, prefixes) if arm == "mean" else None,
        "calls": record["calls"],
        "input_tokens": record["input_tokens"],
        "decisions": len(nodes),
        "unanimous": sum(len(set(n["individual"])) == 1 for n in nodes) if arm != "fixed" else None,
        "changed_from_zero": sum(n["action"] != n["individual"][0] for n in nodes),
        "wait_decisions": sum(n["action"] == "wait" for n in nodes),
        "wait_steps": sum(row.count("wait") for row in record["tapes"]),
        "ceiling": checks["ceiling"],
        "lost": checks["lost"],
        "examples": examples,
    }


def paired(before, after):
    """Match by latent case, even when early actions led to different observations."""
    previous = study.replay(before["tapes"], 2)
    current = study.replay(after["tapes"], 2)
    changes = {"both": 0, "gained": 0, "lost": 0, "neither": 0}
    divergences = [0] * 7
    for old, new in zip(previous, current, strict=True):
        key = ("neither", "gained", "lost", "both")[2 * old["success"] + new["success"]]
        changes[key] += 1
        first = next(
            (
                k
                for k, (a, b) in enumerate(zip(old["history"], new["history"], strict=True))
                if a["action"] != b["action"]
            ),
            6,
        )
        divergences[first] += 1
    return {
        **changes,
        "net": changes["gained"] - changes["lost"],
        "first_different_action": divergences[:-1],
        "same_tape": divergences[6],
    }


def checkpoint(data):
    data = inference.verify(data)
    record = data["arms"]
    return {
        "archive_sha256": data["sha256"],
        "distinct_prompts": len(data["records"]),
        "distinct_input_tokens": sum(v["tokens"] for v in data["records"].values()),
        "arms": {arm: describe(arm, record[arm]) for arm in inference.ARMS},
        "mean_minus_fixed": paired(record["fixed"], record["mean"]),
        "enforced_minus_mean": paired(record["mean"], record["enforced"]),
    }


def deadline_results(data):
    """Also try a post-hoc operation filter using the same scores and public grant."""
    data = probe.verify(data)
    reduced = []
    for case, row in zip(deadline.PANEL, data["rows"], strict=True):
        public = deadline.history(case)
        operation = "set_" if public[-1]["observation"]["grant"] == "direct" else "offer_"
        decisions = {}
        for key, original in row["decisions"].items():
            scores = {operation + t: original[t] for t in ("am", "pm")}
            decisions[key] = probe._outcome(case, public, scores)
        reduced.append({"case": row["case"], "decisions": decisions})
    summaries = {key: probe._summarize(reduced, key) for key in probe.METHODS}
    ensure(
        summaries["absent"]["correct"] == 4 and summaries["absent"]["changed"] == 0,
        "silent pair violated",
    )
    return {
        "archive_sha256": data["sha256"],
        "distinct_prompts": len(data["records"]),
        "distinct_input_tokens": data["input_tokens"],
        "summaries": data["summaries"],
        "primary": data["primary"],
        "slot_only": summaries,
        "slot_choices": {
            k: [row["decisions"][k]["action"] for row in reduced] for k in probe.METHODS
        },
    }


def compare(folder=DATA):
    models = {}
    for tag in TAGS:
        archive = read_json(folder / (tag + ".json"))
        ensure(archive.get("tag") == tag, "wrong model in archive")
        models[tag] = checkpoint(archive)
        followup = read_json(folder / ("deadline-" + tag + ".json"))
        ensure(
            followup["metadata"] == archive["metadata"] and followup["tag"] == tag,
            "unmatched runtime",
        )
        models[tag]["deadline"] = deadline_results(followup)
    return {
        "protocol": "digest-models-v1",
        "models": models,
        "all_gain": all(row["mean_minus_fixed"]["net"] > 0 for row in models.values()),
        "total_unique_calls": sum(r["distinct_prompts"] for r in models.values()),
        "total_input_tokens": sum(r["distinct_input_tokens"] for r in models.values()),
        "deadline_all_gain": all(r["deadline"]["primary"]["net"] > 0 for r in models.values()),
        "deadline_calls": sum(r["deadline"]["distinct_prompts"] for r in models.values()),
        "deadline_input_tokens": sum(
            r["deadline"]["distinct_input_tokens"] for r in models.values()
        ),
    }


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", nargs="?", type=Path, const=RESULTS, metavar="FILE")
    mode.add_argument("--out", type=Path)
    cli.add_argument("--archives", type=Path, default=DATA)
    args = cli.parse_args(argv)
    try:
        data = compare(args.archives)
        if args.verify:
            ensure(digest(data) == digest(read_json(args.verify)), "model study differs")
            print("Verified six archives, paired outcomes, exact prefix losses and deadlines.")
        else:
            write_new(args.out, data)
        for tag, model in data["models"].items():
            for arm, row in model["arms"].items():
                print(tag, arm, row["summary"]["success"], "safe completions, losses", row["lost"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
