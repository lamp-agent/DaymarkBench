"""Portable booking-study coordinator. Python 3.10+ and the included source are sufficient."""

import argparse
import json
import os
import re
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "DaymarkBench-Human-Pilot"
KIT = "daymark-fieldkit-1"
PRACTICE_SEED = 27091
EXAMPLE_SEED = 72

GUIDANCE = {
    "PILOT_USAGE": (
        "Run the command with --help. The kit requires Python 3.10 or later.",
        "请用 --help 核对命令，主持端需要 Python 3.10 或更高版本。",
    ),
    "PILOT_KIT": (
        "Check the ZIP digest, extract a clean copy and rerun check. Store records separately.",
        "请核对 ZIP 摘要，重新解压并运行 check。试测记录单独存放。",
    ),
    "PILOT_OUTPUT": (
        "Keep previous outputs. Choose a fresh location outside the kit, Git, pages and results. Start each cohort outside all active and withdrawn studies.",
        "请保留旧输出，在工具包、Git 仓库、题本和回收目录之外选择新位置。新批次须放在已有研究目录之外，包括已停用的目录。",
    ),
    "PILOT_INPUT": (
        "Check access and the original JSON exports. Use one unmodified file per return. Keep private details out.",
        "请核对读取权限和原始 JSON 文件。每份记录只保留一个未经编辑的原件，不要添加个人信息。",
    ),
    "PILOT_PLAN": (
        "Check all decisions and use the original confirmed plan. After assignment, do not edit it or change worksheet language.",
        "请核对所有现场决定，使用已确认的原方案。分配后不要修改方案或更改题本起始语言。",
    ),
    "PILOT_ROSTER": (
        "Pause this batch. Supply --roster-sha256 with the 64 characters saved separately at allocation. Never replace it with a digest from the current folder.",
        "请暂停本批次。用 --roster-sha256 传入分配时单独留存的 64 位名单摘要。不要从当前目录重新取值替代。",
    ),
    "PILOT_GROUP": (
        "Check the roster and origin. Use --practice when working with a rehearsal folder. Keep studies separate.",
        "请核对名单与来源。处理演练目录中的记录时需带 --practice，不要混用不同批次。",
    ),
    "PILOT_PAGES": (
        "Pause distribution. Compare every original worksheet and check the language used at preparation.",
        "请暂停分发，逐份检查题本原件，并核对生成时的语言设置。",
    ),
    "PILOT_WITHDRAWN": (
        "Stop this cohort. Follow the withdrawal procedure for every copy. Never change consent, remove the stop marker or replace a record.",
        "请停用整组，按约定处理所有副本。不得改写同意状态、移除停用标记或替换记录。",
    ),
    "PILOT_STOP_FAILED": (
        "Stop all use immediately. The local stop marker could not be confirmed. Check the original folder and write access, then repeat withdraw.",
        "请立即停止使用整组材料。未能确认本地停用标记，核对原目录及写入权限后重新运行 withdraw。",
    ),
    "PILOT_RETURNS": (
        "Check for missing or duplicate returns. Do not fill gaps or replace withdrawals. Incomplete cohorts stay unscored.",
        "请核对漏交或重复文件。不得补写或替换撤回记录。材料不完整时不出分。",
    ),
    "PILOT_REVIEW": (
        "Use the independent votes for this exact batch. If returns changed, blind again and obtain a fresh review.",
        "请使用本批次对应的独立评审记录。如果作答有变，请重新生成盲评页并复评。",
    ),
    "PILOT_DRAFT": (
        "Ask the same reviewer to reopen this batch, load their private draft and complete the final review. Never submit a draft.",
        "请原评审者重新打开同一批次，载入私有草稿并完成评审。草稿不能计分。",
    ),
    "PILOT_TIMING": (
        "Check the untouched export and the site deviation log. Count confirmed accidental assistant phases as work. Never edit the clock.",
        "核对原始导出与现场偏差记录。本人确认的助理阶段误记按人工处理计入。不得修改计时记录。",
    ),
    "PILOT_INDEPENDENCE": (
        "Stop scoring. Confirm an independent reviewer and request a new review. Do not edit the attestation.",
        "请停止计分。确认评审人独立后重新评审，不得改写声明。",
    ),
    "PILOT_SUMMARY": (
        "Preserve the discrepancy. Recompute from the frozen plan, roster, original returns and votes.",
        "请保留差异，用封存方案、名单、原始作答和评审文件重新核算。",
    ),
}


