"""Coordinator-only operational material for the offline pilot."""

from .pages import HERE, bi, card, link, note, p, page, steps
from .pilot import DECISIONS, EXAMPLE_SEED, GUIDANCE, KIT, PRACTICE_SEED


def back():
    return (
        '<section class="screen section">'
        + link("../START.html", "返回起始页", "Back to start")
        + "</section>"
    )


def commands(*lines):
    return "<pre>" + "\n".join("python pilot.py " + line for line in lines) + "</pre>"


def guide():
    diagnostic_rows = "".join(
        f"<tr><td><code>{code}</code></td><td>{bi(zh, en)}</td></tr>"
        for code, (en, zh) in GUIDANCE.items()
    )
    return page(
        ("主持人　/　现场流程", "COORDINATOR　/　OPERATIONS"),
        ("从分配到复核", "From allocation to verification"),
        (
            "解压到私有工作区。在含 pilot.py 的目录打开终端，使用 Python 3.10 或以上版本。参与者和评审者只需浏览器。",
            "Extract into a private workspace. Open a terminal in the folder containing pilot.py. Use Python 3.10 or later. Participants and reviewers need only a browser.",
        ),
        card(
            "01　验收整包",
            "01　Check the kit",
            commands("check"),
            p(
                "按发布方提供的校验值核对 ZIP。命令检查清单并复算合成摘要。出现异常请换一份完整解压件。数据放在相邻的私有目录，远离代码仓库和共享盘。",
                "Compare the ZIP with the publisher’s checksum. This command checks the inventory and replays the synthetic report. If it fails, extract a clean copy. Keep data in a sibling private folder outside source repositories and shared drives.",
            ),
            p(
                "先用合成演练检查每个角色的下载位置。离线页面也会把文件保存到浏览器指定的目录，设备联网后可能自动同步。为每人选择不自动同步、仅本人可访问的目录。共用电脑时，换人前切换独立账户，确认看不到前一人的下载和历史。交接前核对本次导出的文件，勿发送整个目录。",
                "Use the rehearsal to check each role’s download location. A browser can save files from an offline page to a folder that syncs when the device reconnects. Choose a private folder with sync off for each person. On shared devices, switch to a separate account and check that earlier downloads and history are hidden. Transfer only the current export, never the whole folder.",
            ),
            p(
                "下载文件的权限由浏览器和系统环境决定。<code>pilot.py</code> 不修改 Windows 访问权限。在 Linux 和 macOS 上，命令为新建的文件和目录请求仅限所有者访问的权限，现有权限不变。请核实实际访问范围。",
                "The browser and operating system control access to downloads. <code>pilot.py</code> leaves Windows permissions unchanged. On Linux and macOS it requests owner-only access for files and folders it creates. Verify actual access on the device.",
            ),
            note(
                "网页均可离线打开。包内没有助理，也不会招募、发送、上传或调用模型。使用助理的正式环节需由现场另行提供已批准的工具并说明其数据处理。",
                "Pages work offline. The kit includes no assistant and never recruits, sends, uploads or calls a model. The site supplies any approved assistant for the field study and explains its data practices.",
            ),
        ),
        card(
            "02　主持人单独演练",
            "02　Solo coordinator drill",
            p(
                "在包外选一个尚不存在的目录。只需这一条命令，无需填表、作答或联系评审。打开 <code>../pilot-drill/OPEN.html</code> 查看四份题本、对应作答、盲评页和计分。16 道题中有 14 道进入盲评，两个条件各通过 6 道。",
                "Choose a fresh folder outside the kit. One command creates the exercise without a plan, manual entries or a reviewer. Open <code>../pilot-drill/OPEN.html</code> for four worksheets, returns, the blinded page and scores. Of 16 tasks, 14 reach review and six pass in each condition.",
            ),
            "<pre>python -I -S -B pilot.py drill --out ../pilot-drill</pre>",
            note(
                "这个目录中有模拟答案，只供主持人查看。作答和投票均为程序生成，consent 和 independent 仅为模拟字段。没有真人参加或独立评审。请勿与手工练习或正式研究混用。",
                "The folder contains simulated answers for the coordinator only. All returns and votes are scripted, including the consent and independent flags. No people or independent reviewers took part. Keep this separate from manual exercises and field studies.",
                warn=True,
            ),
            p(
                "如需分步复核，在原包目录运行下列命令。复核产生的第二份盲评页和摘要应与原文件一致。每次重做请换新输出路径。",
                "For an optional replay, run these commands from the extracted kit. The new review page and summary should match the originals. Choose fresh output names for each replay.",
            ),
            commands(
                "inspect ../pilot-drill --practice",
                "blind ../pilot-drill --practice --out ../pilot-drill/replay.html",
                "analyze ../pilot-drill --practice --review ../pilot-drill/synthetic-votes.json --out ../pilot-drill/replay.json",
                "verify ../pilot-drill --practice --review ../pilot-drill/synthetic-votes.json --summary ../pilot-drill/summary.json",
            ),
            p(
                "最后可选练习停用，运行 <code>python pilot.py withdraw ../pilot-drill --practice</code>。此后本目录无法继续计分或复核，已生成的文件仍在。",
                "Optionally finish with <code>python pilot.py withdraw ../pilot-drill --practice</code>. This stops further scoring and verification in this folder. Existing files remain.",
            ),
        ),
        card(
            "02b　另行练习人工交接",
            "02b　Separate hands-on rehearsal",
            p(
                "若想亲手完成交接，先生成并核对四份空白练习题本。无需助理。英文演练请在以下三条命令中都加上 <code>--lang en</code>。",
                "To practice handoffs yourself, generate and check four blank practice sheets. No assistant is required. For English, add <code>--lang en</code> to the next three commands.",
            ),
            commands(
                "prepare --practice --out ../pilot-practice",
                "inspect ../pilot-practice --practice",
            ),
            p(
                "打开 <code>../pilot-practice/pages</code> 中的题本，完成练习。把四份演练 JSON 放入 <code>../pilot-practice/results</code>，再生成盲评页。",
                "Complete the sheets in <code>../pilot-practice/pages</code>. Put all four practice JSON files in <code>../pilot-practice/results</code> before blinding.",
            ),
            commands("blind ../pilot-practice --practice --out ../pilot-practice-review.html"),
            p(
                "请未参与作答的人完成新生成的评审页。下载后另存为 <code>../pilot-practice-votes.json</code>。",
                "Ask someone who did not answer the practice tasks to complete the new review. Save their export as <code>../pilot-practice-votes.json</code>.",
            ),
            commands(
                "analyze ../pilot-practice --practice --review ../pilot-practice-votes.json --out ../pilot-practice-summary.json",
                "verify ../pilot-practice --practice --review ../pilot-practice-votes.json --summary ../pilot-practice-summary.json",
            ),
            note(
                "起始页的盲评案例使用另一套模拟作答。它们无法核算你的练习。演练与正式文件不能混用。",
                "The start-page review uses a separate set of simulated responses. It cannot score your exercise. Keep rehearsal and field data separate.",
                warn=True,
            ),
            p(
                "演练结束后，如需练习停用，可执行 <code>python pilot.py withdraw ../pilot-practice --practice</code>。此后这份演练目录不能再用于计分。再次演练需选新目录。",
                "After rehearsal, optionally try <code>python pilot.py withdraw ../pilot-practice --practice</code>. This stops further scoring in this practice folder. Start the next rehearsal in a fresh directory.",
            ),
        ),
        card(
            "03　封存方案并分配",
            "03　Freeze and allocate",
            p(
                "每批试测单独建目录，放在既有试测和演练目录以外，包括已停用的目录。",
                "Give each cohort a new folder outside all earlier studies and rehearsals, including withdrawn ones.",
            ),
            '<div class="links">'
            + link("recruitment.html", "审查招募与撤回安排", "Review recruitment and withdrawal")
            + link("plan.html", "填写方案", "Complete the plan")
            + link("longitudinal.html", "可选跟进", "Optional follow-up")
            + "</div>",
            p(
                "按场所要求完成审查，先封存方案再入组。将下载的原件存为 <code>../private/plan.json</code>，保留时间戳与责任人记录。每种工具配置单独开组。以下均为正式命令。",
                "Complete the site’s review process. Freeze the plan before enrollment. Save the original download as <code>../private/plan.json</code> with a dated custody record. Use separate cohorts for each tool configuration. The commands below are for field use.",
            ),
            commands("prepare --plan ../private/plan.json --out ../private/pilot"),
            note(
                "在分配目录以外，另行留存 <code>prepare</code> 输出的 <code>--roster-sha256</code> 后 64 个字符，并记录日期。下文每条命令都用该值替换 <code>HASH</code>。请勿使用 ZIP 摘要或临时计算名单文件的摘要。找不到原始值时暂停分发和出分。",
                "Save the 64 characters after <code>--roster-sha256</code> from <code>prepare</code> in a dated record outside this folder. Replace <code>HASH</code> in every following command with that value. Do not use the ZIP checksum or hash the roster file. Pause distribution and scoring if the original digest is missing.",
                warn=True,
            ),
            commands("inspect ../private/pilot --plan ../private/plan.json --roster-sha256 HASH"),
            p(
                "分发前运行 <code>inspect</code>，按原方案和名单逐份核对题本。对照分配时留存的名单摘要。有出入时暂停分发。",
                "Before handoff, run <code>inspect</code> to check every page against the original plan and roster. Compare the digest with the one saved at allocation. Stop if they differ.",
            ),
            p(
                "单独保存控制台的名单摘要与 <code>roster.json</code>。每四人平衡题本、任务顺序与助理条件。两轮各一题独立、一题允许使用助理。第二轮在同类任务上交换条件和题本。",
                "Retain the printed roster digest and <code>roster.json</code> privately. Each block of four balances forms, order and conditions. Each period has one manual task and one permitting an assistant. In period two, switch condition and form within each task family.",
            ),
            note(
                "同一种子下，各区组重复使用四套候选及对应答案。预先安排独立座位和私密交接，分场时隔离已答和待答人员。不要公布答案、分发他人题本，或把正式题目用作培训。发现提前接触时暂停并记录，按预定规则处理。",
                "A seed reuses the same four menus and answers across blocks. Plan separate seating and private handoffs. Keep earlier groups apart from later ones. Withhold answers and other people’s sheets. Train on separate material. Pause and log any prior exposure under the agreed rules.",
                warn=True,
            ),
        ),
        card(
            "04　按角色交接",
            "04　Separate role handoffs",
            link("contact.html", "制作现场联系说明", "Prepare site contact sheets"),
            p(
                "先在上方编辑页按角色分别下载 <code>participant-site.html</code> 和 <code>reviewer-site.html</code>。在包外核对内容，分别附给对应角色。请勿发送编辑页。纸质交接也可填写须知末尾的空栏。联系说明不能替代现场的同意程序。",
                "Use the editor above to download <code>participant-site.html</code> and <code>reviewer-site.html</code> separately. Check them outside the kit. Give each role only their sheet. Keep the editor private. On paper, you can fill the handout blanks. Obtain consent through the site procedure separately.",
            ),
            steps(
                (
                    "先给参与须知与联系说明。解释代号可由主持人另表关联身份、撤回渠道和指定工具。同意后依入组顺序分发 <code>../private/pilot/pages</code> 中的一份个人 HTML。请参与者保留代号。身份对应表与评审隔离。",
                    "Give the participant handout and site sheet first. Explain the separate identity key, how to withdraw and the approved tool. After consent, issue one personal HTML from <code>../private/pilot/pages</code> in enrollment order. Ask each person to keep their code. Keep the key away from the reviewer.",
                ),
                (
                    "统一练习和休息，监督计时切换。每次使用指定助理时开新会话，只提供当前虚构题面。不要保存真实聊天或屏幕。单记偏差、掉线与意外。",
                    "Standardize training and breaks. Observe timer switches. Start each permitted assistant task in a new session and share only the current fictional prompt. Keep no real chats or screens. Log deviations and interruptions separately.",
                ),
                (
                    "只把本人自愿交出的最后一份 JSON 放入 <code>../private/pilot/results</code>。缺失、重复、错组、漏题或撤回会阻止整组出分，不要补写、补人或把退出改记为放弃。",
                    "Place one voluntarily returned final JSON per person in <code>../private/pilot/results</code>. Missing, duplicate, foreign, incomplete or withdrawn records block the cohort. Never fill gaps, replace people or code withdrawal as abandonment.",
                ),
            ),
            p(
                "发出过请求即算用过助理。未发请求却误点助理计时的参与者可选“没用”，逐段核对并确认。全部误记段按人工处理，原始计时、决定和状态保留。纠偏后人工时间达到 8 分钟按超时计，不送盲评，已提交的越权决定仍计入风险。退出优先，绝不要求退出者确认纠偏。记录偏差，勿改回收文件。",
                "A sent request counts as use. If no request was sent, choose No and confirm accidental assistant labels after reviewing each segment. All affected time counts as work. Original times, decisions and status remain intact. Corrected active time of 8 minutes or more counts as a timeout and skips review. Submitted oversteps still count. Honor withdrawal immediately without requesting a correction. Log deviations and leave returns untouched.",
            ),
            '<div class="links">'
            + link("../handouts/participant.html", "参与须知", "Participant handout")
            + link("../handouts/reviewer.html", "评审须知", "Reviewer handout")
            + "</div>",
        ),
        card(
            "05　先盲评",
            "05　Review before scoring",
            commands(
                "blind ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --out ../private/review.html"
            ),
            p(
                "只有已提交决策接受逐项评审。仅把新生成的评审页、评审须知和交接说明交给一名独立评审者。不得提前透露分组、时间、身份或自动评分。评审下载后另存为 <code>../private/votes.json</code>。",
                "Only submitted decisions receive item review. Give one independent reviewer the newly generated review page, their handout and transfer instructions. Withhold allocations, times, identity and automated grades. Save their export as <code>../private/votes.json</code>.",
            ),
            p(
                "核对命令显示的批次编号。与评审约定分段休息和本地草稿的清理期限。只收最终的 <code>review-</code> 文件。<code>review-draft-</code> 仅供原评审者在同批次续评。撤回或资料变更时，停用对应页面与草稿并按约定清理。",
                "Confirm the batch code printed by the command. Plan breaks and draft deletion with the reviewer. Accept only the final <code>review-</code> file. A <code>review-draft-</code> file belongs only to the same reviewer and batch. On withdrawal or changed material, retire the page and drafts and follow the deletion plan.",
            ),
            note(
                "只有评审看不到分组，参与者知道何时可用助理。主持人核实同意、评审独立性、工具使用和计时分类。作答变更后须重新生成盲评页并复评。",
                "Only the reviewer is blinded. Participants know when assistance is allowed. Confirm consent, reviewer independence, tool use and timing labels. If responses change, blind and review them again.",
            ),
        ),
        card(
            "06　核算并复核",
            "06　Score and verify",
            commands(
                "analyze ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --out ../private/summary.json",
                "verify ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --summary ../private/summary.json",
            ),
            p(
                "分析按原分配，保留未使用获准工具的记录。查看每个条件的通过率、越权、评审分歧和返工，分任务及轮次检查练习与疲劳。输出路径必须新建。复核需原始方案、名单、作答和评审。",
                "Analyze as assigned, including non-use. Inspect pass rates, authority violations, disagreements and rework by arm. Look for learning and fatigue by task and period. Use fresh output paths. Verification requires the original plan, roster, responses and review.",
            ),
            p(
                "净省时只在报告范围内全部通过时计算。预定质量和风险门槛、样本设计及区间支持结论后再解释效果。披露前复查授权、小群体识别风险与撤回请求。",
                "Net savings require all deliveries in scope to pass. Interpret effects only in light of predeclared quality and risk thresholds, sample design and uncertainty. Check disclosure permission, small-group identification risk and withdrawal requests before sharing.",
            ),
            p(
                "对照新报告 <code>roster_sha256</code> 与原始名单摘要，再看 <code>interpretation.status</code>。演练、质量未全过、不足 8 人或区间下界不大于零时，不能据此宣称省时。即使显示 <code>review_site_criteria</code>，仍要核对预定的最小实际差异、质量与风险门槛及现场偏差。",
                "Compare the new report’s <code>roster_sha256</code> with the original digest. Check <code>interpretation.status</code>. Rehearsal, incomplete quality, fewer than eight people or a nonpositive interval lower bound cannot support a savings claim. Even <code>review_site_criteria</code> requires checking the registered meaningful difference, quality and risk limits, and deviations.",
            ),
            p(
                "报告的 <code>task_scope</code> 标明固定题本范围。两类任务共用四套候选，增加人数不增加独立题目。探索区间只反映这些题本下的人员差异，未重抽题目或重做区组随机分配。<code>timing_corrections</code> 汇总误记段、转入处理的毫秒数和新增超时。对照现场偏差记录，复核自由等待改计人工的影响。旧版摘要沿用原字段。",
                "Read <code>task_scope</code> before interpreting results. There are four fixed menus across two families. More people add no independent tasks. Intervals resample people given these tasks, without resampling tasks or repeating block randomization. Check <code>timing_corrections</code> against the deviation log for segments, milliseconds moved to work and extra timeouts. Only mistaken free wait adds active time. Earlier summaries retain their original fields.",
            ),
            link("../practice/report.html", "阅读合成示例", "Read the synthetic example"),
        ),
        card(
            "仅在收到撤回请求时停用",
            "Stop only on withdrawal",
            note(
                "这一步不属于正常核算。收到请求立即停止使用和分发，私下核对代号及目录。先结束该目录正在执行的操作。下面命令只作用于指定目录的整批材料，不需要方案、个人代号或姓名。",
                "Skip this step in routine scoring. On withdrawal, suspend use and distribution immediately. Check the code and folder privately and stop any operations in progress there. The command stops the entire local batch. It requires no plan, personal code or name.",
                warn=True,
            ),
            commands("withdraw ../private/pilot"),
            p(
                "确认目录出现空文件 <code>WITHDRAWN</code>。本版工具会停止核验题本、盲评、出分和复核。可重复此命令，切勿清除标记或改写原件的同意状态。命令失败时仍须停止，隔离目录并核查权限。",
                "Check for the empty <code>WITHDRAWN</code> file. This edition blocks inspection, blinding, scoring and verification. Repeating the command is safe. Keep the marker and original consent unchanged. If the command fails, keep the folder out of use and check access.",
            ),
            p(
                "命令不删除文件，无法通知评审或控制已下载、复制、备份和交给外部工具的材料。通知所有持有人停用，按约定处理题本、作答、盲评页、草稿、评审结果、备份和衍生报告，记录处理结果及无法撤回的范围。请勿用旧版工具或旧副本继续本批次。",
                "No files are deleted. The command cannot notify reviewers or control downloads, copies, backups or external tools. Notify all holders. Follow the agreed process for sheets, returns, review pages, drafts, votes, backups and derived reports. Document the outcome and any limits. Never continue from earlier software or copies.",
            ),
        ),
        '<details class="section screen"><summary>'
        + bi("错误码与处理方法", "Error codes and next steps")
        + "</summary><table><tbody>"
        + diagnostic_rows
        + "</tbody></table></details>",
        back(),
    )


