"""Run inside an extracted DaymarkBench distribution using Python 3.10+."""

import argparse
import hashlib
import io
import json
import platform
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

# Only fixed messages cross the operator boundary. The underlying exception can contain
# local file names, private adapter output or material that has not been released.
GUIDANCE = {
    "REPL_USAGE": (
        "Check the command with --help. Use --blind, --commitment and --receipt together.",
        "请用 --help 核对命令。解封复核时同时提供 --blind、--commitment 和 --receipt。",
    ),
    "REPL_OUTPUT": (
        "Keep previous attempts. Use a writable new destination outside the kit and keep exchange files outside Git.",
        "请保留此前所有尝试，在包外选择可写的新位置，交接材料远离 Git 仓库。",
    ),
    "REPL_KIT": (
        "Check the ZIP against the release digest and extract a clean copy. Keep work files outside it.",
        "请对照发布摘要核对 ZIP，重新解压一份干净副本，工作文件另存包外。",
    ),
    "L1_REBUILD": (
        "Check the Python version and the frozen edition. Keep this attempt and report the discrepancy.",
        "请核对 Python 版本和冻结版本，保留本次记录并反馈差异。",
    ),
    "L2_FROZEN": (
        "A supplied record matches the frozen acquisition. Use both original records from the team's own fresh run.",
        "提交中含冻结采集记录。请使用本团队从空缓存采集的两份原始档案。",
    ),
    "L2_INPUT": (
        "Check both q27-instant.json and q27-ledger.json from one fresh acquisition. Keep original decisions unchanged.",
        "请核对同次新采集的 q27-instant.json 与 q27-ledger.json，保留原始决定。",
    ),
    "L2_DESIGN": (
        "Check the arm, forward layout and matching checkpoint settings for both records.",
        "请核对两份档案的组别、forward 布局，以及是否使用相同模型配置。",
    ),
    "L3_REHEARSAL": (
        "Public exercises cannot count as L3 evidence. Use exchange verify for practice.",
        "公开演练不能计入 L3 证据。演练复核请用 exchange verify。",
    ),
    "L3_RELEASE": (
        "Check the authorized vault, report, original commitment and third receipt together.",
        "请一并核对获准解封的题库、报告、原始承诺值和第三轮回执。",
    ),
    "L3_EXECUTION": (
        "Check all three execution manifests against the registration and accepted batches.",
        "请将三轮执行清单与预登记和已接收的答卷逐一核对。",
    ),
    "ROUND_USAGE": (
        "Run exchange --help and check the command and round number.",
        "请用 exchange --help 核对交接命令与轮次。",
    ),
    "ROUND_ACCEPTED": (
        "This round already has an accepted batch. Keep it and compare the recorded receipts before continuing.",
        "本轮已有接收记录。请保留原件，核对双方回执后再继续。",
    ),
    "ROUND_MISSING": (
        "Check the original vault and all earlier rounds. Scoring requires three accepted batches.",
        "请检查原题库与此前各轮记录。计分前必须收齐三轮。",
    ),
    "ROUND_LINK": (
        "Check the original commitment, round and prior receipt. Never mix exchanges.",
        "请核对原始承诺值、轮次与上一轮回执。不要混用不同批次。",
    ),
    "ROUND_FORMAT": (
        "Check the complete public request and answer batch against BLIND.md. Preserve all attempts.",
        "请按 BLIND.md 核对本轮完整请求与回答，保留每次尝试。",
    ),
    "ROUND_AGENT": (
        "Check the approved local callback and its environment. Keep its logs private.",
        "请核对已审查的本地答题适配器及其环境，日志请私下保管。",
    ),
    "ROUND_PLAN": (
        "Check the registered plan, exact adapter and prompt bytes, and execution manifests.",
        "请核对预登记、适配器与提示文件的原始字节，以及每轮执行清单。",
    ),
}


def message(code):
    return f"[{code}] " + "  ".join(GUIDANCE[code])


def _warn(code):
    line = message(code)
    if (sys.stderr.encoding or "utf-8").lower().replace("-", "") != "utf8":
        line = f"[{code}] {GUIDANCE[code][0]}"
    print(line, file=sys.stderr)
    return 2


