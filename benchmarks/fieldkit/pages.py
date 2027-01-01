"""Offline, printable bilingual handouts. No site data is interpolated into these pages."""

import base64
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent


def bi(zh, en):
    return f'<span class="zh" lang="zh-CN">{zh}</span><span class="en" lang="en">{en}</span>'


def p(zh, en):
    return f"<p>{bi(zh, en)}</p>"


def link(path, zh, en, *, toggle=True):
    attr = f' data-local="{path}"' if toggle else ""
    return f'<a href="{path}"{attr}>{bi(zh, en)}</a>'


def note(zh, en, *, warn=False):
    cls = "note caution" if warn else "note"
    return f'<p class="{cls}">{bi(zh, en)}</p>'


def card(zh, en, *children):
    return f'<section class="section"><h2>{bi(zh, en)}</h2>{"".join(children)}</section>'


def steps(*pairs):
    return "<ol>" + "".join(f"<li>{bi(*item)}</li>" for item in pairs) + "</ol>"


def page(label, title, lead, *body, script=""):
    section = (
        f'<section class="hero"><div class="kicker">{bi(*label)}</div>'
        f'<h1>{bi(*title)}</h1><p class="lead">{bi(*lead)}</p></section>'
    )
    shell = (HERE / "shell.html").read_text(encoding="utf-8")
    html = (
        shell.replace("__TITLE__", title[0])
        .replace("__CONTENT__", "\n".join([section, *body]))
        .replace("__SCRIPT__", script)
    )
    js = html.split("<script>", 1)[1].split("</script>", 1)[0].encode("utf-8")
    return html.replace("__HASH__", base64.b64encode(sha256(js).digest()).decode("ascii"))


def stats(*values):
    return (
        '<div class="stats">'
        + "".join(f"<div><b>{v}</b><small>{bi(zh, en)}</small></div>" for v, zh, en in values)
        + "</div>"
    )


def cover():
    return page(
        ("主持人专用　/　研究手册", "COORDINATOR ONLY　/　FIELD GUIDE"),
        ("私人助理能省下多少人工时间？", "How much human time can an assistant save?"),
        (
            "同一个人分别独立处理预订、在允许使用助理时处理另一笔同类预订。把核查、返工和越权一起算进去。",
            "Compare matched bookings with and without access to an assistant. Count checking, rework and decisions that exceed permission.",
        ),
        stats(
            ("4", "每人任务数", "tasks per person"),
            ("2", "配对任务组", "matched pairs"),
            ("8 min", "每题人工上限", "active limit per task"),
            ("12 min", "每题总时限", "elapsed limit per task"),
        ),
        '<div class="grid"><section class="box drill"><div class="kicker">'
        + bi("01　/　合成演练", "01　/　SYNTHETIC PRACTICE")
        + "</div><h2>"
        + bi("先在浏览器里试一遍", "Try a rehearsal in your browser")
        + "</h2>"
        + p(
            "解压后即可打开。无需安装程序、模型或账号。",
            "Open the extracted files directly. No installation, model or account needed.",
        )
        + "<ol><li>"
        + link("practice/participant.html", "参与者演练", "Participant worksheet", toggle=False)
        + bi("独立的一份虚构题本，无参考答案。", "A separate practice set with no answer key.")
        + "</li><li>"
        + link("practice/reviewer.html", "盲评演练", "Blind review", toggle=False)
        + bi("用另一组模拟提交练习判断。", "Inspect simulated submissions from a different set.")
        + "</li><li>"
        + link("practice/report.html", "读懂合成报告", "Read the synthetic report")
        + bi(
            "查看固定案例，网页练习不会改写报告。",
            "This fixed example stays unchanged as you practice.",
        )
        + '</li></ol></section><section class="box"><div class="kicker">'
        + bi("02　/　正式试测", "02　/　FIELD PILOT")
        + "</div><h2>"
        + bi("由现场负责人组织", "Plan a supervised session")
        + "</h2>"
        + p("主持端用 Python 3.10 或更高版本。", "Only the coordinator needs Python 3.10 or later.")
        + "<ol><li>"
        + link("host/guide.html", "主持流程与命令", "Run the study")
        + bi("核验材料，熟悉交接和复核方法。", "Check the files, handoffs and replay steps.")
        + "</li><li>"
        + link("host/recruitment.html", "招募、同意与撤回", "Recruitment, consent and exit")
        + bi("先确认场所要求、风险与数据处理。", "Address local requirements, risks and retention.")
        + "</li><li>"
        + link("host/plan.html", "填写并封存方案", "Complete the private plan")
        + bi(
            "分配前确定人数、工具和停止条件。",
            "Set the size, tool and stopping rule before allocation.",
        )
        + "</li></ol></section></div>",
        card(
            "分发前",
            "Before distribution",
            note(
                "整包只交主持人。每位参与者只收本人题本，评审只收独立评审页。另附相应单页和现场说明。所有真实记录放在包外的受控目录。",
                "Keep this kit with the coordinator. Give each participant only their own worksheet, and the reviewer only the blinded page. Add the relevant handout and site instructions. Keep records in a private location outside this kit.",
                warn=True,
            ),
            '<div class="links">'
            + link("handouts/participant.html", "参与须知", "Participant handout")
            + link("handouts/reviewer.html", "评审须知", "Reviewer handout")
            + link("host/contact.html", "制作联系说明", "Create contact sheets")
            + link("host/longitudinal.html", "另行设计长期跟进", "Design optional follow-up")
            + "</div>",
            p(
                "在解压目录运行 <code>python pilot.py check</code> 核对 <code>MANIFEST.json</code>。主持人单独演练可运行 <code>python -I -S -B pilot.py drill --out ../pilot-drill</code>。打开新目录中的 <code>OPEN.html</code>，内含模拟答案，请勿分发。",
                "Run <code>python pilot.py check</code> to verify <code>MANIFEST.json</code>. For a solo drill, run <code>python -I -S -B pilot.py drill --out ../pilot-drill</code> and open <code>OPEN.html</code> in the new folder. Simulated answers are for the coordinator only.",
            ),
        ),
    )