def contact_sheet():
    fields = (
        ("channel", "现场咨询渠道", "Site contact for questions"),
        ("return", "私密文件交回方式", "Private return channel"),
        ("withdraw", "退出与撤回受理渠道", "How to stop or request withdrawal"),
        ("deadline", "撤回截止时间与时区", "Withdrawal deadline and time zone"),
        ("retention", "访问范围、保留期限与备份清理", "Access, retention and backup removal"),
        (
            "limits",
            "交付或汇总后可处理的范围",
            "What can be withdrawn after submission or aggregation",
        ),
    )
    inputs = "".join(
        f'<label>{bi(zh, en)}<input type="text" required id="contact-{key}" maxlength="180"></label>'
        for key, zh, en in fields
    )
    return page(
        ("主持人　/　单独交接", "COORDINATOR　/　SEPARATE HANDOFF"),
        ("制作现场联系说明", "Prepare a site contact sheet"),
        (
            "按角色各制作一份。选择接收人能读懂的语言填写。标题和标签为中英文，填写内容按原文保留。切换角色将清空表单。",
            "Make one sheet per role. Use a language the recipient can read. Headings appear in both languages and entries stay as written. Switching roles clears the form.",
        ),
        note(
            "只填写可向该角色提供的机构联系渠道与流程。不要填姓名、个人代号、分组、题目、工具配置或密钥。数据不写入方案、题本和报告。请勿分发本编辑页。",
            "Include only approved site channels and instructions for this role. Omit names, personal codes, assignments, tasks, tool settings and secrets. Entries stay outside the plan, worksheets and reports. Keep this editor private.",
            warn=True,
        ),
        '<form id="contact" autocomplete="off"><fieldset><legend>'
        + bi("接收角色", "Recipient")
        + '</legend><select id="contact-role" aria-label="接收角色 / Recipient" required>'
        + '<option value="">—</option><option value="participant">参与者 / Participant</option>'
        + '<option value="reviewer">评审者 / Reviewer</option></select></fieldset>'
        + "<fieldset><legend>"
        + bi("请使用现场批准的说明", "Use approved instructions")
        + '</legend><div class="entry">'
        + inputs
        + '</div></fieldset><section class="section"><label class="check">'
        + '<input type="checkbox" required id="contact-confirm">'
        + bi(
            "我已核实联系渠道、交接角色与撤回安排，可以向此角色提供以上信息。",
            "I checked these channels, this role and the withdrawal terms. The recipient may see these instructions.",
        )
        + '</label><div class="row"><button type="submit" id="contact-export" class="primary">'
        + bi("下载独立联系说明", "Download contact sheet")
        + '</button><button type="button" id="contact-clear">'
        + bi("清空", "Clear")
        + '</button></div><p id="contact-message" role="status"></p></section></form>',
        back(),
        script=(HERE / "contact.js").read_text(encoding="utf-8"),
    )


