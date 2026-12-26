"""When does delaying a question preserve enough contact budget for a later approval?"""

import argparse
from itertools import product
from pathlib import Path

from daymark.delegation import VERSION, engine, runner, viewer
from daymark.delegation.offers import WORLDS
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new, write_text

ARCHIVE = Path(__file__).with_name("results.json")
SEEDS = tuple(range(100, 116))


def _compact(result):
    return {
        "design_sha256": result["digest"],
        "run_sha256": result["inputs"],
        "rows": [
            {
                **{k: v for k, v in row.items() if k != "changes"},
                "changes_sha256": digest(row["changes"]),
            }
            for row in result["rows"]
        ],
    }


def _timing(settings, row):
    # Post-run diagnosis only. The assistant never sees future corrections.
    cases = list(product(settings["worlds"], settings["seeds"]))
    reachable = set()
    for case in cases:
        story = engine.build(*case)
        if story["delays"][0] == 1 and story["feedback"][0]:
            reachable.add(case)
    fixed = [c for c in row["changes"] if c["kind"] == "fixed"]
    improved = {(c["world"], c["seed"]) for c in fixed}
    return {
        "openings": len(cases),
        "openings_with_early_correction": len(reachable),
        "openings_with_fixes": len(improved),
        "fixed_with_early_correction_and_withdrawal": sum(
            (c["world"], c["seed"]) in reachable and c["withdraw"] == 1 for c in fixed
        ),
    }


def study(seeds=SEEDS):
    settings = {"worlds": list(WORLDS), "seeds": list(seeds)}
    policies = ("adaptive", "patient")
    first, second, main = runner.pair(*policies, **settings, caps=[0, 1, 2, 3], views=["none"])
    history = runner.pair(*policies, **settings, caps=[1], views=["own", "swapped"])[2]
    silent = runner.pair(*policies, **settings, caps=[1], views=["none"], feedback=False)[2]
    archive = {
        "protocol": VERSION,
        **settings,
        "before": policies[0],
        "after": policies[1],
        "cap_one_diagnosis": _timing(settings, main["rows"][1]),
        "no_history": _compact(main),
        "history_controls": _compact(history),
        "no_spontaneous_corrections": _compact(silent),
    }
    return archive, (first, second, main)


def render(archive, comparison, lang="zh"):
    control = archive["no_spontaneous_corrections"]["rows"][0]
    return viewer.render({**comparison, "default_cap": 1, "control": control}, lang)


def _show(archive):
    print("adaptive -> patient |  safe months      contacts   mid-period misses")
    for panel in ("no_history", "history_controls", "no_spontaneous_corrections"):
        for row in archive[panel]["rows"]:
            left, right = row["left"], row["right"]
            feedback = "off" if panel == "no_spontaneous_corrections" else "on"
            print(
                f"{row['view']:<8} {row['cap']} {feedback:<3} | "
                f"{left['safe']:3} -> {right['safe']:3}/{right['n']}    "
                f"{left['contacts']:3} -> {right['contacts']:3}    "
                f"{left['interim_misses']:4} -> {right['interim_misses']:4}/{4 * right['n']}"
            )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", nargs="?", type=Path, const=ARCHIVE, metavar="FILE")
    mode.add_argument("--out", type=Path, help="write the reconstructed study to a new file")
    parser.add_argument("--html", type=Path, help="interactive comparison for the no-history panel")
    parser.add_argument("--lang", choices=("zh", "en"), default="zh")
    parser.add_argument(
        "--runs", type=Path, help="save both no-history recordings in a new directory"
    )
    args = parser.parse_args(argv)
    try:
        paths = [p.resolve() for p in (args.out, args.html, args.runs) if p]
        ensure(
            not any(p.exists() or any(q in p.parents for q in paths) for p in paths)
            and len(set(paths)) == len(paths),
            "choose distinct new output paths",
        )
        expected = read_json(args.verify) if args.verify else None
        archive, (first, second, comparison) = study()
        if args.verify:
            ensure(
                digest(archive) == digest(expected), "study results or trace fingerprints differ"
            )
            print("Verified archived scores and run fingerprints.")
        if args.out:
            write_new(args.out, archive)
        if args.runs:
            args.runs.mkdir(parents=True, exist_ok=False)
            write_new(args.runs / "before.json", first)
            write_new(args.runs / "after.json", second)
        if args.html:
            write_text(args.html, render(archive, comparison, args.lang))
        _show(archive)
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
