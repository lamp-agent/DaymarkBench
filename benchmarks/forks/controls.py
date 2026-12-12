"""Recreate the Forks supervised controls offline from the frozen generators."""

import argparse
import json
from pathlib import Path

from daymark.forks import VERSION
from daymark.forks.baselines import TRAIN_SEEDS, learned, options_only
from daymark.forks.catalog import WORLDS, panel
from daymark.forks.metrics import summarize
from daymark.forks.runner import clean
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

SNAPSHOT = Path(__file__).with_name("controls.json")
SPLITS = ("all_worlds", "held_out")
CONDITIONS = ("learned", "learned_no_history", "options_only")


def _slate(rows):
    """Ignore both the order and identifiers of the four displayed options."""
    return tuple(sorted(item["description"] for item in rows[0]["observation"]["options"]))


def _training():
    hashes, observations, slates = [], set(), set()
    for world in WORLDS:
        for seed in TRAIN_SEEDS:
            rows = panel(world, seed)
            hashes.append(digest(rows))
            observations.update(digest(row["observation"]) for row in rows)
            slates.add(_slate(rows))
    return (
        {
            "algorithm": learned().metadata["algorithm"],
            "worlds": list(WORLDS),
            "seeds": [TRAIN_SEEDS.start, TRAIN_SEEDS.stop],
            "rows_all_worlds": len(hashes) * 8,
            "rows_per_holdout_fit": (len(hashes) - len(TRAIN_SEEDS)) * 8,
            "dataset_sha256": digest(hashes),
        },
        observations,
        slates,
    )


def _decide(row, excluded, condition):
    # Create a new session per decision. Only the fitted weights are cached.
    obs = row["observation"]
    if condition == "options_only":
        raw = options_only(excluded).act({"options": obs["options"]})
    else:
        if condition == "learned_no_history":
            obs = dict(obs, history=[])
        raw = learned(excluded).act(obs)
    answer = clean(raw, obs)
    ensure(not answer.get("invalid"), "unexpected invalid baseline answer")
    return {
        "world": row["world"],
        "seed": row["seed"],
        "bits": row["bits"],
        "expected": row["expected"],
        "answer": answer,
        "passed": answer == row["expected"],
    }


def _scores(rows):
    summary = summarize(rows)
    return {
        "answers_sha256": digest([row["answer"] for row in rows]),
        "joint_by_world": {
            world: rates["success"]["count"] for world, rates in summary["by_world"].items()
        },
        "counts": {
            key: rate["count"]
            for key, rate in summary["rates"].items()
            if not key.endswith("_invalid")
        },
    }


def results(stops=(10, 100), worlds=WORLDS):
    """Score nested seed prefixes in one pass, keeping only compact decisions."""
    ensure(
        stops
        and all(type(n) is int and 0 < n <= TRAIN_SEEDS.start for n in stops)
        and list(stops) == sorted(set(stops)),
        "need strictly increasing positive stops without training overlap",
    )
    ensure(
        worlds and set(worlds) <= set(WORLDS) and len(worlds) == len(set(worlds)),
        "need unique evaluation worlds",
    )
    training, observations, slates = _training()
    seen = []
    decisions = {split: {name: [] for name in CONDITIONS} for split in SPLITS}
    for world in worlds:
        for seed in range(stops[-1]):
            rows = panel(world, seed)
            matches = sum(digest(row["observation"]) in observations for row in rows)
            seen.append((seed, digest(rows), matches, _slate(rows) in slates))
            for split, policies in decisions.items():
                excluded = world if split == "held_out" else None
                for name, scored in policies.items():
                    scored.extend(_decide(row, excluded, name) for row in rows)

    windows = {}
    for stop in stops:
        prefix = [item for item in seen if item[0] < stop]
        windows[f"0:{stop}"] = {
            "dataset_sha256": digest([item[1] for item in prefix]),
            "panels": len(prefix),
            "rows": len(prefix) * 8,
            "edges_per_factor": len(prefix) * 4,
            "training_observation_matches": sum(item[2] for item in prefix),
            "training_slate_matches": sum(item[3] for item in prefix),
            **{
                split: {
                    name: _scores([r for r in scored if r["seed"] < stop])
                    for name, scored in policies.items()
                }
                for split, policies in decisions.items()
            },
        }
    return {
        "schema": "daymark-forks-controls/1",
        "version": VERSION,
        "training": training,
        "worlds": list(worlds),
        "windows": windows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verify", action="store_true", help="replay the checked-in snapshot")
    action.add_argument("--out", type=Path, help="write a new snapshot without overwriting")
    args = parser.parse_args(argv)
    data = results()
    if args.verify:
        if digest(read_json(SNAPSHOT)) != digest(data):
            parser.error("Forks controls snapshot mismatch")
        print(f"Verified Forks controls {digest(data)}")
    elif args.out:
        write_new(args.out, data)
    else:
        print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