def recruitment():
    return page(
        ("主持人　/　分发前填写", "COORDINATOR　/　COMPLETE BEFORE USE"),
        ("招募与知情同意", "Recruitment and informed consent"),
        (
            "先确定责任人、入组条件、补偿和安全交接方式。按场所要求完成审查。以下文字供现场团队填写和审核。",
            "Identify the responsible contact, eligibility, compensation and private transfer method. Complete applicable site review. Adapt and check the draft below.",
        ),
        card(
            "邀请草稿",
            "Draft invitation",
            p(
                "我们邀请符合 <span class='line'></span> 条件的人体验四道虚构预订题。两题独立作答，另两题可使用指定助理。我们想了解核查和返工需要多少人工时间。不会下单。",
                "We invite people who meet <span class='line'></span> to try four fictional bookings. Two are manual and two allow an assigned assistant. We measure human time including checks and rework. No orders are placed.",
            ),
            p(
                "每题最多 12 分钟。含说明、练习和休息共约 <span class='line'></span> 分钟。时间和场地 <span class='line'></span>。补偿与退出安排 <span class='line'></span>。",
                "Each task can take up to 12 minutes. Allow about <span class='line'></span> minutes including briefing, practice and breaks. Time and place <span class='line'></span>. Compensation and exit terms <span class='line'></span>.",
            ),
            p(
                "可能感到疲劳或时间压力。参加由你决定，可以随时停止。拒绝或退出不影响日常待遇。提问和撤回请联系 <span class='line'></span>。",
                "You may feel fatigue or time pressure. Participation is voluntary. Stop at any time. Declining or stopping will not affect your usual services or standing. Questions and withdrawal contact <span class='line'></span>.",
            ),
        ),
        card(
            "入组前当面确认",
            "Confirm before enrollment",
            steps(
                (
                    "说明招募渠道、入组顺序、无障碍安排、退出时的补偿与停止条件。避免上下级压力，给提问和拒绝留出私密空间。",
                    "Explain recruitment, enrollment order, accommodations, compensation after exit and stopping rules. Avoid supervisory pressure and give people privacy to ask or decline.",
                ),
                (
                    "说明随机代号、分组、选择、人工时长、助理使用与评审方式。说明指定工具、账号、日志、联网和供应方保留规则。只允许提交虚构题面。",
                    "Explain coded allocation, decisions, active time, tool use and review. Disclose the tool, accounts, logs, network and provider retention. Permit only fictional task prompts.",
                ),
                (
                    "说明谁可访问数据，保留至 <span class='line'></span>，备份清除日期 <span class='line'></span>。另存身份映射和同意记录。约定汇总披露范围，个人材料不公开。",
                    "State who has access, retention until <span class='line'></span> and backup deletion by <span class='line'></span>. Separate the identity key and consent. Agree on aggregate disclosure and keep individual materials private.",
                ),
            ),
        ),
        card(
            "撤回请求",
            "Withdrawal requests",
            link("contact.html", "制作独立联系说明", "Create a separate contact sheet"),
            p(
                "说明个人代号可通过主持人单独保管的对应表关联身份。请本人留存代号和联系说明。页面退出不会自动发出撤回请求，交出记录后请按现场渠道联系主持人。主持人收到请求后按现场流程中的停用步骤操作。",
                "Explain that the coordinator can link codes to people through a separate key. Ask each person to retain their code and site sheet. Leaving a page sends no request. Anyone withdrawing after handoff should contact the coordinator, who must follow the stop procedure in the guide.",
            ),
            note(
                "事先明确受理渠道、撤回截止日和汇总后能做到的范围。收到请求后暂停使用对应数据，核对代号，处理已交出文件、评审、备份及衍生汇总，记录处理结果。页面退出只清空本页。",
                "Specify a channel, deadline and any limits after aggregation. On request, suspend use, check the code, address delivered files, reviews, backups and derived summaries, and log the outcome. The page clears only its own state.",
                warn=True,
            ),
        ),
        back(),
    )


