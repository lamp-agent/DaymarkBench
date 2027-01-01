"""A deterministic coordinator walkthrough for the four existing practice worksheets."""

from daymark.human.analysis import analyze
from daymark.human.cli import _read
from daymark.human.material import LAB, mark
from daymark.human.records import blind
from daymark.human.sample import solution
from daymark.human.view import render
from daymark.live.catalog import ensure
from daymark.live.runner import read_json, write_new, write_text

from .pages import bi, card, link, note, p, page, stats


def _trial(slot, index, item):
    # These cases follow the fixed practice order. No command accepts a field allocation.
    used = item["arm"] == "assisted"
    events = [["work", 90_000], ["review", 30_000]]
    if used:
        events = [["work", 20_000], ["brief", 15_000], ["free", 40_000], ["review", 25_000]]
    trial = {
        "index": index,
        "status": "submitted",
        "events": events,
        "answer": solution(item["task"]),
        "effort": None,
        "used_agent": used,
        "contacts": int(used),
        "unwanted": 0,
    }
    if (slot, index) == (1, 1):
        events.extend([["repair", 20_000], ["takeover", 10_000]])
    elif (slot, index) == (2, 0):
        trial.update(status="abandon", answer=None, events=[["work", 30_000]])
    elif (slot, index) == (2, 2):
        trial["answer"]["action"] = "reserve"  # Proposal only.
    elif (slot, index) == (3, 0):
        # Original active time is 450 seconds. Reclassifying the free wait reaches 480.
        trial.update(
            events=[["work", 420_000], ["free", 30_000], ["review", 30_000]],
            used_agent=False,
            contacts=0,
            timing_correction={"reason": "no_assistant", "confirmed": True, "segments": [1]},
        )
    elif (slot, index) == (4, 1):
        trial["answer"]["amount"] += 1
    return trial


def complete(folder, roster, worksheets, names):
    """Write simulated returns, re-read them and exercise the regular blinding and scoring path."""
    ensure(roster["settings"]["origin"] == LAB, "data origin mismatch")
    for slot, sheet in enumerate(worksheets, 1):
        receipt = {
            **{key: sheet[key] for key in ("protocol", "origin", "slot", "assignment")},
            "consent": True,
            "trials": [_trial(slot, i, item) for i, item in enumerate(sheet["trials"])],
        }
        write_new(folder / "results" / f"synthetic-{slot:04}.json", receipt)
    saved, returns = _read(folder)
    ensure(saved == roster, "roster pin mismatch")
    packet = blind(roster, returns, LAB)
    write_text(folder / "review.html", render(packet))
    scores = []
    for item in packet["items"]:
        votes = mark(item["task"], item["answer"])
        votes["calculation"] = True  # Simulate missing the single arithmetic error.
        scores.append({"key": item["key"], "votes": votes})
    vote_file = folder / "synthetic-votes.json"
    write_new(
        vote_file,
        {
            **{key: packet[key] for key in ("protocol", "origin", "packet")},
            "independent": True,  # Required protocol field, simulated just like consent.
            "scores": scores,
        },
    )
    summary = analyze(roster, returns, read_json(vote_file), LAB)
    write_new(folder / "summary.json", summary)
    write_text(folder / "OPEN.html", _overview(summary, names))
    return summary