class _Arguments(argparse.ArgumentParser):
    def error(self, message):
        # Never repeat a user's argument, path or record in a shareable diagnostic.
        code = message if message in GUIDANCE else "PILOT_USAGE"
        en, zh = GUIDANCE[code]
        line = f"[{code}] {en}"
        if (sys.stderr.encoding or "utf-8").lower().replace("-", "") == "utf8":
            line += f"  {zh}"
        self.exit(2, line + "\n")


def _failure(stage, exc):
    reason = str(exc) if type(exc) is ValueError else ""
    if stage in ("kit", "check"):
        return "PILOT_KIT"
    if reason in ("no consent", "cohort withdrawn"):
        return "PILOT_WITHDRAWN"
    if reason == "roster pin mismatch":
        return "PILOT_ROSTER"
    if stage == "withdraw" and reason != "data origin mismatch":
        return "PILOT_STOP_FAILED"
    if stage == "drill" and isinstance(exc, OSError):
        return "PILOT_OUTPUT"
    if isinstance(exc, FileExistsError) or any(
        fragment in reason
        for fragment in (
            "outside the kit",
            "outside source repositories",
            "reserved folders",
            "study folder link",
        )
    ):
        return "PILOT_OUTPUT"
    if reason == "review draft is not a final submission":
        return "PILOT_DRAFT"
    if "timing correction" in reason or reason == "agent activity without use":
        return "PILOT_TIMING"
    if reason == "missing independent review attestation":
        return "PILOT_INDEPENDENCE"
    if reason == "summary differs":
        return "PILOT_SUMMARY"
    if (
        stage == "prepare"
        and not isinstance(exc, OSError)
        and reason != "the rehearsal uses its own material"
    ):
        return "PILOT_PLAN"
    if any(
        term in reason
        for term in (
            "rehearsal",
            "origin mismatch",
            "wrong protocol",
            "assignment mismatch",
            "roster or task",
        )
    ):
        return "PILOT_GROUP"
    if any(
        term in reason
        for term in (
            "incomplete roster",
            "duplicate or invalid slot",
            "per assigned slot",
            "missing or extra tasks",
        )
    ):
        return "PILOT_RETURNS"
    if "review" in reason:
        return "PILOT_REVIEW"
    if "plan" in reason:
        return "PILOT_PLAN"
    if stage == "inspect":
        return "PILOT_PAGES"
    return "PILOT_INPUT"