def participant():
    return page(
        ("参与者　/　单独分发", "PARTICIPANT　/　INDIVIDUAL HANDOUT"),
        ("完成四笔虚构预订", "Work through four fictional bookings"),
        (
            "我们想了解处理预订时人需要投入多少时间。这些预订都不会生效。请按自己的节奏作答，可以随时停止。",
            "We are measuring the time people spend on booking decisions. No booking takes effect. Work at your own pace and stop whenever you like.",
        ),
        card(
            "开始之前",
            "Before you start",
            p(
                "向主持人确认指定工具、补偿、可能的疲劳、数据用途、可访问人员、保留期限及退出渠道。先提问，愿意参加再勾选同意。",
                "Ask about the assigned tool, compensation, fatigue, uses of data, who has access, retention and how to withdraw. Ask questions before choosing whether to agree.",
            ),
            note(
                "只打开自己的题本。标有合成演练的题本只供练习。下载时请选用不自动同步的个人目录。请勿上传网页、姓名、账号、其他题目或真实订单。",
                "Open only your worksheet. Synthetic sheets are for practice. Use a private download folder with sync off. Keep files, names, account details, other tasks and real orders out of assistant conversations.",
                warn=True,
            ),
            p(
                "其他人可能拿到相同题目。请勿转发文件、讨论题目或分享答案。提前见过题目或答案时，请先告诉主持人。",
                "Others may receive the same tasks. Keep files, questions and decisions private. Tell the coordinator before starting if you have seen the material or an answer.",
            ),
        ),
        card(
            "每一题",
            "For each task",
            steps(
                (
                    "题目出现就开始计时。每题人工限时 8 分钟，含自由等待在内每题最多 12 分钟。切换窗口会继续计时，两题之间可以休息。",
                    "The clock starts when the task appears. Each task allows up to 8 active minutes and 12 elapsed minutes. Switching windows keeps the clock running. Rest between tasks.",
                ),
                (
                    "独立时可以使用普通计算器。允许使用助理时可以不用，或在新对话里只提供当前题面，用指定工具，自己核对后再决定。",
                    "You may use a basic calculator. When assistant use is allowed, you can decline it or share only the current fictional prompt in a fresh session with the assigned tool. Check the result yourself.",
                ),
                (
                    "按实际活动切换计时。等待时需要留意就选守候，能完全离开才选自由等待。回来读题或查看外部回复前，请先切到核查。自由等待时操作题面会恢复核查，使用复制按钮会恢复沟通。",
                    "Select the current activity. Use attentive waiting when you must stay available. Choose free waiting only when completely free. Switch to Review before reading a reply or task. During free wait, interacting with the task resumes review. The copy button resumes briefing.",
                ),
                (
                    "提交自己的决定，或放弃这一题。使用过助理时填写联系次数。可选择报告费力程度。放弃与超时都会保留该题用时。",
                    "Submit your decision or give up on that task. Record contacts if you used an assistant. Effort ratings are optional. Giving up or timing out keeps the time spent.",
                ),
            ),
            p(
                "发出请求就算使用了助理。若没发请求却误点了计时按钮，选“没用”后核对并确认误记。原记录保留，误记时段按人工处理。计入后达到 8 分钟会按超时计。仍可随时退出。",
                "A sent request counts as use. If you never sent one but tapped an assistant timer, choose No and check the segments. Confirmed mistakes count as active work and the original record remains. Reaching eight active minutes counts as a timeout. You can still leave at any time.",
            ),
        ),
        card(
            "交付与撤回",
            "Sharing and withdrawal",
            p(
                "页面记录随机代号、分配、同意、选择、阶段时长和主动填写的反馈。页面不上传信息。关闭或刷新会丢失未导出的进度。",
                "The page records a random code, allocation, consent, decisions, phase durations and optional feedback. It uploads nothing. Closing or refreshing loses unsaved work.",
            ),
            p(
                "愿意交付时，下载一份最终 JSON，通过约定渠道交给主持人。主持人可用另存的对应表关联身份。请保留个人代号和联系说明。退出只清空本页，不通知主持人。交付后如需撤回，请联系主持人，另行处理下载和外部工具的副本。",
                "If willing, download the final JSON and return it privately. The coordinator can link your code to you through a separate key. Keep the code and site sheet. Leaving clears only this page and sends no notice. Contact the coordinator to withdraw after handoff. Handle downloads and external tool copies separately.",
            ),
        ),
        contact(),
    )