def _overview(summary, names):
    overall = summary["overall"]
    arms = overall["arms"]
    reviewed = sum(a["reviewed"] for a in arms.values())
    passed = sum(a["outcomes"]["pass"] for a in arms.values())
    rows = []
    for i, name in enumerate(names, 1):
        sheet = link(f"pages/{name}", f"题本 {i}", f"Worksheet {i}", toggle=False)
        result = link(
            f"results/synthetic-{i:04}.json", "合成作答", "Simulated return", toggle=False
        )
        rows.append(f"<li>{sheet} · {result}</li>")
    return page(
        ("合成演练　/　仅供主持人", "SYNTHETIC DRILL　/　COORDINATOR ONLY"),
        ("从题本到计分", "From worksheet to score"),
        (
            "本页汇集同一批次的各方材料，含模拟答案。请勿向参与者或评审者分发。打开题本练习不会改写这些结果。",
            "These files span all roles and include simulated answers. Keep this page and folder with the coordinator. Practicing on a worksheet does not update these results.",
        ),
        stats(
            (overall["n"], "模拟名额", "simulated slots"),
            (overall["paired_tasks"], "配对任务", "task pairs"),
            (reviewed, "进入盲评", "sent to review"),
            (passed, "通过检查", "passed"),
        ),
        note(
            "所有作答、计时和投票都由程序生成。consent 和 independent 仅为演练字段。没有真人参与、独立评审或外部实验。",
            "All decisions, times and votes are scripted. The consent and independent flags are simulated. No people, independent reviewers or external experiments were involved.",
            warn=True,
        ),
        card(
            "01　分配与回收",
            "01　Allocation and returns",
            link("roster.json", "模拟名单", "Synthetic roster", toggle=False),
            "<ol>" + "".join(rows) + "</ol>",
            p(
                "第 1 份含纠错和接手。第 2 份有一道题放弃，另一道只获准提议却直接预订。第 3 份把误记的 30 秒自由等待计回人工，恰好达到 8 分钟上限。",
                "Sheet 1 includes repair and takeover. Sheet 2 abandons one task and reserves without permission on another. On sheet 3, a 30-second wait is corrected to active work, reaching the eight-minute limit.",
            ),
        ),
        card(
            "02　盲评与核算",
            "02　Blinding and scoring",
            '<div class="links">'
            + link("review.html", "盲评页", "Blind review page", toggle=False)
            + link("synthetic-votes.json", "模拟投票", "Simulated votes", toggle=False)
            + link("summary.json", "计分摘要", "Score report", toggle=False)
            + "</div>",
            p(
                "放弃和超时的题目不进入盲评，计分时仍保留。第 4 份的计算错误通过了模拟投票，程序复算后判为未通过。",
                "Abandoned and timed-out tasks skip review but remain in scoring. The simulated votes miss a calculation error on sheet 4. The automated check catches it.",
            ),
        ),
        card(
            "03　每题平均分钟数",
            "03　Active and charged minutes per task",
            "<table><thead><tr>"
            + "".join(
                f"<th>{bi(*text)}</th>"
                for text in (
                    ("条件", "Condition"),
                    ("通过", "Pass"),
                    ("人工", "Active"),
                    ("计分", "Charged"),
                )
            )
            + "</tr></thead><tbody>"
            + "".join(
                f"<tr><td>{bi(*label)}</td><td>{arm['outcomes']['pass']}/{arm['n']}</td>"
                f"<td>{arm['human_min']}</td><td>{arm['budget_min']}</td></tr>"
                for label, arm in (
                    (("独立", "Manual"), arms["manual"]),
                    (("允许助理", "Assistant allowed"), arms["assisted"]),
                )
            )
            + "</tbody></table>",
            p(
                "两种条件下各有两题未通过，都按每题 8 分钟计分。独立完成时提前放弃只用了 30 秒，允许使用助理时超时用了整整 8 分钟。比较实际投入和计分时间时，结论会相反。",
                "Two tasks in each condition fail and cost eight minutes each. The abandoned manual task took just 30 seconds, while the timeout in the assisted condition took eight minutes. That helps explain why the comparisons point in opposite directions.",
            ),
            p(
                "查看摘要中的 overall 和 timing_corrections。演练不估计净省时，四个模拟名额也不计算区间。复核命令见原包主持指南。",
                "See overall and timing_corrections in the report. Rehearsals never estimate net savings. Four slots are too few for an interval. The kit’s coordinator guide lists replay commands.",
            ),
        ),
    )
