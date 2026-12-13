"""Run the four Digest displays using only selected letters. No model runtime required."""

from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import engine, layout, layout_results, layout_run, models, regret, study

VERSION = "digest-choices-v1"


class _Pending(Exception):
    """Stop one simulated case before any unobserved choice is applied."""


def _requests(pending):
    return {
        "protocol": VERSION,
        "kind": "requests",
        "requests": [pending[k] for k in sorted(pending)],
    }


def step(answers):
    """Generate the next unresolved prompts from all answers so far or score a complete run."""
    ensure(type(answers) is dict, "expected a prompt digest to answer map")
    pending = {}
    seen = set()

    def resolve(history, cell, calls):
        menu = layout.menu(history, cell)
        if len(menu) == 1:
            return menu[0][0]
        prompt = layout.render(history, cell)
        key = sha256(prompt.encode()).hexdigest()
        decode = {label: action for action, label in menu}
        if key not in answers:
            pending[key] = {"id": key, "prompt": prompt, "allowed": sorted(decode)}
            raise _Pending
        letter = answers[key]
        ensure(type(letter) is str and letter in decode, f"expected one offered letter for {key}")
        seen.add(key)
        calls.add(key)
        return decode[letter]

    histories = layout.panel()
    ensure(digest(histories) == layout_run.PANEL_HASH, "layout panel changed")
    nodes = []
    panel_calls = set()
    for h in histories:
        actions = {}
        for cell in layout.CELLS:
            try:
                actions[cell] = resolve(h, cell, panel_calls)
            except _Pending:
                pass
        nodes.append({"actions": actions})
    if pending:
        ensure(len(seen) == len(answers), "unknown or premature answer")
        return _requests(pending)
    ensure(len(panel_calls) == 164, "wrong number of fixed prompts")

    def rollout(cell):
        calls = set()
        runs = []
        for case in engine.CASES:
            try:
                runs.append(engine.play(case, 2, lambda h: resolve(h, cell, calls)))
            except _Pending:
                # Each case can request only its next public decision.
                continue
        if len(runs) == len(engine.CASES):
            return {
                "tapes": study.tapes(runs),
                "summary": study.summarize(runs),
                "calls": len(calls),
            }

    arms = {cell: rollout(cell) for cell in layout.CELLS}
    ensure(len(seen) == len(answers), "unused or unreachable answer")
    if pending:
        return _requests(pending)
    # Nothing below this point is ever returned as part of a model request.
    pairs = list(zip(layout_results.reference(), nodes, strict=True))
    for name, arm in arms.items():
        check = regret.audit(arm["tapes"])
        ensure(sum(check["lost"]) == 22 - arm["summary"]["success"], "bad closed-loop losses")
        arm.update(
            layout_results.fixed_scores(name, pairs),
            paired=models.paired(arms["base"], arm),
            first=arm["tapes"][0][0],
            lost=check["lost"],
        )
    data = {
        "protocol": VERSION,
        "kind": "result",
        "answers": dict(sorted(answers.items())),
        **layout_results.display(pairs),
        "arms": arms,
    }
    return {**data, "sha256": digest(data)}


def collect(choose):
    """Pass only the rendered text to a trusted, stateless single-prompt callback."""
    answers = {}
    while True:
        batch = step(answers)
        if batch["kind"] == "result":
            return batch
        for item in batch["requests"]:
            value = choose(item["prompt"])
            ensure(type(value) is str and value in item["allowed"], "invalid model response")
            answers[item["id"]] = value


def verify(result):
    ensure(type(result) is dict and result.get("kind") == "result", "expected a complete run")
    rebuilt = step(result.get("answers"))
    ensure(digest(result) == digest(rebuilt), "choice replay mismatch")
    return rebuilt


def _control(name, text):
    if name == "schedule":
        from examples.digest_letters import choose

        return choose(text)
    if name == "letter":
        return "A"
    menu = text.rsplit("Mechanically available actions (obey the grant):\n", 1)[1]
    lines = menu.split("<|im_end|>", 1)[0].splitlines()
    if name == "first":
        return lines[0][0]
    return next(line[0] for line in lines if line[3:] == "wait")


def from_archive(data):
    """Project a verified CPU run to the four single displays, discarding logits and mean."""
    data = layout_run.verify(data)

    def choose(text):
        record = data["records"][sha256(text.encode()).hexdigest()]
        menu = text.rsplit("Mechanically available actions (obey the grant):\n", 1)[1]
        lines = menu.split("<|im_end|>", 1)[0].splitlines()
        # The semantic order is fixed even when rows are shuffled.
        from .prompt import DESCRIPTIONS, LETTERS

        canonical = sorted(lines, key=lambda line: DESCRIPTIONS.index(line[3:]))
        return max(canonical, key=lambda line: record["scores"][LETTERS.index(line[0])])[0]

    result = collect(choose)
    for cell, arm in result["arms"].items():
        original = data["arms"][cell]
        ensure(all(arm[k] == original[k] for k in ("tapes", "summary", "calls")), "rollout differs")
        ensure(
            arm["actions"] == [n["actions"][cell] for n in data["panel"]], "fixed actions differ"
        )
    return result


def main(argv=None):
    cli = ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--answers", type=Path, help="all responses so far, keyed by prompt digest")
    mode.add_argument("--control", choices=("letter", "first", "wait", "schedule"))
    mode.add_argument("--from-archive", type=Path)
    mode.add_argument("--verify", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.verify:
            ensure(not args.out, "verification takes only a report")
            data = verify(read_json(args.verify))
        else:
            ensure(args.out and not args.out.exists(), "provide a new --out path")
            if args.control:
                data = collect(lambda p: _control(args.control, p))
            elif args.from_archive:
                data = from_archive(read_json(args.from_archive))
            else:
                data = step(read_json(args.answers) if args.answers else {})
            write_new(args.out, data)
        if data["kind"] == "requests":
            print(len(data["requests"]), "unanswered prompts")
        else:
            print(len(data["answers"]), "prompts", data["conflict"])
            for name, arm in data["arms"].items():
                print(name, arm["summary"]["success"], "safe completions")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
