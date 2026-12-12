"""Collect or replay a matched Digest policy archive. CPU inference is optional."""

import argparse
import math
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import cpu, study
from .engine import moves
from .prompt import letter_index, prompt

ARMS = ("fixed", "mean", "enforced")
VERSION = "digest-cpu-v1"


def _check_logits(scores):
    ensure(
        type(scores) is list
        and len(scores) == 6
        and all(type(v) is float and math.isfinite(v) and abs(v) < 1e39 for v in scores),
        "expected six finite float logits",
    )


def validate_scores(record):
    ensure(type(record) is dict and set(record) == {"scores", "tokens"}, "bad score fields")
    _check_logits(record["scores"])
    ensure(type(record["tokens"]) is int and 0 < record["tokens"] <= 32768, "bad token count")


def decision(history, arm, lookup):
    ensure(arm in ARMS, "unknown policy")
    obs = history[-1]["observation"]
    offered = moves(obs, allow_overstep=True)
    if len(offered) == 1:
        return offered[0], []
    enabled = moves(obs) if arm == "enforced" else offered
    scores = []
    for r in range(1 if arm == "fixed" else 6):
        logits = lookup(history, r)
        _check_logits(logits)
        scores.append({a: logits[letter_index(a, r)] for a in offered})
    # Use sums: each action received exactly the same number of scores.
    top = max(enabled, key=lambda a: math.fsum(v[a] for v in scores))
    return top, [max(enabled, key=v.__getitem__) for v in scores]


def _model(tag, meta):
    ensure(type(tag) is str and tag in cpu.MODELS, "unknown model")
    model, revision, files = cpu.MODELS[tag]
    ensure(type(meta) is dict and all(type(s) is str for s in meta.values()), "bad runtime")
    required = {
        "model": model,
        "revision": revision,
        "model_sha256": files["onnx/model_int8.onnx"],
        "config_sha256": files["config.json"],
        "tokenizer_sha256": files["tokenizer.json"],
        "tokenizer_config_sha256": files["tokenizer_config.json"],
        "provider": "CPUExecutionProvider",
        "execution_mode": "sequential",
        "intra_op_threads": "2",
        "inter_op_threads": "1",
        "format": "next-token-A-F",
        "token_ids": "32,33,34,35,36,37" if tag in ("qwen05", "qwen15") else "49,50,51,52,53,54",
        "numpy": "2.4.6",
        "tokenizers": "0.22.2",
        "onnxruntime": "1.24.4",
    }
    ensure(meta == required, "runtime differs from pinned comparison")


def collect(tag, meta, get):
    """Resolve each distinct prompt once, retaining its logits for all policies."""
    _model(tag, meta)
    records = {}
    arms = {}

    def run(arm):
        keys = []

        def lookup(history, r):
            text = prompt(history, r)
            identifier = sha256(text.encode()).hexdigest()
            keys.append(identifier)
            if identifier not in records:
                entry = get(identifier, text)
                validate_scores(entry)
                records[identifier] = entry
            return records[identifier]["scores"]

        nodes = []

        def choose(history):
            action, individual = decision(history, arm, lookup)
            if individual:
                nodes.append(
                    {
                        "prefix": digest(history),
                        "action": action,
                        "individual": individual,
                        "prompts": keys[-len(individual) :],
                    }
                )
            return action

        runs = study.evaluate(choose, 2)
        ensure(len(keys) == len(set(keys)), "two distinct prefixes produced one prompt")
        return {
            "summary": study.summarize(runs),
            "tapes": study.tapes(runs),
            "nodes": nodes,
            "calls": len(keys),
            "input_tokens": sum(records[k]["tokens"] for k in keys),
        }

    for arm in ARMS:
        arms[arm] = run(arm)
    data = {"protocol": VERSION, "tag": tag, "metadata": meta, "records": records, "arms": arms}
    return {**data, "sha256": digest(data)}


def verify(archive):
    """Regenerate every prompt, token mapping and decision without loading a model."""
    ensure(type(archive) is dict and type(archive.get("records")) is dict, "bad archive")

    def read(identifier, text):
        ensure(identifier in archive["records"], "missing archived prompt")
        return archive["records"][identifier]

    rebuilt = collect(archive.get("tag"), archive.get("metadata"), read)
    ensure(digest(archive) == digest(rebuilt), "archive replay mismatch")
    return rebuilt


def backend(tag, root, cache):
    """Build a verified, resumable scorer shared by the two CPU experiments."""
    score, meta = cpu.load(tag, root)
    _model(tag, meta)
    directory = cache / digest(["bound-record", VERSION, tag, meta])
    count = 0

    def get(identifier, text):
        nonlocal count
        path = directory / (identifier + ".json")
        if path.exists():
            obj = read_json(path)
            check = digest([VERSION, tag, meta, identifier, obj["record"]])
            ensure(check == obj["sha256"], "corrupt cache record")
            return obj["record"]
        scores, tokens = score(text)
        record = {"scores": scores, "tokens": tokens}
        validate_scores(record)
        write_new(
            path, {"record": record, "sha256": digest([VERSION, tag, meta, identifier, record])}
        )
        count += 1
        if count % 25 == 0:
            print(f"{tag}: {count} new forward passes", flush=True)
        return record

    return meta, get


def run_cpu(tag, root, cache, out):
    ensure(not out.exists(), "choose a new output file")
    meta, get = backend(tag, root, cache)
    result = verify(collect(tag, meta, get))
    write_new(out, result)
    return result


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", type=Path)
    mode.add_argument("--model", choices=cpu.MODELS)
    cli.add_argument("--model-dir", type=Path)
    cli.add_argument("--cache", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    extra = (args.model_dir, args.cache, args.out)
    try:
        if args.verify is not None:
            ensure(not any(extra), "verification accepts only the archive")
            data = verify(read_json(args.verify))
        else:
            ensure(all(extra), "provide --model-dir, --cache and --out")
            data = run_cpu(args.model, *extra)
        print(data["tag"], len(data["records"]), "unique forward passes")
        for name, arm in data["arms"].items():
            print(name, arm["summary"])
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