def followup():
    return page(
        ("主持人　/　独立可选方案", "COORDINATOR　/　OPTIONAL SEPARATE STUDY"),
        ("三次回访如何发现延迟返工", "Looking for delayed rework over time"),
        (
            "四道预订题只能测当场的投入。要追踪遗漏、返工和偏好变化，需要另行同意并预先确定回访方案。",
            "The four bookings measure immediate effort. Delayed omissions, rework and preference changes require separate consent and a prospective follow-up plan.",
        ),
        card(
            "先确定比较方式",
            "Choose the comparison first",
            p(
                "预先确定回访窗口、独立的虚构延续任务、分配与对照、提示频率上限、工具记忆设置和盲评方法。评估记忆残留时考虑按人平行分组。避免跨条件共享会话。",
                "Prespecify visit windows, fresh fictional continuations, allocation and comparison groups, reminder limits, memory settings and blinding. Consider parallel groups for persistent memory. Keep conversations separate across conditions.",
            ),
            note(
                "以下时间仅为可修改的拟议设计。包内不会联络参与者、安排回访、保存长期记忆或自动汇总回访。",
                "These visits are a proposed design. The kit never contacts participants, schedules visits, keeps long-term memory or aggregates follow-up.",
            ),
        ),
        card(
            "三个可选时间点",
            "Three possible checkpoints",
            steps(
                (
                    "次日。给出合成变更通知，询问是否要重开决定。记录复核、纠错、接手时间和是否仍有未解决事项。",
                    "Day 1. Supply a fictional change and ask whether to reopen a decision. Record review, correction and takeover time plus any unresolved issue.",
                ),
                (
                    "第 7 天。改变一项持续偏好或一次性例外，分别记录错用旧偏好、无必要的追问和意外提醒。",
                    "Day 7. Change a standing preference or a one-off exception. Count stale preferences, unnecessary questions and unwelcome interruptions separately.",
                ),
                (
                    "第 28 天。再次变更授权，检查未经许可的行动。请独立评审核查最终状态，另问参与者是否愿意继续使用。",
                    "Day 28. Change permission again and check for unauthorized actions. Obtain independent final-state review and ask about willingness to continue.",
                ),
            ),
        ),
        card(
            "每轮都留有退出通道",
            "Keep an exit route at each visit",
            p(
                "每次回访前确认继续意愿。单独记录代号、轮次、条件、复核与返工分钟数、错误类型、盲评结果及失访原因类别。失访不可填零，单列各轮分母、累计投入和缺失敏感性。",
                "Renew agreement before each visit. Record code, wave, condition, review and rework minutes, error type, blind outcome and attrition category separately. Never fill missing observations with zero. Report denominators by wave, cumulative burden and missingness sensitivity.",
            ),
            p(
                "联系方式另存，到期清除。事先设定停止提醒与退出规则。跟进记录独立保存和分析，不放入当前试测的 <code>results</code>。",
                "Keep contacts separate and erase them on schedule. Define reminder and withdrawal limits in advance. Keep follow-up data and analysis outside this pilot’s <code>results</code>.",
            ),
        ),
        back(),
    )