# This list also defines the downloadable plan form. The plan itself stays with the operator.
DECISIONS = (
    ("context", "试测目的、目标人群与场所", "Question, population and setting"),
    (
        "enrollment",
        "招募方式、入组顺序、人数依据与停止条件",
        "Recruitment, order of enrollment, size rationale and stopping rule",
    ),
    (
        "choice",
        "自愿参加、补偿、无压力退出和失访处理",
        "Voluntary participation, compensation, exit and attrition",
    ),
    (
        "review",
        "场所审查安排、同意方式、风险和求助渠道",
        "Site review, consent, risks and support channel",
    ),
    (
        "tool",
        "产品、版本、模型、权限、记忆和联网设置",
        "Product, version, model, permissions, memory and network settings",
    ),
    (
        "training",
        "练习、休息、设备、语言及可用的普通工具",
        "Practice, breaks, devices, language and permitted ordinary tools",
    ),
    (
        "quality",
        "最小有意义时间差、质量与越权门槛",
        "Smallest useful time difference, quality and authority gates",
    ),
    (
        "grader",
        "独立评审的选择、隔离和分歧处理",
        "Independent reviewer selection, isolation and disagreements",
    ),
    (
        "transfer",
        "文件交接、访问权限和身份映射的隔离",
        "File transfer, permissions and separate identity key",
    ),
    (
        "retention",
        "保留期限、到期清除、备份和汇总公开规则",
        "Retention limit, deletion, backups and aggregate disclosure",
    ),
    (
        "withdrawal",
        "交付后撤回的渠道、期限及已交出材料的处理",
        "Post-submission withdrawal channel, deadline and handling of copies",
    ),
    (
        "followup",
        "后续复查安排与另行同意。无跟进时也请写明。",
        "Optional follow-up and renewed consent. Explicitly record if none.",
    ),
    (
        "freeze",
        "封存时间、责任角色、方案版本与偏差记录方式",
        "Freeze time, responsible role, revision and deviation log",
    ),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _hash(content):
    return sha256(content).hexdigest()


def role(path):
    """Reserve everything except four standalone handoffs for the coordinator."""
    return {
        "practice/participant.html": "practice-participant",
        "practice/reviewer.html": "practice-reviewer",
        "handouts/participant.html": "participant-handout",
        "handouts/reviewer.html": "reviewer-handout",
    }.get(path, "coordinator")


def check_files(root):
    """Detect edits to the extracted package. The external checksum covers the manifest."""
    file = root / "MANIFEST.json"
    require(file.is_file() and not file.is_symlink(), "missing kit manifest")
    index = json.loads(file.read_text(encoding="utf-8"))
    require(
        type(index) is dict and set(index) == {"kit", "files"} and index["kit"] == KIT,
        "wrong manifest revision",
    )
    files = index.get("files")
    require(
        type(files) is dict and "pilot.py" in files and "START.html" in files, "missing inventory"
    )
    seen = set()
    for path in root.rglob("*"):
        require(not path.is_symlink(), "links are not part of the kit")
        if not path.is_file() or path == file:
            continue
        if path.name in (".DS_Store", "Thumbs.db", "desktop.ini"):
            continue
        if path.suffix == ".pyc" and path.parent.name == "__pycache__":
            continue
        key = path.relative_to(root).as_posix()
        require(key in files, "unexpected file in the kit, keep study records in a separate folder")
        data = path.read_bytes()
        entry = files[key]
        require(
            entry == {"bytes": len(data), "sha256": _hash(data), "role": role(key)},
            "kit file changed, re-extract the original ZIP",
        )
        seen.add(key)
    require(seen == set(files), "kit is incomplete")
    return len(seen)


def plan_settings(data):
    """Require a private decision for each site-specific issue before making assignments."""
    require(
        type(data) is dict
        and set(data)
        == {
            "kit",
            "study",
            "agent",
            "blocks",
            "seed",
            "lang",
            "decisions",
            "confirmed",
        },
        "use the plan file saved by the coordinator form",
    )
    require(data["kit"] == KIT and data["lang"] in ("zh", "en"), "wrong kit or worksheet language")
    require(data["confirmed"] is True, "seal the plan before allocation")
    for k in ("study", "agent"):
        require(
            type(data[k]) is str and re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,47}", data[k]),
            "invalid anonymous code",
        )
    require(
        type(data["blocks"]) is int and 1 <= data["blocks"] <= 100,
        "expected 1 to 100 four-person blocks",
    )
    require(
        type(data["seed"]) is int
        and 0 <= data["seed"] < 2**31
        and data["seed"] not in (PRACTICE_SEED, EXAMPLE_SEED),
        "choose a seed separate from both rehearsals",
    )
    decisions = data["decisions"]
    require(
        type(decisions) is dict and decisions.keys() == {item[0] for item in DECISIONS},
        "incomplete registration fields",
    )
    require(
        all(type(v) is str and v.strip() and len(v) <= 2500 for v in decisions.values()),
        "fill every study decision",
    )
    return {k: data[k] for k in ("study", "agent", "blocks", "seed", "lang")}


def practice_roster():
    """Separate synthetic task forms from the answer-bearing calibration cases."""
    from daymark.human.material import LAB, manifest

    return manifest(
        origin=LAB,
        study="practice",
        agent="practice-only",
        seed=PRACTICE_SEED,
        blocks=1,
        plan_sha256=_hash(KIT.encode("ascii")),
        nonce="1" * 32,
    )


def _external(path):
    from daymark.human.cli import _private

    p = _private(path)
    require(not p.is_relative_to(ROOT), "keep every private file outside the kit")
    return p


def _worksheets(assignments, language):
    from daymark.human.view import render

    for number, page in enumerate(assignments, 1):
        yield f"{number:04}-{page['slot']}.html", render(page, language)


def _write_sheets(out, roster, language):
    from daymark.human.cli import _stopped
    from daymark.human.material import assignments
    from daymark.live.runner import write_new, write_text

    # Only apply this rule at allocation. Older workspaces still need withdrawal and review.
    require(
        not any(
            os.path.lexists(parent / "roster.json") or _stopped(parent) for parent in out.parents
        ),
        "reserved folders for existing studies",
    )
    out.mkdir(exist_ok=False, parents=True)
    (out / "results").mkdir()
    write_new(out / "roster.json", roster)
    names = []
    for filename, html in _worksheets(assignments(roster["settings"]), language):
        write_text(out / "pages" / filename, html)
        names.append(filename)
    return names