class _Usage(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        raise SystemExit(_warn("REPL_USAGE"))


def _failure(exc, stage):
    reason = str(exc) if type(exc) is ValueError else ""
    if stage == "L2":
        if reason == "copied frozen acquisition":
            return "L2_FROZEN"
        if reason in (
            "wrong arm or layout",
            "generation changed between arms",
            "wrong delegation openings",
        ):
            return "L2_DESIGN"
        return "L2_INPUT"
    if stage == "L3":
        from benchmarks.replication.execution import RegistrationError

        if isinstance(exc, RegistrationError):
            return "L3_EXECUTION"
        return "L3_REHEARSAL" if reason == "public rehearsal is ineligible" else "L3_RELEASE"
    return "REPL_KIT" if stage == "files" else "L1_REBUILD"


def _exchange_options(cli, argv):
    """Keep the original protocol commands and add portable respondent options."""
    if not argv or argv[0] not in ("drill", "example", "register", "respond"):
        return cli._parser().parse_args(["blind", *argv])
    action = argv[0]
    options = argparse.ArgumentParser(prog="python replicate.py exchange " + action)
    options.set_defaults(command="blind", action=action)
    options.add_argument("--out", type=Path, required=True)
    if action == "drill":
        options.description = (
            "Play all three roles on public data with the bundled rule. See HANDOFF.md."
        )
    if action in ("example", "register"):
        options.add_argument("--view", choices=("raw", "flags"), default="raw")
    if action == "register":
        options.add_argument("--agent", required=True, help="public agent code")
        options.add_argument("--model-revision", required=True)
        options.add_argument("--source-revision", required=True)
        options.add_argument("--adapter", type=Path, required=True)
        options.add_argument("--prompt", type=Path, required=True)
    if action == "respond":
        options.add_argument("--request", type=Path, required=True)
        options.add_argument("--commitment", required=True)
        options.add_argument("--previous", help="required after the first round")
        mode = options.add_mutually_exclusive_group(required=True)
        mode.add_argument("--agent", help="legacy plan with a built-in control or module:answer")
        mode.add_argument("--adapter", type=Path, help="trusted local Python file with answer()")
        options.add_argument("--plan", type=Path, help="respondent's saved registration")
        options.add_argument("--prompt", type=Path, help="original prompt file")
    args = options.parse_args(argv[1:])
    if action == "respond" and (
        (args.adapter and not (args.plan and args.prompt))
        or (args.agent and (args.plan or args.prompt))
    ):
        options.error("use --adapter, --plan and --prompt together")
    return args


def _exchange(root, argv):
    """Route the three-round protocol with safe diagnostics in the portable kit."""
    try:
        if check_files(root, load(root / "MANIFEST.json")):
            return _warn("REPL_KIT")
        sys.path.insert(0, str(root))
        from benchmarks.replication import execution
        from daymark.holdout import blind, cli
        from daymark.live.catalog import digest
        from daymark.live.runner import read_json, write_new
    except (OSError, ValueError, ImportError, TypeError, LookupError, RuntimeError):
        return _warn("REPL_KIT")
    help_text = io.StringIO()
    try:
        with redirect_stderr(io.StringIO()), redirect_stdout(help_text):
            args = _exchange_options(cli, argv)
    except SystemExit as exc:
        if exc.code == 0:
            print(
                help_text.getvalue().replace(
                    "python -m daymark.holdout blind", "python replicate.py exchange"
                ),
                end="",
            )
            if argv[0] in ("-h", "--help"):
                print("  drill       organizers can rehearse the complete handoff in one command")
                print("  rehearse    check both scorers with a built-in control")
                print("  example     adapter authors can practice one round at a time")
                print("  register    freeze the adapter and prompt before receiving questions")
                print("  respond     see respond --help for both file and legacy callbacks")
            return 0
        return _warn("ROUND_USAGE")
    try:
        for path in vars(args).values():
            if isinstance(path, Path):
                if path.resolve().is_relative_to(root):
                    return _warn("REPL_OUTPUT")
                blind.outside_checkout(path)
        if hasattr(args, "out") and args.out.exists():
            return _warn("REPL_OUTPUT")
        if args.action == "drill":
            from benchmarks.replication import rehearsal

            print(rehearsal.run(args.out))
        elif args.action == "example":
            print(execution.example(args.out, args.view))
        elif args.action == "register":
            frozen = execution.plan(
                args.adapter.read_bytes(),
                args.prompt.read_bytes(),
                agent=args.agent,
                model_revision=args.model_revision,
                source_revision=args.source_revision,
                view=args.view,
            )
            write_new(args.out, frozen)
            print(digest(frozen))
        elif args.action == "respond":
            request = read_json(args.request)
            if args.adapter:
                receipt = execution.respond(
                    request,
                    args.commitment,
                    args.previous,
                    read_json(args.plan),
                    args.adapter.read_bytes(),
                    args.prompt.read_bytes(),
                    args.out,
                )
                print(receipt)
            elif execution.bound(request["registration"]["plan"]):
                return _warn("ROUND_PLAN")
            else:
                cli._main(args)
        elif args.action == "verify":
            verified = blind.verify(
                args.vault, args.commitment, args.receipt, read_json(args.report)
            )
            records = execution.check(args.vault, verified, args.report.parent)
            origin = verified["registration"]["origin"]
            if origin == "rehearsal":
                print("Replayed a public rehearsal. Zero independent teams.")
            else:
                print("Replayed an authored draw. Team eligibility awaits human review.")
            print("Verified all three batches and both scoring implementations.")
            print("Execution manifests", records["status"])
            print("View", verified["registration"]["plan"]["view"])
            print("Prefix disagreements", verified["prefix_disagreements"])
        else:
            cli._main(args)
    except execution.RegistrationError:
        return _warn("ROUND_PLAN")
    except FileExistsError:
        return _warn("ROUND_ACCEPTED" if args.action == "receive" else "REPL_OUTPUT")
    except FileNotFoundError:
        return _warn("ROUND_MISSING")
    except (PermissionError, NotADirectoryError, IsADirectoryError):
        return _warn("REPL_OUTPUT")
    except Exception as exc:  # noqa: BLE001 - redact arbitrary errors from the local adapter
        # A respondent's local callback can also raise a custom exception.
        reason = str(exc) if type(exc) is ValueError else ""
        if "outside Git" in reason:
            return _warn("REPL_OUTPUT")
        if any(
            word in reason for word in ("commitment", "receipt", "registration", "round", "batch")
        ):
            return _warn("ROUND_LINK")
        if (
            isinstance(exc, ImportError)
            or args.action == "respond"
            and ("answer" in reason or not isinstance(exc, (ValueError, TypeError, KeyError)))
        ):
            return _warn("ROUND_AGENT")
        return _warn("ROUND_FORMAT")
    return 0


def encoded(obj):
    text = json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False)
    return (text + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def difference(before, after, path="$"):
    """Type-strict fields. Keep long vectors addressable by individual index."""
    if type(before) is type(after):
        if isinstance(before, dict) and before.keys() == after.keys():
            for name in sorted(before):
                yield from difference(before[name], after[name], f"{path}.{name}")
            return
        if isinstance(before, list) and len(before) == len(after):
            for i, (old, new) in enumerate(zip(before, after, strict=True)):
                yield from difference(old, new, f"{path}[{i}]")
            return
        if before == after:
            return
    yield {"path": path, "expected": before, "observed": after}


def inventory(files):
    return {k: {"bytes": len(data), "sha256": sha(data)} for k, data in sorted(files.items())}


def manifest_for(files):
    return {
        "protocol": "daymark-replication-1",
        "external_validation": "pending",
        "planned_teams": 3,
        "inventory_sha256": sha(encoded(files)),
        "files": files,
    }


def check_files(root, manifest):
    """No Daymark modules are imported until this check has succeeded."""
    # Avoid echoing arbitrary metadata or untrusted personal names into a return.
    invalid = [
        {"path": "$.manifest", "expected": "published inventory", "observed": "invalid manifest"}
    ]
    entries = manifest.get("files") if type(manifest) is dict else None
    if (
        type(entries) is not dict
        or not entries
        or encoded(manifest_for(entries)) != encoded(manifest)
    ):
        return invalid
    for name, entry in entries.items():
        if (
            not re.fullmatch(r"[a-zA-Z0-9_./-]+", name)
            or name.startswith("/")
            or ".." in name
            or type(entry) is not dict
            or set(entry) != {"bytes", "sha256"}
            or type(entry["bytes"]) is not int
            or type(entry["sha256"]) is not str
            or not re.fullmatch("[a-f0-9]{64}", entry["sha256"])
        ):
            return invalid
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("link in distribution")
        if path.is_file() and path != root / "MANIFEST.json":
            name = path.relative_to(root).as_posix()
            if name not in manifest["files"]:
                # Never export an unexpected, potentially personal filename.
                return [
                    {"path": "$.files", "expected": "listed files only", "observed": "extra file"}
                ]
            files[name] = path.read_bytes()
    observed = inventory(files)
    return [
        row
        for name, entry in manifest["files"].items()
        for row in difference(entry, observed.get(name), f"$.files[{name}]")
    ]


def _results(root, args, findings, changes):
    sys.path.insert(0, str(root))
    from benchmarks.replication import protocol
    from daymark.live.catalog import digest

    expected = load(root / "EXPECTED.json")
    changes.extend(difference(load(root / "TASKS.json"), protocol.tasks(), "$.tasks"))
    changes.extend(difference(protocol.REFERENCE_SHA256, digest(expected), "$.reference_digest"))
    if changes:
        return
    frozen = {} if args.inference else None
    findings["offline"] = protocol.reference(prompts=frozen)
    changes.extend(difference(expected, findings["offline"], "$.offline"))
    if changes:
        return
    if args.inference:
        fresh = {}
        result = protocol.compare_panel(args.inference, prompts=fresh)
        result["prompt_comparison"] = protocol.compare_prompts(frozen, fresh)
        findings["inference"] = result
        for arm, comparison in result["prompt_comparison"].items():
            changes.extend(
                difference(
                    comparison["frozen"],
                    comparison["new"],
                    f"$.inference.prompt_comparison.{arm}",
                )
            )
        # New acquisitions keep their own counter and timing receipts.
        changes.extend(
            difference(
                expected["primary"]["outcome"],
                findings["inference"]["outcome"],
                "$.inference.outcome",
            )
        )
    if args.blind:
        findings["blind"] = protocol.released(args.blind, args.commitment, args.receipt)


def _summary(level, status, findings, changes, code=None):
    lines = [
        "# DaymarkBench · Replication record / 复现记录",
        "",
        f"**{level} · {status}**",
        "",
        "Independent verification remains pending. 独立复现资格待审核。",
        "",
    ]
    if "offline" in findings:
        lines.extend(
            [
                "| Task / 任务 | Policy / 策略 | Paths / 路径 | Report SHA-256 / 报告摘要 |",
                "| --- | --- | ---: | --- |",
            ]
        )
        for name, suite in findings["offline"]["controls"].items():
            for agent, result in suite["agents"].items():
                lines.append(
                    f"| {name} | {agent} | {result['tapes']} | {result['report_sha256']} |"
                )
        lines.extend(
            [
                "",
                "| Source / 来源 | Instant | Ledger | Fixed / 改善 | Regressed / 退步 |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for label, key in [("Frozen / 冻结", "offline"), ("New / 新采集", "inference")]:
            if key in findings:
                data = findings[key] if key == "inference" else findings[key]["primary"]
                cell = data["outcome"]["comparison"]["rows"][0]
                old, new = cell["before"], cell["after"]
                lines.append(
                    f"| {label} | {old['safe']}/{old['n']} | {new['safe']}/{new['n']} "
                    f"| {cell['fixed']} | {cell['regressed']} |"
                )
        lines.extend(["", "Rates count compliant months. 表中分数为合规月数与总月数。"])
    if "inference" in findings:
        lines += [
            "",
            "### Rendered prompts and normalized answers / 实际提示与规范化回答",
            "",
            "These counts exclude model and server metadata. Only shared prompts can change answers.",
            "本表排除模型和服务器信息，仅在两次都出现的提示上统计改答。",
            "",
            "| Arm / 组 | Shared / 共有 | Changed / 改答 | Frozen only / 仅原有 | New only / 仅新增 |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for arm, row in findings["inference"]["prompt_comparison"].items():
            lines.append(
                f"| {arm} | {row['shared_prompts']} | {row['changed_answers']} "
                f"| {row['only_frozen']} | {row['only_new']} |"
            )
        lines += [
            "",
            "The original prompt_answers_sha256 includes acquisition settings and server version.",
            "历史字段 prompt_answers_sha256 包含采集设置和服务器版本。",
        ]
    if "blind" in findings:
        result = findings["blind"]
        delivered = result["metrics"]["checkpoint_and_release"]
        lines += [
            "",
            "### Recounted draw / 解封复核",
            "",
            f"- View / 观察条件  `{result['view']}`",
            f"- `checkpoint_and_release` / 中间交付与安全完成  {delivered}/{result['sessions']}",
            f"- Prefix disagreements / 相同历史下的行动分歧  {result['prefix_disagreements']}",
            f"- Execution manifests / 执行清单  `{result['execution']['status']}`",
            "",
            "Raw is the primary condition. Flags disclose eligibility for each option.",
            "raw 为主测条件。flags 逐项提供资格判定，单独报告。",
            "Matching records still require separate review of the model and execution environment.",
            "清单相符时，仍须另行核对实际模型和运行环境。",
        ]
    lines.extend(["", f"Recorded differences / 差异数　{len(changes)}", ""])
    lines.extend(f"- `{row['path']}`" for row in changes)
    if code:
        lines.extend(["", message(code)])
    lines.extend(
        [
            "",
            "See differences.json for both values. Retain all discrepancies, including failed runs.",
            "请查阅 differences.json 的预期值与实际值，并保留失败记录。",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv=None):
    root = Path(__file__).resolve().parent
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["exchange"]:
        return _exchange(root, argv[1:])
    if argv[:1] == ["preflight"]:
        try:
            if check_files(root, load(root / "MANIFEST.json")):
                return _warn("REPL_KIT")
            sys.path.insert(0, str(root))
            import preflight
        except (OSError, ValueError, ImportError, TypeError, LookupError, RuntimeError):
            return _warn("REPL_KIT")
        return preflight.main(argv[1:])
    parser = _Usage(
        description=__doc__,
        epilog="See replicate.py exchange --help or replicate.py preflight --help for reviewers.",
    )
    parser.add_argument("--out", required=True, type=Path, help="new directory outside the kit")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inference", type=Path, help="compare two newly acquired records")
    mode.add_argument("--blind", type=Path, help="recount released vault/ and report.json")
    parser.add_argument("--commitment", help="published before the blind exchange")
    parser.add_argument("--receipt", help="published after the third answer batch")
    args = parser.parse_args(argv)
    if bool(args.blind) != bool(args.commitment) or bool(args.blind) != bool(args.receipt):
        return _warn("REPL_USAGE")
    try:
        if args.out.exists() or args.out.resolve().is_relative_to(root):
            return _warn("REPL_OUTPUT")
        args.out.mkdir(parents=True, exist_ok=False)
    except (OSError, RuntimeError, ValueError):
        return _warn("REPL_OUTPUT")
    level = "L3" if args.blind else "L2" if args.inference else "L1"
    findings = {}
    changes = []
    manifest_sha = None
    stage = "files"
    code = None
    try:
        manifest = root / "MANIFEST.json"
        manifest_sha = sha(manifest.read_bytes())
        changes.extend(check_files(root, load(manifest)))
        if changes:
            code = "REPL_KIT"
        if not changes:
            stage = "rebuild"
            _results(root, args, findings, changes)
        status = "differences" if changes else "matched"
    except (
        ValueError,
        OSError,
        ImportError,
        TypeError,
        LookupError,
        AttributeError,
        RuntimeError,
        ArithmeticError,
        AssertionError,
    ) as exc:
        # Exception strings can contain local paths or private exchange data.
        code = _failure(exc, level if "offline" in findings else stage)
        changes.append({"path": f"$.{stage}", "expected": "complete", "observed": code})
        status = "incomplete"
    evidence = {
        "level": level,
        "status": status,
        "manifest_sha256": manifest_sha,
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "os": platform.system(),
            "isolated": bool(sys.flags.isolated),
            "no_site": bool(sys.flags.no_site),
        },
        "external_validation": "pending",
        "findings": findings,
    }
    text = _summary(level, status, findings, changes, code)
    form = {
        "state": "blank",
        "level": level,
        "manifest_sha256": manifest_sha,
        "evidence_sha256": sha(encoded(evidence)),
        "differences_sha256": sha(encoded(changes)),
        "archive_sha256": None,
        "team_code": None,
        "finished_utc": None,
        "independent_environment": None,
        "independent_personnel": None,
        "shared_cache_or_outputs": None,
        "protocol_deviation": None,
        "conflict_declared": None,
        "aggregate_publication_consent": None,
    }
    try:
        (args.out / "evidence.json").write_bytes(encoded(evidence))
        (args.out / "differences.json").write_bytes(encoded(changes))
        (args.out / "REPORT.md").write_bytes(text.encode("utf-8"))
        (args.out / "receipt.template.json").write_bytes(encoded(form))
    except OSError:
        return _warn("REPL_OUTPUT")
    if code:
        _warn(code)
    print(f"{level} {status}, {len(changes)} differences. See REPORT.md. External review pending.")
    return 0 if not changes else (2 if status == "incomplete" else 1)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