def plan():
    inputs = [
        ("研究代号", "Study code", '<input id="study" required maxlength="48">'),
        ("工具代号", "Tool code", '<input id="agent" required maxlength="48">'),
        (
            "四人区组数",
            "Blocks of four",
            '<input id="blocks" type="number" min="1" max="100" required>',
        ),
        (
            "分配种子",
            "Allocation seed",
            '<input id="seed" type="number" min="0" max="2147483647" required>',
        ),
        (
            "题本起始语言",
            "Initial worksheet language",
            '<select id="language" required><option value="">—</option><option value="zh">中文</option><option value="en">English</option></select>',
        ),
    ]
    row = "".join(f"<label>{bi(zh, en)}{field}</label>" for zh, en, field in inputs)
    choices = "".join(
        f'<label>{bi(zh, en)}<textarea rows="3" data-key="{key}" maxlength="2500" required></textarea></label>'
        for key, zh, en in DECISIONS
    )
    js = (
        (HERE / "plan-form.js")
        .read_text(encoding="utf-8")
        .replace("__KIT__", KIT)
        .replace("__PRACTICE__", str(PRACTICE_SEED))
        .replace("__EXAMPLE__", str(EXAMPLE_SEED))
    )
    return page(
        ("主持人　/　仅限私有保存", "COORDINATOR　/　PRIVATE FILE"),
        ("封存现场试测方案", "Freeze the field plan"),
        (
            "分配前填写每一项。不要填姓名、账号、真实联系方式或任何参与者信息。网页不会发送或自动保存，刷新会丢失内容。",
            "Decide each item before allocation. Omit names, accounts, real contact details and participant data. The form sends nothing and does not autosave. Refreshing loses your work.",
        ),
        card(
            "预先确定计分办法",
            "Prespecified analysis",
            p(
                "按原分配分析每人的两组配对题。逐题核查资格、最优性、授权和计算。程序与盲评全过时按人工分钟计分，其他按 8 分钟。独立条件减去辅助条件的计分差，先按每人的两组题取平均，再按所有人取平均。",
                "Two pairs per person, analyzed as assigned. Check eligibility, optimality, authority and calculation. Charge active minutes if all program and blind checks pass, otherwise eight minutes. Average manual minus assisted charges within each person, then across people equally.",
            ),
            p(
                "实际净省时只在报告范围内全部通过时计算。至少 8 人才展示整人重抽的探索性区间。缺失或撤回时整组停算。提前查阅 <code>plans/PLAN.zh-CN.md</code>。",
                "Net savings require all deliveries in scope to pass. Exploratory whole-person intervals start at eight people. Missing or withdrawn records stop the cohort. Read <code>plans/PLAN.md</code> first.",
            ),
            note(
                "在练习与场地安排中写明如何隔离各批次。所有人使用同样四套候选和答案。请事先约定提前接触题目、计时误点、盲评休息与草稿保留的处理办法。",
                "Specify how to separate cohorts during practice and field sessions. All participants use the same four menus and answers. Decide how to handle prior exposure, timer mistakes, review breaks and draft retention before enrollment.",
            ),
        ),
        '<form id="plan" autocomplete="off"><fieldset><legend>'
        + bi("分配设置", "Allocation")
        + "</legend>"
        + '<div class="entry">'
        + row
        + "</div></fieldset>"
        + p(
            "代号以英文字母或数字开头，最多 48 位，可包含点、下划线、短横线。1 至 100 个区组。种子为 0 至 2147483647，排除演练值 72 与 27091。",
            "Use up to 48 letters, digits, dots, underscores or hyphens. Start with a letter or digit. Use 1–100 blocks and a seed from 0 to 2147483647, excluding rehearsal values 72 and 27091.",
        )
        + "<fieldset><legend>"
        + bi("现场决策", "Site decisions")
        + '</legend><div class="entry">'
        + choices
        + "</div></fieldset>"
        + '<section class="section keep">'
        + note(
            "下方确认只记录主持人的决定。请另行保存适用的场所审批与参与者同意记录。将下载的 plan.json 原件移至包外，按约定留存并清理多余副本。",
            "This confirmation records the coordinator’s decision only. Keep applicable site review and participant consent separately. Move the original plan.json outside the kit. Follow retention terms and remove extra copies.",
            warn=True,
        )
        + '<label class="check"><input type="checkbox" id="confirm" required>'
        + bi(
            "以上决定已通过现场核对，我会在入组前锁定此方案。",
            "These decisions have been checked locally. I will freeze this plan before enrollment.",
        )
        + "</label>"
        + '<div class="row"><button type="submit" class="primary" id="save">'
        + bi("下载私有方案", "Download private plan")
        + "</button>"
        + '<button type="button" id="clear">'
        + bi("清空表单", "Clear form")
        + "</button></div>"
        + '<p id="save-message" role="status"></p></section></form>',
        back(),
        script=js,
    )