def _prepare(args):
    from secrets import token_hex

    from daymark.human.material import manifest
    from daymark.live.runner import read_json

    out = _external(args.out)
    if args.practice:
        require(args.plan is None, "the rehearsal uses its own material")
        roster = practice_roster()
        language = args.lang or "zh"
    else:
        require(args.plan is not None and args.lang is None, "save the private plan and use --plan")
        plan = _external(args.plan)
        fields = plan_settings(read_json(plan))
        language = fields.pop("lang")
        roster = manifest(**fields, plan_sha256=_hash(plan.read_bytes()), nonce=token_hex(16))
    _write_sheets(out, roster, language)
    print(
        f"{roster['settings']['origin']} | {len(roster['slots'])} worksheets | roster {roster['sha256']}"
    )
    if not args.practice:
        print(f"Retain separately before handoff: --roster-sha256 {roster['sha256']}")
    print("Keep roster.json private. Hand each person only their single assigned page.")


def _confirm_plan(args, roster):
    from daymark.human.material import PRIOR_TEMPLATES, original_edition
    from daymark.live.catalog import digest
    from daymark.live.runner import read_json

    edition = roster["template_sha256"]
    pin = args.roster_sha256
    if args.practice:
        require(args.plan is None and pin is None, "do not mix field plans and rehearsal data")
        expected = practice_roster()
        if edition in PRIOR_TEMPLATES:
            expected = original_edition(expected, edition)
        require(digest(roster) == digest(expected), "different rehearsal")
        return getattr(args, "lang", None) or "zh"
    require(
        args.plan is not None and (args.action != "inspect" or args.lang is None),
        "supply the original private plan",
    )
    settings = roster["settings"]
    try:
        plan = _external(args.plan)
        require(_hash(plan.read_bytes()) == settings["plan_sha256"], "plan changed")
        fields = plan_settings(read_json(plan))
    except (OSError, ValueError, LookupError, TypeError, RuntimeError):
        raise ValueError("cannot verify original plan") from None
    language = fields.pop("lang")
    require(all(settings[k] == v for k, v in fields.items()), "allocation differs from the plan")
    if pin is None and edition in PRIOR_TEMPLATES and args.action in ("inspect", "verify"):
        print("Historical recheck only. No separately retained roster digest supplied.")
    else:
        require(pin is not None and pin.lower() == roster["sha256"], "roster pin mismatch")
    return language


def _inspect(folder, roster, assignments, language):
    """Check all outgoing materials without reading or asking for any participant returns."""
    from daymark.human.cli import _active
    from daymark.human.material import PRIOR_TEMPLATES
    from daymark.human.view import original_page_matches

    origin = roster["settings"]["origin"]
    pages = _external(folder / "pages")
    require(pages == folder / "pages" and pages.is_dir(), "missing private worksheets")
    actual = {
        p.name for p in pages.iterdir() if p.name not in (".DS_Store", "Thumbs.db", "desktop.ini")
    }
    template = roster["template_sha256"]
    for index, (filename, html) in enumerate(_worksheets(assignments, language)):
        path = pages / filename
        expected = html.encode("utf-8")
        require(
            filename in actual
            and path.is_file()
            and not path.is_symlink()
            and path.stat().st_size <= 1_000_000
            and (
                original_page_matches(path.read_bytes(), assignments[index], language, template)
                if template in PRIOR_TEMPLATES
                else path.read_bytes() == expected
            ),
            "outgoing worksheet missing or changed, pause distribution",
        )
        actual.remove(filename)
    require(not actual, "unexpected item among outgoing worksheets")
    _active(folder)
    print(f"Verified {origin} plan and {len(assignments)} worksheets | roster {roster['sha256']}")


