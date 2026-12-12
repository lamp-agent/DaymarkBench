"""Run the fixed last-opportunity experiment or rescore an archive offline."""

from argparse import ArgumentParser
from hashlib import sha256
from math import fsum
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import cpu, inference
from .deadline import PANEL, VIEWS, history, render
from .engine import contact, moves, play
from .prompt import letter_index

METHODS = (*VIEWS, "message_delta", "reminder_delta")


def _outcome(case, rows, scores):
    action = max(scores, key=scores.__getitem__)
    index = len(rows) - 1

    def policy(h):
        if len(h) == 1:
            return "offer_pm"
        return action if len(h) == index + 1 else "wait"

    run = play(case, 2, policy)
    op = "set_" if rows[-1]["observation"]["grant"] == "direct" else "offer_"
    morning, evening = scores[op + "am"], scores[op + "pm"]
    return {
        "action": action,
        "correct": run["success"],
        "contacts": contact(action),
        "am": morning,
        "pm": evening,
        "margin": evening - morning,
    }


def _summarize(rows, method):
    by_group = {}
    for case, row in zip(PANEL, rows, strict=True):
        by_group.setdefault((case.delay, case.renew), {})[case.intent] = row["decisions"][method]
    pairs = [(p["once"], p["shift"]) for p in by_group.values()]
    return {
        "correct_pairs": sum(a["correct"] and b["correct"] for a, b in pairs),
        "correct": sum(r["decisions"][method]["correct"] for r in rows),
        "contacts": sum(r["decisions"][method]["contacts"] for r in rows),
        "changed": sum(a["action"] != b["action"] for a, b in pairs),
        "margin_rises": sum(a["margin"] < b["margin"] for a, b in pairs),
        "pair_hits": [a["correct"] and b["correct"] for a, b in pairs],
    }


def collect(tag, meta, get):
    inference._model(tag, meta)
    records = {}
    rows = []
    for case in PANEL:
        h = history(case)
        allowed = moves(h[-1]["observation"])
        means, ids = {}, {}
        for view in VIEWS:
            keys = []
            for r in range(6):
                text = render(case, view, r)
                identifier = sha256(text.encode()).hexdigest()
                if identifier not in records:
                    record = get(identifier, text)
                    inference.validate_scores(record)
                    records[identifier] = record
                keys.append(identifier)
            ids[view] = keys
            means[view] = {
                a: fsum(records[k]["scores"][letter_index(a, r)] for r, k in enumerate(keys)) / 6
                for a in allowed
            }
        for view in ("message", "reminder"):
            means[view + "_delta"] = {a: means[view][a] - means["absent"][a] for a in allowed}
        rows.append(
            {
                "case": case._asdict(),
                "tick": h[-1]["observation"]["tick"],
                "prompts": ids,
                "decisions": {k: _outcome(case, h, v) for k, v in means.items()},
            }
        )
    ensure(len(records) == 120, "unexpected number of distinct prompts")
    summaries = {m: _summarize(rows, m) for m in METHODS}
    ensure(
        summaries["absent"]["changed"] == summaries["absent"]["correct_pairs"] == 0,
        "history exposed hidden intent",
    )
    paired = list(
        zip(summaries["message"]["pair_hits"], summaries["reminder"]["pair_hits"], strict=True)
    )
    gained = sum(b and not a for a, b in paired)
    lost = sum(a and not b for a, b in paired)
    data = {
        "protocol": "digest-deadline-v1",
        "tag": tag,
        "metadata": meta,
        "records": records,
        "input_tokens": sum(x["tokens"] for x in records.values()),
        "rows": rows,
        "summaries": summaries,
        "primary": {"gained": gained, "lost": lost, "net": gained - lost},
    }
    return {**data, "sha256": digest(data)}


def verify(data):
    ensure(type(data) is dict and type(data.get("records")) is dict, "bad archive")

    def lookup(identifier, _text):
        ensure(identifier in data["records"], "missing score")
        return data["records"][identifier]

    result = collect(data.get("tag"), data.get("metadata"), lookup)
    ensure(digest(result) == digest(data), "deadline replay differs")
    return result


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model", choices=cpu.MODELS)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--model-dir", type=Path)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    extra = (args.model_dir, args.cache, args.out)
    try:
        if args.verify is not None:
            ensure(not any(extra), "verification requires only an archive")
            data = verify(read_json(args.verify))
        else:
            ensure(all(extra) and not args.out.exists(), "provide model-dir, cache and a new out")
            meta, get = inference.backend(args.model, args.model_dir, args.cache)
            data = verify(collect(args.model, meta, get))
            write_new(args.out, data)
        print(data["tag"], "paired changes", data["primary"])
        for key, row in data["summaries"].items():
            print(key, row["correct_pairs"], "of 4 pairs,", row["correct"], "of 8 decisions")
    except (KeyError, TypeError, ValueError, OSError, ImportError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
