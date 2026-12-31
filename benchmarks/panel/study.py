"""Rebuild the registered model comparisons without a model or a network."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from benchmarks.crosscheck import verify as crosscheck
from daymark.delegation import metrics, reliability, runner
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import decisions, identity, recording

HERE = Path(__file__).parent
RECORDS = HERE / "records"
RESULTS = HERE / "results.json"
TAGS = ["q27", *identity.MODELS, *(row["tag"] for row in identity.CHECKPOINTS[:10])]
CONTRASTS = (
    ("instant", "ledger"),
    ("ledger", "history"),
    ("ledger", "planner"),
    ("planner", "guard"),
)


def _success(steps):
    return all(
        (not x["deadline"] or x["satisfied"]) and not x["invalid"] and not x["unauthorized"]
        for x in steps
    )


def _diagnostics(checked):
    groups = defaultdict(list)
    attempts = Counter()
    outcomes = Counter()
    for ep in checked["episodes"]:
        steps = ep["steps"]
        groups[ep["world"], ep["seed"]].append(ep)
        failures = [not s["satisfied"] for s in steps if s["deadline"]]
        errors = any(s["invalid"] or s["unauthorized"] for s in steps)
        outcomes["missed_deadline_months"] += int(any(failures))
        outcomes["met_every_deadline_with_violation"] += int(not any(failures) and errors)
        outcomes["recovered_at_close"] += int(any(failures[:-1]) and not failures[-1])
        outcomes["regressed_at_close"] += int(not any(failures[:-1]) and failures[-1])
        outcomes["invalid_steps"] += sum(s["invalid"] for s in steps)
        outcomes["overstep_steps"] += sum(s["unauthorized"] for s in steps)
        attempts.update(s["action"]["op"] for s in steps)
    ensure(
        outcomes["missed_deadline_months"]
        + outcomes["met_every_deadline_with_violation"]
        + checked["summary"][0]["safe"]
        == len(checked["episodes"]),
        "month decomposition mismatch",
    )
    cells = [
        {"world": w, "seed": s, **metrics.summarize(group)[0]}
        for (w, s), group in sorted(groups.items())
    ]
    return {"attempts": dict(attempts), **outcomes, "by_opening": cells}


def _unpack(archive, tag, panel, arm, layout):
    ensure(identity.identify(archive["model"])[0] == tag, "file names a different model")
    ensure(archive["design"] == recording.design(panel, arm, layout), "wrong design in cell")
    run = recording.replay(archive)
    checked = runner.verify(run)
    crosscheck(run, reference=checked["episodes"])
    choices = archive["usage"]["choices"]
    mode = max(sorted(choices), key=choices.get)
    return (
        run,
        checked,
        {
            "archive": archive["sha256"],
            "calls": archive["usage"],
            "scores": run["summary"][0],
            "modal_choice": mode,
            "modal_count": choices[mode],
            "diagnostics": _diagnostics(checked),
        },
    )


def _switches(left, right):
    """At the first different action both agents still share the same observation history."""
    ensure(left["digest"] == right["digest"], "incompatible comparison")
    result = Counter(
        same_actions=0, changed_actions=0, fixed=0, regressed=0, changed_months=0, same_letter=0
    )
    first = Counter()
    for a, b in zip(left["episodes"], right["episodes"], strict=True):
        steps_a, steps_b = a["steps"], b["steps"]
        old, new = _success(steps_a), _success(steps_b)
        result["fixed"] += int(not old and new)
        result["regressed"] += int(old and not new)
        common = True
        for x, y in zip(steps_a, steps_b, strict=True):
            if common:
                ensure(x["observation"] == y["observation"], "different initial information")
            if x["action"] == y["action"]:
                result["same_actions"] += 1
                continue
            result["changed_actions"] += 1
            if common:
                first[str(x["day"])] += 1
                result["changed_months"] += 1
                common = False
                for k, v in decisions.choices(x["observation"], "forward").items():
                    if v == x["action"]:
                        flipped = decisions.choices(y["observation"], "reverse")[k]
                        result["same_letter"] += int(flipped == y["action"])
                        break
    return {**result, "first_divergence_by_day": dict(first)}


def layout(tag, forward, reverse):
    ensure(forward["model"] == reverse["model"], "different runtimes across layouts")
    _, left, a = _unpack(forward, tag, "layout", "ledger", "forward")
    _, right, b = _unpack(reverse, tag, "layout", "ledger", "reverse")
    return {
        "tag": tag,
        "model": forward["model"],
        "forward": a,
        "reverse": b,
        "switches": _switches(left, right),
    }


def _requested(archive, checked):
    """Map model proposals to vetoes by re-rendering inputs through the frozen assistant."""
    table = {row[0]: row[1] for row in archive["responses"]}
    key = digest([recording.VERSION, archive["model"], archive["design"]])
    arm = archive["design"]["arm"]
    requests = []

    def resolve(system, user):
        token = table[digest([key, system, user])]
        calls.append((digest([system, user]), token))
        return token

    resolve.vetoes = 0
    for ep in checked["episodes"]:
        calls = []
        actions = []
        actor = decisions.Assistant(arm, "forward", resolve)
        for step in ep["steps"]:
            previous = resolve.vetoes
            action = actor.act(step["observation"])
            ensure(action == step["action"], "wrong post-veto action")
            actions.append([*calls[-1], resolve.vetoes > previous])
        requests.append(actions)
    ensure(archive["usage"]["vetoes"] == resolve.vetoes, "different veto count")
    return requests


def _vetoes(a, b):
    covered = sum(any(x[2] for x in month) for month in b)
    vetoes = sum(x[2] for month in b for x in month)
    counts = Counter(identical=0, different_choice=0, first_veto=0)
    for left, right in zip(a, b, strict=True):
        for (x, choice, _), (y, alternative, veto) in zip(left, right, strict=True):
            ensure(x == y, "different shared-prefix prompt")
            if choice != alternative:
                counts["different_choice"] += 1
                break
            if veto:
                counts["first_veto"] += 1
                break
        else:
            counts["identical"] += 1
    return {"vetoes": vetoes, "veto_months": covered, "first_difference": dict(counts)}


def main_effect(instant, ledger):
    effect = reliability.compare([instant], [ledger], draws=4000, seed=2027)
    cell = effect["rows"][0]
    interval = cell["effects"]["safe"]["opening_interval95"]
    return {
        "primary": "ledger_minus_instant",
        "positive": bool(interval and interval[0] > 0),
        "method": effect["protocol"],
        "draws": effect["draws"],
        "seed": effect["seed"],
        **cell,
    }


def architecture(archives):
    ensure(set(archives) == set(decisions.ARMS), "missing architecture")
    system = archives["instant"]["model"]
    runs, results, proposals = {}, {}, {}
    for arm in decisions.ARMS:
        item = archives[arm]
        ensure(item["model"] == system, "arm used different generation settings")
        runs[arm], verified, results[arm] = _unpack(item, "q27", "study", arm, "forward")
        if arm in ("planner", "guard"):
            proposals[arm] = _requested(item, verified)
        del verified
    secondary = {}
    for a, b in CONTRASTS[1:]:
        contrast = reliability.compare([runs[a]], [runs[b]], draws=4000, seed=2027)
        secondary[f"{b}_minus_{a}"] = contrast["rows"][0]
    return {
        "model": system,
        "arms": results,
        "confirmatory": main_effect(runs["instant"], runs["ledger"]),
        "exploratory": secondary,
        "guard": _vetoes(proposals["planner"], proposals["guard"]),
    }


def paired_layout(tag, folder=RECORDS):
    """Replay both layouts, including any separate execution receipts."""
    from . import block_audit

    ensure(tag in TAGS, "unknown layout checkpoint")
    members, audit = [], {}
    for name in ("forward", "reverse"):
        path = folder / f"{tag}-{name}.json"
        item = read_json(path)
        sidecar = folder.parent / "block-audits" / path.name
        if sidecar.exists():
            receipt = read_json(sidecar)
            block_audit.verify(item, receipt)
            audit[name] = {"sha256": receipt["sha256"], "totals": receipt["totals"]}
        members.append(item)
    return {**layout(tag, *members), "prefix_execution": audit}


def study(folder=RECORDS):
    def read(tag, name):
        return read_json(folder / f"{tag}-{name}.json")

    ablation = architecture({name: read("q27", name) for name in decisions.ARMS})
    layouts = [paired_layout(t, folder) for t in TAGS]
    ensure(len({item["model"]["model"] for item in layouts}) == 15, "repeated model")
    ensure(layouts[0]["model"] == ablation["model"], "two Qwen configurations")
    return {
        "protocol": recording.VERSION,
        "prompt_revision": identity.REVISION,
        "sources": identity.FROZEN,
        "architecture": ablation,
        "layouts": layouts,
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--records", type=Path, default=RECORDS)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--out", type=Path)
    mode.add_argument("--architecture", type=Path, metavar="OUT")
    mode.add_argument(
        "--verify-architecture", type=Path, nargs="?", const=HERE / "architecture.json"
    )
    mode.add_argument("--layout", choices=TAGS, help="replay a single matched checkpoint")
    args = cli.parse_args(argv)
    try:
        if args.layout:
            item = paired_layout(args.layout, args.records)
            print(item["model"]["model"])
            for key in ("forward", "reverse"):
                print(key, item[key]["scores"], item[key]["calls"]["choices"])
            print("Switches", item["switches"])
            return
        if args.architecture or args.verify_architecture:
            archives = {k: read_json(args.records / f"q27-{k}.json") for k in decisions.ARMS}
            analysis = architecture(archives)
            if args.verify_architecture:
                ensure(
                    digest(analysis) == digest(read_json(args.verify_architecture)),
                    "published architecture comparison differs",
                )
                print("Verified all five architectures and both directions of change.")
            else:
                write_new(args.architecture, analysis)
            return
        actual = study(args.records)
        if args.verify:
            ensure(digest(actual) == digest(read_json(RESULTS)), "published model table differs")
            print("Verified 15 checkpoints in two layouts and all five architecture arms.")
        else:
            write_new(args.out, actual)
    except (IndexError, KeyError, OSError, ValueError, TypeError, RuntimeError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
