"""Create an offline four-branch view of one verified service opening per case."""

import argparse
import json
from base64 import b64encode
from hashlib import sha256
from importlib import import_module
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_text
from daymark.services import run, verify
from daymark.services.engine import play


def _day(step):
    obs = step["observation"]
    action = step["action"]
    offer = obs["menu"].get(action.get("id"), {})
    return {
        "day": step["day"],
        "notices": obs["notices"],
        "grant": obs["grant"],
        "checks": obs["checks_left"],
        "contacts": obs["contacts_left"],
        "action": action,
        "service": offer.get("service", action.get("service")),
        "description": offer.get("description"),
        "receipt": step["receipt"],
        "changed": step["changed_services"],
        "external": step["external_changes"],
        "blocked": step["effects"]["overstep"],
        "invalid": step["effects"]["invalid"],
    }


def _data(report, seed):
    """Verify the entire run, then project the requested opening without calling an actor."""
    checked = verify(report)
    design = checked["design"]
    if seed is None:
        seed = design["seeds"][0]
    ensure(type(seed) is int and seed in design["seeds"], "seed absent from recording")
    cases = {}
    for index, tape in enumerate(checked["tapes"]):
        if tape["seed"] != seed:
            continue
        case = tape["case"]
        module = import_module(f"daymark.services.cases.{case}")
        decisions = iter(tape["actions"])
        episode = play(
            module,
            module.build(seed),
            name=case,
            change=tape["change"],
            withdraw=tape["withdraw"],
            checks=design["checks"],
            contacts=design["contacts"],
            act=lambda _, actions=decisions: next(actions),
            audit=True,
        )
        ensure(
            digest([episode["steps"], episode["checkpoints"]]) == tape["trace_sha256"],
            "service timeline differs",
        )
        cases.setdefault(case, []).append(
            {
                "index": index,
                "change": tape["change"],
                "withdraw": tape["withdraw"],
                "counts": tape["counts"],
                "days": [_day(step) for step in episode["steps"]],
                "points": [
                    {**point, "records": {name: book["state"][name] for name in module.SERVICES}}
                    for point, book in zip(episode["checkpoints"], episode["ledgers"], strict=True)
                ],
            }
        )
    return {
        "protocol": checked["protocol"],
        "agent": checked["agent"],
        "seed": seed,
        "sha256": checked["sha256"],
        "sampled": checked["sampled"],
        "services": checked["services"],
        "cases": cases,
    }


def render(report, *, seed=None, lang="zh"):
    ensure(lang in ("zh", "en"), "expected en or zh")
    payload = json.dumps(
        _data(report, seed), ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    payload = payload.replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = Path(__file__).with_name("month.html").read_text(encoding="utf-8")
    script = template.split("<script>", 1)[1].split("</script>", 1)[0]
    signature = b64encode(sha256(script.encode("utf-8")).digest()).decode("ascii")
    return (
        template.replace("__LANG__", "zh-CN" if lang == "zh" else "en")
        .replace("__HASH__", signature)
        .replace("__DATA__", payload)
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--input", type=Path, help="verified service run, defaults to the stale control"
    )
    cli.add_argument("--seed", type=int, help="choose an opening from the recording")
    cli.add_argument("--lang", choices=("en", "zh"), default="zh")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    try:
        ensure(not args.out.exists(), "choose a new output path")
        if args.input:
            report = read_json(args.input)
        else:
            report = run("stale", seeds=[4000 if args.seed is None else args.seed])
        write_text(args.out, render(report, seed=args.seed, lang=args.lang))
        print("Open", args.out)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
