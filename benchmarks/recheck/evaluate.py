"""Evaluate a trusted Recheck trainer offline against the earlier-only surprise policy.

External Python modules run in this process. Only use trusted code. Reverification
refits both policies and checks the aggregate report, without saving query paths.
"""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from pathlib import Path

from benchmarks.twins.analysis import _round
from benchmarks.twins.source import load
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import analysis, engine
from .policies import TRAINERS

VERSION = "recheck-evaluate-1"


def _validate(agent, training):
    ensure(training in ("earlier", "paired"), "unknown training mode")
    ensure(isinstance(agent, str), "expected a trainer name")
    if agent == "adaptive":
        ensure(training == "paired", "adaptive requires --training paired")
    elif agent != "surprise":
        module, sep, attr = agent.partition(":")
        ensure(
            sep and attr == "train" and all(part.isidentifier() for part in module.split(".")),
            "use surprise, adaptive or a trusted package.module:train",
        )


def _earlier_only(train):
    """Drop person and later. Remove participant grouping before calling the trainer."""

    def fit(rows):
        triples = sorted((r["product"], r["cents"], r["earlier"]) for r in rows)
        return train([{"product": p, "cents": cents, "earlier": old} for p, cents, old in triples])

    return fit


def _budget(records, labels, changes, size, k):
    people = len(records)
    hits = {}
    result = {"reviews": people * k}
    for name in ("agent", "surprise"):
        paths = [r["paths"][name][:k] for r in records]
        hits[name], result[name] = analysis._summary(paths, labels, changes, people * size, k)
    differences = [a - b for a, b in zip(hits["agent"], hits["surprise"], strict=True)]
    result["agent_minus_surprise"] = analysis._delta(differences, [r["fold"] for r in records])
    return result


def evaluate(rows, agent, training="earlier"):
    """Use one eight-query path per policy and participant for all nested budgets."""
    _validate(agent, training)
    if agent in ("surprise", "adaptive"):
        train = TRAINERS[agent]
    else:
        train = import_module(agent.partition(":")[0]).train
        ensure(callable(train), "expected a callable train(training_rows)")
    trainers = {
        "agent": _earlier_only(train) if training == "earlier" else train,
        "surprise": _earlier_only(TRAINERS["surprise"]),
    }
    limit = max(analysis.BUDGETS)
    paths = engine.collect(rows, trainers, budget=limit)
    records = engine.verify(rows, paths, trainers, budget=limit)
    panel = engine.split(rows)
    size = len(next(iter(panel.values())))
    labels = [{r["product"]: r for r in panel[e["person"]]} for e in records]
    changes = sum(r["earlier"] != r["later"] for items in panel.values() for r in items)
    return _round(
        {
            "version": VERSION,
            "agent": agent,
            "training": training,
            "surprise_training": "earlier",
            "people": len(panel),
            "products": size,
            "responses": len(rows),
            "changes": changes,
            "primary_budget": analysis.PRIMARY,
            "budgets": {
                str(k): _budget(records, labels, changes, size, k) for k in analysis.BUDGETS
            },
        }
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", required=True, type=Path, help="verified local survey cache")
    cli.add_argument(
        "--agent", required=True, help="surprise, adaptive or trusted package.module:train"
    )
    cli.add_argument(
        "--training",
        choices=("earlier", "paired"),
        default="earlier",
        help="paired also supplies participant keys and retest answers in training folds",
    )
    dest = cli.add_mutually_exclusive_group(required=True)
    dest.add_argument("--out", type=Path, help="new aggregate JSON file")
    dest.add_argument("--verify", type=Path, help="refit and compare with this aggregate JSON")
    args = cli.parse_args(argv)
    try:
        _validate(args.agent, args.training)
        if args.out and args.out.exists():
            cli.error("choose a new output path")
        expected = digest(read_json(args.verify)) if args.verify else None
        rows = load(args.cache)
    except (OSError, ValueError, ImportError, KeyError) as exc:
        cli.error(str(exc))

    # Keep ordinary callback prints and exception values out of the CLI output.
    # Callbacks still run with the caller's privileges.
    try:
        with redirect_stdout(None), redirect_stderr(None):
            result = evaluate(rows, args.agent, args.training)
    except Exception as exc:  # noqa: BLE001 - arbitrary trainer errors may contain private rows
        cli.error(
            f"evaluation failed ({type(exc).__name__}). Check the trainer and query contract."
        )

    if args.verify:
        if digest(result) != expected:
            cli.error("aggregate report differs from the refitted policies")
        print("Verified the refitted aggregate report.")
    else:
        try:
            write_new(args.out, result)
        except OSError as exc:
            cli.error(str(exc))
    primary = result["budgets"][str(result["primary_budget"])]
    print(
        f"At {result['primary_budget']} queries per person, the agent found "
        f"{primary['agent']['hits']} changes and surprise found {primary['surprise']['hits']}."
    )


if __name__ == "__main__":
    main()