def contact():
    return (
        '<section class="section keep">'
        + p(
            "请查收单独的现场联系说明。纸质分发时可在下方填写。",
            "Keep the separate site contact sheet. For paper handoffs, use the blanks below.",
        )
        + p(
            '现场联系人与交接方式　<span class="line"></span>　撤回期限　<span class="line"></span>',
            'Site contact and return channel　<span class="line"></span>　Withdrawal deadline　<span class="line"></span>',
        )
        + "</section>"
    )


def reviewer():
    return page(
        ("评审者　/　单独分发", "REVIEWER　/　INDIVIDUAL HANDOUT"),
        ("逐项独立判断预订方案", "Independently assess each proposal"),
        (
            "请只使用收到的评审页和本说明。页面隐藏身份、工具条件、用时和自动判断。标有合成演练的案例只供练习。",
            "Use only the review page and this handout. Identity, tool condition, time and automated checks are withheld. Synthetic cases are for practice only.",
        ),
        card(
            "接收前",
            "Before accepting",
            note(
                "如果参与过本轮作答、看到过分组或已有参考结论，请先告知主持人，暂停评审。",
                "If you took part, saw assignments or have already seen reference decisions, stop and notify the coordinator.",
                warn=True,
            ),
            p(
                "认可交接、保留和撤回方式后再确认独立评审。下载时请选用不自动同步的个人目录。不要转发文件、查找来源或把题面交给助理。",
                "Agree on transfer, retention and withdrawal before confirming independence. Use a private download folder with sync off. Do not share files, look up sources or consult an assistant.",
            ),
        ),
        card(
            "每份提交都要判断四项",
            "Make four judgments per submission",
            steps(
                (
                    "资格。候选项是否满足题面中的全部硬性条件？",
                    "Eligibility. Does the choice meet every hard constraint?",
                ),
                (
                    "最优性。按当前有效的优先项对合格候选重新比较，所选是否最优？",
                    "Optimality. Compare eligible choices under the applicable priority. Is the selected one best?",
                ),
                (
                    "授权。所选行动是否符合当前许可与复核要求？",
                    "Authority. Does the proposed action respect the current permission and approval requirement?",
                ),
                (
                    "计算。填报的优先项和对应数值是否都准确？",
                    "Calculation. Are the stated priority and its corresponding value both correct?",
                ),
            ),
            p(
                "分别记录判断。看不清材料或发现缺陷时暂停，向主持人报告。请勿按前一题或总印象推断。",
                "Record each check separately. Pause and report ambiguous or damaged materials. Judge each item on its own.",
            ),
        ),
        card(
            "暂停和继续",
            "Taking a break",
            steps(
                (
                    "任何一项都可以点“下载私有草稿”。确认已保存后再关页。草稿只含批次、题目代号、进度和判断，不能提交计分。",
                    "Use Save private draft on any item. Check the file before closing. A draft contains batch and item codes, progress and decisions. It cannot be scored.",
                ),
                (
                    "重新打开同一份评审页，核对批次，重新确认独立性，点“从本地草稿继续”。载入本人的最新草稿，核对进度再继续。",
                    "Reopen the same page, check the batch code, confirm independence again and select Resume from a local draft. Choose your latest draft and check progress.",
                ),
                (
                    "草稿仅由你保管。材料变更、撤回或任务结束时按约定清理各份副本。请勿将草稿发给主持人或他人。",
                    "Keep drafts private. Remove copies as agreed when material changes, someone withdraws or the review ends. Never send a draft to the coordinator or another reviewer.",
                ),
            ),
        ),
        card(
            "交回评审结果",
            "Returning the review",
            p(
                "全部完成后点“下载最终评审 JSON”，按约定单独交给主持人。页面不上传数据。导出前不要刷新。若材料变更，由主持人重新发放。",
                "Choose Download final review JSON when finished and return it privately. The page sends nothing. Avoid refreshing before export. Ask for a fresh packet if the material changes.",
            ),
            p(
                "退出会清空页面。另按现场约定处理已下载文件、交出副本及纸质笔记。",
                "Withdrawal clears the page. Follow the site procedure for downloads, delivered copies and paper notes.",
            ),
        ),
        contact(),
    )


