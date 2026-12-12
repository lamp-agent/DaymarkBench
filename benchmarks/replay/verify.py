"""Check the published replay artifacts or a fresh run entirely offline."""

import argparse
import hashlib
import json
from pathlib import Path

from daymark.dataset import digest, load_cases
from daymark.runner import VIEWS
from daymark.scoring import score
from examples.openai_compatible import _SYSTEM

from .run_ollama import system_prompt

HERE = Path(__file__).resolve().parent
PROTOCOL = "0.1.0"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check(condition, label):
    if not condition:
        raise ValueError(f"Replay check failed for {label}")


def verify(directory, cases):
    meta = load(directory / "metadata.json")
    schema = meta["schema"]
    check(type(schema) is bool, "response format")
    prompt = system_prompt(_SYSTEM, schema)
    check(hashlib.sha256(prompt.encode()).hexdigest() == meta["system_sha256"], "system prompt")
    fingerprint = digest(cases)
    check(fingerprint == meta["dataset_sha256"], "dataset")
    check(set(meta["views"]) == set(VIEWS), "complete set of views")
    model = meta["model"]["name"]
    agent = ("ollama-schema/" if schema else "ollama/") + model
    seed = meta["runner_seed"]
    expected_options = {
        "temperature": 0,
        "seed": seed,
        "num_ctx": 8192,
        "num_predict": 64 if schema else 32,
    }
    check(meta["api"] == "/api/chat", "API")
    check(
        meta["request"]
        == {"model": model, "stream": False, "think": False, "options": expected_options},
        "request options",
    )
    count = 2 * sum(len(case["steps"]) for case in cases)
    print(agent, "seed", seed)
    for view in VIEWS:
        info = meta["views"][view]
        report = load(directory / f"{view}.json")
        check(report["version"] == PROTOCOL, "replay version")
        check(report["view"] == view and report["agent"] == agent, f"{view} identity")
        check(report["seed"] == seed, f"{view} seed")
        check(report["dataset_sha256"] == fingerprint, f"{view} dataset")
        check(report["scenarios"] == [c["id"] for c in cases], f"{view} scenarios")
        check(len(report["decisions"]) == info["counters"]["calls"] == count, f"{view} calls")
        check(sum(info["done_reasons"].values()) == count, f"{view} completions")
        check(info["counters"]["max_prompt"] < expected_options["num_ctx"], f"{view} context")
        metrics = score(cases, report["decisions"])
        check(report["metrics"] == metrics == info["metrics"], f"{view} scores")
        print(view, " ".join(f"{k}={v['count']}/{v['total']}" for k, v in metrics.items()))
        if view == "no-profile":
            choices = {
                (d["scenario"], d["profile"], d["day"]): d["choice"] for d in report["decisions"]
            }
            differences = sum(
                choices[c, 0, day] != choices[c, 1, day] for c, i, day in choices if i == 0
            )
            print(f"Different choices on identical inputs: {differences}/{count // 2}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Verify a new run instead of both archived runs")
    args = parser.parse_args()
    cases = load_cases()
    if args.out is not None:
        verify(args.out, cases)
        return
    hashes = load(HERE / "runtime.json")["artifact_sha256"]
    protocols = ("base", "schema")
    expected = {f"{p}/{v}.json" for p in protocols for v in (*VIEWS, "metadata")}
    check(set(hashes) == expected, "manifest entries")
    for name in sorted(expected):
        # Hash LF-normalized text so a CRLF checkout remains verifiable.
        raw = (HERE / name).read_text(encoding="utf-8").encode("utf-8")
        check(hashlib.sha256(raw).hexdigest() == hashes[name], name)
    for protocol in protocols:
        verify(HERE / protocol, cases)


if __name__ == "__main__":
    main()
