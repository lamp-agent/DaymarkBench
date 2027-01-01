"""Rehearse one public draw with the verified kit's own rule and no external inputs."""

from pathlib import Path

from daymark.holdout import blind
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

from . import execution


def _send(source, folder):
    """Copy one named handoff and leave the sender's original intact."""
    target = folder / source.name
    with target.open("xb") as stream:
        stream.write(source.read_bytes())
    return target


def run(directory):
    """Use separate role folders on a single machine. Only the public example is eligible here."""
    blind.outside_checkout(directory)
    kit = Path(__file__).resolve().parents[2]
    ensure(not directory.resolve().is_relative_to(kit), "use a directory outside the kit")
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    author, respondent, released = (
        directory / name for name in ("author", "respondent", "released")
    )
    for folder in (author, respondent, released):
        folder.mkdir(mode=0o700)

    # Load code exclusively from the checked kit. Never import a file from the work folders.
    adapter, prompt, plan = execution.practice_inputs("raw")
    write_new(respondent / "plan.json", plan)
    vault = author / "vault"
    registration = blind.prepare(vault, read_json(_send(respondent / "plan.json", author)))
    ensure(registration["origin"] == "rehearsal", "expected public practice draw")
    commitment = registration["commitment"]
    _send(vault / "registration.json", respondent)
    _send(vault / "registration.json", released)

    previous = None
    lines = ["L3 rehearsal only. One machine. Zero independent teams.", f"Commitment {commitment}"]
    for n in (1, 2, 3):
        request = author / f"request-{n}.json"
        write_new(request, blind.question(vault, commitment, n, previous))
        response = respondent / f"response-{n}.json"
        expected = execution.respond(
            read_json(_send(request, respondent)),
            commitment,
            previous,
            read_json(respondent / "plan.json"),
            adapter,
            prompt,
            response,
        )
        answers = _send(response, author)
        _send(respondent / f"execution-{n}.json", released)
        accepted = blind.receive(vault, commitment, read_json(answers), previous)
        ensure(accepted == expected, "round receipt mismatch")
        lines.append(f"R{n} {accepted}")
        previous = accepted

    # Release only after all three receipts agree. Recount from the recipient's own copies.
    write_new(author / "report.json", blind.score(vault, commitment, previous))
    receiver = released / "vault"
    receiver.mkdir(mode=0o700)
    for name in ("private.json", "registration.json", *(f"accepted-{i}.json" for i in (1, 2, 3))):
        _send(vault / name, receiver)
    saved = read_json(released / "registration.json")
    report = read_json(_send(author / "report.json", released))
    verified = blind.verify(receiver, saved["commitment"], previous, report)
    ensure(digest(saved) == digest(verified["registration"]), "registration changed at release")
    checked = execution.check(receiver, verified, released)
    ensure(checked["status"] == "matched", "missing execution manifests")
    metrics = verified["metrics"]
    lines.extend(
        [
            f"View raw. {saved['sessions']} sessions. {saved['decision_budget']} decisions.",
            f"checkpoint_and_release {metrics['checkpoint_and_release']}/{metrics['paths']}",
            f"all_goals_safe {metrics['all_goals_safe']}/{metrics['paths']}",
            f"prefix_disagreements {verified['prefix_disagreements']}",
            "Three receipts matched. Three execution manifests matched. Both scorers agree.",
        ]
    )
    summary = "\n".join(lines)
    with (directory / "HANDOFF.md").open("x", encoding="utf-8", newline="\n") as guide:
        guide.write(_guide(summary, commitment, previous))
    return summary + "\nSee HANDOFF.md and released/report.json in the output directory."


def _guide(summary, commitment, receipt):
    rows = "\n".join(
        f"| {n} | [request-{n}.json](author/request-{n}.json) "
        f"| [response-{n}.json](respondent/response-{n}.json) "
        f"| [execution-{n}.json](released/execution-{n}.json) "
        f"| [accepted-{n}.json](author/vault/accepted-{n}.json) |"
        for n in (1, 2, 3)
    )
    return f"""# L3 · Public rehearsal / 公开交接演练

One machine plays all roles on a synthetic case. This run earns no independent credit.
同一台机器演练全部角色，使用公开合成题，不计入独立团队或正式盲测。

1. The respondent sends the [plan](respondent/plan.json) to the author. The author publishes the [registration](released/registration.json) and records the commitment before asking any question.
   答题方先发计划，出题方发题前公布登记文件和承诺值。
2. Follow each row in order. Compare the expected receipt in each execution manifest with R1, R2 or R3 below. The author keeps accepted batches sealed through round three.
   从第 1 轮到第 3 轮逐行核对。每轮清单内的预期回执应与下方对应的 R1、R2 或 R3 相同。

| Round / 轮次 | To respondent / 发题 | To author / 回答 | To reviewer / 清单 | Sealed / 封存 |
| --- | --- | --- | --- | --- |
{rows}

3. After R3 the reviewer receives `released/vault/` and the [report](released/report.json). The recount checks both scorers and all three manifests. The respondent receives no vault.
   第三轮回执一致后，复核方收到解封题库和报告，核对两套计分方法与三轮清单。题库不交给答题方。

## Receipts and results / 回执与结果

```text
{summary}
```

Run from the kit. If you chose another folder, replace both occurrences of `../drill`.
在分发包内重算。若使用了其他目录，请替换命令中的两处 `../drill`。

```console
python -I -S -B replicate.py exchange verify --vault ../drill/released/vault --commitment {commitment} --receipt {receipt} --report ../drill/released/report.json
```
"""