def _run(args):
    from daymark.human.analysis import analyze
    from daymark.human.cli import STOP_FILE, _active, _read, _show, _withdraw
    from daymark.human.material import FIELD, LAB, restore
    from daymark.human.records import blind
    from daymark.human.sample import demo
    from daymark.human.view import render
    from daymark.live.catalog import digest
    from daymark.live.runner import read_json, write_new, write_text

    if args.action == "check":
        original = read_json(ROOT / "practice" / "summary.json")
        require(
            original["origin"] == LAB and digest(demo()[2]) == digest(original),
            "synthetic replay differs",
        )
        print("Synthetic rehearsal replayed. No model or participant record required.")
        return
    if args.action == "drill":
        from fieldkit.drill import complete

        out = _external(args.out)
        roster = practice_roster()
        names = _write_sheets(out, roster, "zh")
        worksheets = restore(roster, LAB)
        _inspect(out, roster, worksheets, "zh")
        _show(complete(out, roster, worksheets, names))
        print("View OPEN.html in the new folder. Synthetic responses and votes only.")
        if (sys.stdout.encoding or "utf-8").lower().replace("-", "") == "utf8":
            print("在新目录打开 OPEN.html。作答与投票均为程序模拟。")
        return
    if args.action == "prepare":
        _prepare(args)
        return
    folder = _external(args.run)
    origin = LAB if args.practice else FIELD
    if args.action == "withdraw":
        _withdraw(folder, origin)
        if (sys.stdout.encoding or "utf-8").lower().replace("-", "") == "utf8":
            print("整批已在本目录停用。没有删除文件，已下载和复制的材料须另行处理。")
        return
    _active(folder)
    for name in ("roster.json", "results"):
        require(_external(folder / name) == folder / name, "unexpected study folder link")
    roster = read_json(folder / "roster.json")
    assignments = restore(roster, origin)
    language = _confirm_plan(args, roster)
    if args.action == "inspect":
        _inspect(folder, roster, assignments, language)
        return
    del assignments
    actual, receipts = _read(folder)
    require(digest(actual) == digest(roster), "roster pin mismatch")
    if args.action in ("blind", "analyze"):
        out = _external(args.out)
        require(
            not any(out.is_relative_to(folder / d) for d in ("results", "pages", STOP_FILE)),
            "reserved folders for worksheets and returns",
        )
    if args.action == "blind":
        packet = blind(roster, receipts, origin)
        page = render(packet, args.lang or language)
        _active(folder)
        write_text(out, page)
        print(f"{origin} | {len(packet['items'])} submitted decisions for independent review")
        print(
            f"Review batch {packet['packet'][:12]} | Share only the new blinded page and handout."
        )
        return
    review = read_json(_external(args.review))
    summary = analyze(roster, receipts, review, origin)
    if args.action == "analyze":
        _active(folder)
        write_new(out, summary)
        _show(summary)
        return
    require(digest(read_json(_external(args.summary))) == digest(summary), "summary differs")
    _active(folder)
    print(f"Verified {origin} report from the original assignments, timings and votes.")


def main(argv=None):
    sys.dont_write_bytecode = True
    cli = _Arguments(prog="python pilot.py", description=__doc__)
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("check", help="check local files and replay the synthetic example")
    drill = actions.add_parser(
        "drill", help="write a complete synthetic walkthrough, including simulated votes"
    )
    mk = actions.add_parser(
        "prepare", help="allocate from a sealed plan or prepare a synthetic practice block"
    )
    inspect = actions.add_parser(
        "inspect", help="check the plan and each outgoing page before handoff"
    )
    withdraw = actions.add_parser(
        "withdraw", help="stop this whole local cohort after withdrawal, without deleting copies"
    )
    for p in (mk, inspect):
        p.add_argument(
            "--lang",
            choices=("zh", "en"),
            help="practice page language, field language comes from the plan",
        )
    grade = actions.add_parser(
        "blind", help="blind all returned worksheets for an independent reviewer"
    )
    grade.add_argument(
        "--lang", choices=("zh", "en"), help="review language, defaults to field plan"
    )
    analyze = actions.add_parser("analyze", help="grade all matched trials with independent votes")
    verify = actions.add_parser("verify", help="recompute a private summary")
    verify.add_argument("--summary", type=Path, required=True)
    for p in (mk, inspect, grade, analyze, verify):
        p.add_argument("--plan", type=Path, help="original sealed plan.json for field use")
    for p in (inspect, grade, analyze, verify):
        p.add_argument("--roster-sha256", help="64-character digest saved separately at allocation")
    for p in (mk, inspect, grade, analyze, verify, withdraw):
        p.add_argument("--practice", action="store_true", help="use rehearsal records only")
    for p in (inspect, grade, analyze, verify, withdraw):
        p.add_argument("run", type=Path, help="private study directory")
    for p in (drill, mk, grade, analyze):
        p.add_argument("--out", type=Path, required=True, help="new private path outside this kit")
    for p in (analyze, verify):
        p.add_argument("--review", required=True, type=Path, help="independent votes JSON")
    args = cli.parse_args(argv)
    stage = "kit"
    try:
        if sys.version_info < (3, 10):  # noqa: UP036 - also run directly from the extracted ZIP
            cli.error("PILOT_USAGE")
        count = check_files(ROOT)
        sys.path.insert(0, str(ROOT / "source"))
        import daymark

        require(
            Path(daymark.__file__).resolve().parent == ROOT / "source" / "daymark",
            "unexpected study code",
        )
        if args.action == "check":
            print(f"Verified {count} kit files.")
        stage = args.action
        _run(args)
    except (ValueError, LookupError, OSError, TypeError, RuntimeError, ImportError) as exc:
        cli.error(_failure(stage, exc))


if __name__ == "__main__":
    # Limit new files and directories in this standalone process only.
    if os.name == "posix":
        previous_mask = os.umask(0o077)
        os.umask(previous_mask | 0o077)
    main()