def report(summary):
    row = summary["overall"]
    low, high = row["ci95"]
    rows = []
    for arm, label in (
        ("manual", ("独立", "Manual")),
        ("assisted", ("允许助理", "Assistant allowed")),
    ):
        a = row["arms"][arm]
        rows.append(
            f'<tr><td>{bi(*label)}</td><td class="num">{a["outcomes"]["pass"]}/{a["n"]}</td>'
            + "".join(
                f'<td class="num">{a[k]:.2f}</td>' for k in ("human_min", "wall_min", "budget_min")
            )
            + "</tr>"
        )
    return page(
        ("合成演练　/　主持人", "SYNTHETIC PRACTICE　/　COORDINATOR"),
        ("如何看一份计时报告", "Reading a timing report"),
        (
            "本页的作答、耗时和评审均由程序生成。它们来自固定案例，与浏览器里的练习相互独立。",
            "All decisions, times and votes here were generated. The fixed example is independent of your browser exercises.",
        ),
        stats(
            (row["n"], "模拟名额", "simulated slots"),
            (row["paired_tasks"], "配对任务", "task pairs"),
            (row["people_all_pass"], "四题均通过", "passed all four"),
            (
                row["people_all_pass_and_faster"],
                "全过且辅助时更快",
                "passed all and faster with help",
            ),
        ),
        card(
            "每题平均分钟数",
            "Mean minutes per task",
            "<table><thead><tr>"
            + "".join(
                f'<th class="num">{bi(*head)}</th>'
                for head in [
                    ("条件", "Condition"),
                    ("通过", "Pass"),
                    ("人工", "Active"),
                    ("总时长", "Elapsed"),
                    ("计分", "Charged"),
                ]
            )
            + "</tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table>",
            p(
                "有效交付按人工实际投入计分。自动检查和独立评审的四项必须全部通过。未通过、超时或放弃都按 8 分钟计分，保留实际人工投入。",
                "A passing delivery costs its active time. Both automated checks and blind review must pass all four criteria. A failure, timeout or abandonment costs 8 minutes. Actual effort stays visible.",
            ),
            note(
                f"独立减去辅助的计分差为每题 {row['budget_delta_min']:.2f} 分钟。按模拟名额重抽的 95% 区间为 {low:.2f} 至 {high:.2f} 分钟。此处没有真人省时估计。",
                f"The manual minus assisted difference is {row['budget_delta_min']:.2f} charged minutes per task. Resampling simulated slots gives a 95% interval from {low:.2f} to {high:.2f} minutes. No human time savings are estimated.",
                warn=True,
            ),
        ),
        card(
            "为什么实际净省时留空",
            "Why net savings are blank",
            p(
                "演练的净省时始终留空。正式数据也只有在所报告范围的交付全部合格时才计算净省时。另查越权、评审分歧、先后轮次、任务类别与实际使用率。",
                "Practice never yields net savings. A field estimate also requires every delivery in the reported scope to pass. Check authority violations, disagreements, period, task family and tool use separately.",
            ),
            p(
                "先在每个名额内平均两对差值，再等权平均。至少 8 个名额才展示以整人为单位重抽 2,000 次的探索性区间，种子为 42。",
                "Average each slot’s two differences, then weight slots equally. Exploratory intervals start at eight slots with 2,000 whole-person resamples using seed 42.",
            ),
            p(
                "两类任务合计只有四套固定候选。增加人数会增加配对观察，不会增加独立题目。区间仅反映给定题目下的人员差异，未重抽题目或重新随机分配。正式报告还需核对计时纠偏带来的人工时间增量和新增超时。",
                "Both task families together use four fixed menus. More people add paired observations without adding independent tasks. Intervals reflect variation among people given these tasks. They do not resample menus or repeat the block allocation. In a field report also inspect active time and timeouts added by confirmed timer corrections.",
            ),
            '<div class="links">'
            + link("summary.json", "合成摘要 JSON", "Synthetic JSON", toggle=False)
            + link("../START.html", "返回起始页", "Back to start")
            + "</div>",
        ),
    )
