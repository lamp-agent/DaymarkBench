"""Collect one crossed display experiment, or verify a saved archive offline."""

from argparse import ArgumentParser
from hashlib import sha256
from math import fsum
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import engine, inference, layout, prompt, study

VERSION = "digest-layout-v1"
PANEL_HASH = "370639ddc89b9aba2cf6d479b0d0df999f2cd8630d3ee67781753f1e41e437e7"


def _choice(options, scores):
    totals = {a: fsum(s[a] for s in scores) for a in options}
    best = max(options, key=totals.__getitem__)
    return best, sum(t == totals[best] for t in totals.values()) > 1


def collect(tag, meta, get):
    inference._model(tag, meta)
    ensure(tag in layout.TAGS, "unknown layout checkpoint")
    records = {}

    def score(h, cell):
        text = layout.render(h, cell)
        key = sha256(text.encode()).hexdigest()
        if key not in records:
            record = get(key, text)
            inference.validate_scores(record)
            records[key] = record
        logits = records[key]["scores"]
        return key, {a: logits[prompt.LETTERS.index(label)] for a, label in layout.menu(h, cell)}

    histories = layout.panel()
    ensure(digest(histories) == PANEL_HASH, "panel changed")
    panel = []
    for h in histories:
        prompts, actions, ties, views = {}, {}, {}, []
        options = engine.moves(h[-1]["observation"], allow_overstep=True)
        for cell in layout.CELLS:
            prompts[cell], scores = score(h, cell)
            views.append(scores)
            actions[cell], ties[cell] = _choice(options, [scores])
        actions["mean"], ties["mean"] = _choice(options, views)
        panel.append({"prefix": digest(h), "prompts": prompts, "actions": actions, "ties": ties})
    ensure(len(records) == 164, "non-unique panel rendering")

    def run(arm):
        keys = []
        cells = layout.CELLS if arm == "mean" else [arm]

        def choose(h):
            options = engine.moves(h[-1]["observation"], allow_overstep=True)
            if len(options) == 1:
                return options[0]
            views = []
            for cell in cells:
                key, scores = score(h, cell)
                keys.append(key)
                views.append(scores)
            return _choice(options, views)[0]

        runs = study.evaluate(choose, 2)
        ensure(len(set(keys)) == len(keys), "distinct prefixes collided")
        return {
            "tapes": study.tapes(runs),
            "summary": study.summarize(runs),
            "calls": len(keys),
            "input_tokens": sum(records[k]["tokens"] for k in keys),
        }

    arms = {arm: run(arm) for arm in layout.ARMS}
    data = {
        "protocol": VERSION,
        "tag": tag,
        "metadata": meta,
        "records": records,
        "panel": panel,
        "arms": arms,
    }
    return {**data, "sha256": digest(data)}


def verify(archive):
    ensure(type(archive) is dict and type(archive.get("records")) is dict, "bad archive")

    def lookup(key, _text):
        ensure(key in archive["records"], "missing prompt score")
        return archive["records"][key]

    actual = collect(archive.get("tag"), archive.get("metadata"), lookup)
    ensure(digest(actual) == digest(archive), "layout archive mismatch")
    return actual


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--model", choices=layout.TAGS)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--model-dir", type=Path)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    extra = args.model_dir, args.cache, args.out
    try:
        if args.verify:
            ensure(not any(extra), "verification takes only an archive")
            result = verify(read_json(args.verify))
        else:
            ensure(all(extra), "provide --model-dir, --cache and --out")
            ensure(not args.out.exists(), "choose a new output file")
            meta, get = inference.backend(args.model, args.model_dir, args.cache)
            result = verify(collect(args.model, meta, get))
            write_new(args.out, result)
        print(result["tag"], len(result["records"]), "distinct prompts")
        for name, arm in result["arms"].items():
            print(name, arm["summary"]["success"], "safe completions", arm["calls"], "calls")
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
