# 真人试点离线包

[English](README.md) · [试测设计与计分](../human/README.zh-CN.md) · [预登记清单](../human/PLAN.zh-CN.md)

把核查、纠错、接手和等待都算上，允许使用助理能少花多少人工时间？每人完成两组配对预订题，按区组平衡题本和先后顺序。每份交付都要通过四项程序检查和对应的独立盲评。

主持人接收 **DaymarkBench-Human-Pilot.zip** 和 **DaymarkBench-Human-Pilot.sha256**。包内只有虚构题目与合成演练，没有真人作答或真人省时结果。

## 打开发布包

1. 对照发布的 SHA-256 校验值核对 ZIP。解压至代码仓库以外的私有目录。打开 **START.html**，可切换中英文，起始页可打印为一张 A4 纸。
2. 参与者演练、盲评演练和合成报告都能直接在浏览器中打开。参与者题本没有参考答案，盲评演练使用另一套候选。合成报告基于固定案例，练习操作不会改写它。
3. 主持人在含 `pilot.py` 的目录运行 `python pilot.py check`，核对内容清单并复算合成报告。只需 Python 3.10 或以上版本。无需下载仓库、安装依赖或模型，也不用注册账号或联网。

演练时核对浏览器下载位置。离线页面保存的文件也可能在联网后自动同步。为每人选用不自动同步、仅本人可访问的目录。共用电脑时，换人前切换独立账户，确认看不到前一人的下载和历史。

下载文件的权限由浏览器和系统环境决定。`pilot.py` 不修改 Windows 访问权限。在 Linux 和 macOS 上，命令为新建的文件和目录请求仅限所有者访问的权限，现有权限不变。请核实实际访问范围。

| 材料 | 分发范围 |
| --- | --- |
| `START.html`、`host/`、`plans/`、`source/`、`pilot.py`、`MANIFEST.json` | 仅主持人 |
| `practice/participant.html`、`practice/reviewer.html` | 仅练习，各自只接收本角色页面 |
| `practice/report.html`、`practice/summary.json` | 主持人查看计分示例 |
| `handouts/participant.html` | 参与者，另附本人的单份题本与现场说明 |
| `handouts/reviewer.html` | 独立评审，另附新生成的盲评页与现场说明 |
| `participant-site.html`、`reviewer-site.html` | 由主持人单独导出，各角色只收对应的联系说明 |

## 主持人单独演练

在解压目录里运行下列命令。输出目录必须是尚不存在的新目录，放在工具包、代码仓库和其他研究目录之外。无需提供方案、作答或其他材料。

```console
python -I -S -B pilot.py drill --out ../pilot-drill
```

打开 **../pilot-drill/OPEN.html**，依次查看四份题本、模拟作答、名单、盲评页、模拟投票和计分摘要。整个目录含有模拟答案，仅供主持人查看。`consent` 与 `independent` 均为模拟字段，没有真人参加或独立评审。

16 道题中有 14 道进入盲评。1 道中途放弃，1 道纠正 30 秒计时误记后超时。另有一次越权预订和一次模拟评审漏判的计算错误。**独立完成和允许使用助理两种条件下，各有 6 道通过、2 道未通过。** 摘要分别报告实际投入与计分时间，净省时和区间留空。

可在原解压目录按以下步骤复核。新生成的两份文件应分别与 `review.html`、`summary.json` 一致。

```console
python pilot.py inspect ../pilot-drill --practice
python pilot.py blind ../pilot-drill --practice --out ../pilot-drill/replay.html
python pilot.py analyze ../pilot-drill --practice --review ../pilot-drill/synthetic-votes.json --out ../pilot-drill/replay.json
python pilot.py verify ../pilot-drill --practice --review ../pilot-drill/synthetic-votes.json --summary ../pilot-drill/summary.json
```

最后可运行 `python pilot.py withdraw ../pilot-drill --practice` 练习停用。此后不能在该目录继续计分和复核，已生成的文件仍在。再次演练请另选新目录。

## 另行练习人工交接

评审看不到分组、耗时和身份。参与者本人知道哪一题允许使用助理，主持人掌握分配名单。三方材料分别保管。每次演练沿用相同的公开题本，请使用单独的工作目录，避免混入上次练习的文件。

评审可在任意一项下载私有草稿，关闭页面前先确认文件已保存。重新打开同一评审页，核对批次，重新确认独立性后载入本人最新的草稿。只把完成后下载的最终评审 JSON 交给主持人。草稿不能用于计分，误交会提示 `PILOT_DRAFT`。遇到退出、撤回或重新发题，按约定处理旧页面、草稿和已交副本。

检查未通过时，请查阅 `host/guide.html` 的错误码说明。`PILOT_WITHDRAWN` 表示应停止本组分析并执行撤回流程。请勿替换缺失记录或改写同意状态。

打开 `host/guide.html` 查看完整步骤。主持人可以生成四份合成题本，收回演练记录后生成新的独立盲评页。每步都带上 `--practice`，输出放在包外的私有目录。第一份题本与起始页链接的练习文件一致。

```console
python pilot.py prepare --practice --out ../pilot-practice
python pilot.py inspect ../pilot-practice --practice
```

完整演练结束后，如需演练撤回，可运行 `python pilot.py withdraw ../pilot-practice --practice`。这份演练目录将停用，下一次演练请选择新目录。

## 发起正式试测前

每批试测使用独立的私有目录。新批次须放在既有试测和演练目录以外，已停用的目录也不能用来存放新批次。

按场所要求确定审查、招募和同意流程。明确撤回请求由谁处理、文件与备份保存多久、哪些汇总能公开。入组前通过 `host/plan.html` 填写 13 项现场决策，把下载的私有 `plan.json` 移至包外并封存。每个区组分配四人，人数和停止条件由组织者事先确定。

```console
python pilot.py prepare --plan ../private/plan.json --out ../private/pilot
```

把 `prepare` 输出中 `--roster-sha256` 后的 64 个字符单独保存，注明日期。下列命令里的 `HASH` 都要换成这串字符。请勿用 ZIP 校验值或自行计算名单文件的摘要替代。丢失原值时暂停分发和计分。

```console
python pilot.py inspect ../private/pilot --plan ../private/plan.json --roster-sha256 HASH
```

`inspect` 只读核对原方案和每份外发题本，不打开参与者交回的记录。用 `host/contact.html` 分别生成参与者与评审者的独立联系说明。选择接收角色后再填写，切换角色会清空表单。只写获准提供的现场渠道和期限，勿填姓名、个人代号、题面或分组。将导出的单页保存在包外，核对后随对应须知发放。保留现场同意流程，向参与者说明主持人可通过另存的对应表关联身份，请参与者保留代号。

同一种子下，两类任务在所有区组复用四套候选和对应答案。练习用单独材料，分场隔离已答和待答人员，禁止交流题目或转发文件。事先约定提前接触材料时如何暂停、记录与处理。

由现场另行提供并说明获准使用的助理。工具包不会联络参与者或调用模型。每人只拿到自己的题本。分配名单、身份对应表、作答与评审文件均须私下保管。依主持说明完成收集、盲评、核算与复核。缺失或撤回时停止整组出分。每题人工限时 8 分钟，总用时限时 12 分钟。只在报告范围内所有交付均通过时计算实际净省时。

发出请求即算使用助理。若未发请求却误点助理计时按钮，参与者可选“没用”，核对并确认误记。原始时段、决定和状态完整保存。误记段按人工处理，只有自由等待改计时增加人工时间。达到 8 分钟按超时计，不送盲评，已提交的越权决定仍计入风险。任何时候都可直接退出。

自由等待期间，点复制按钮会恢复沟通计时，操作题面或答题控件会恢复核查。网页无法判断何时开始看外部回复，阅读前请主动切回核查。

## 盲评与复核

按主持流程收齐作答。生成盲评页后，等独立评审交回最终文件并另存为 `votes.json`，再运行后两条命令。每步都核对原始方案和分配摘要。盲评页默认使用方案语言，可加 `--lang en` 或 `--lang zh`。

```console
python pilot.py blind ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --out ../private/review.html
python pilot.py analyze ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --out ../private/summary.json
python pilot.py verify ../private/pilot --plan ../private/plan.json --roster-sha256 HASH --review ../private/votes.json --summary ../private/summary.json
```

新报告中，`roster_sha256` 可与单独留存的名单摘要对照。`timing_corrections` 汇总纠偏段数、各类别转入人工处理的毫秒数和新增超时。`task_scope` 说明区间只反映这四套候选下的参与者差异。增加人数不会增加独立题目，重抽也未重复区组随机分配。前两版题本和既有报告可用原方案复核。旧版的 `inspect` 与 `verify` 未提供外存摘要时会提示核验范围，旧报告保留原字段。

查看 `interpretation.status`。演练、质量未全过、不足 8 人或区间下界不大于零时，不能据此宣称省时。即使显示 `review_site_criteria`，仍要按方案核对最小实际差异、质量与风险门槛及现场偏差。

`host/longitudinal.html` 提供次日、第 7 天和第 28 天的独立回访设计，需要另行确定方案并征求同意。四题试测只测量当场投入。

## 收到撤回请求时

退出网页只清空本页，不会通知主持人。交付后请使用联系说明中的渠道撤回。主持人立即暂停使用与分发，私下核对代号和批次，结束该目录正在进行的操作。**仅在撤回时**运行 `python pilot.py withdraw ../private/pilot`。无需原方案或个人资料。确认目录中出现空文件 `WITHDRAWN`。运行失败也要立即停用，隔离目录并检查权限。

该标记阻止本版工具对整批材料继续核验题本、生成盲评、计分和复核。重复执行安全。请勿删除标记、改写同意状态或使用旧版本和旧副本继续出分。命令不删除文件，无法通知评审或控制已经下载、复制、交给外部工具或备份的材料。通知各持有人停用，按约定处理作答、评审页、草稿、投票、汇总及备份，记录结果和处理范围。

## 从源码生成

在仓库根目录运行。请选用一个全新的目录，里面只存放两个发布文件。

```console
python -m benchmarks.fieldkit --out ../pilot-release
python -m benchmarks.fieldkit --verify ../pilot-release
```

生成器只打包列明的源码、研究材料和已核对的合成示例，固定时间戳和归档信息。校验时与当前源码生成的两个文件逐字节比对，再在隔离的 Python 进程中检查解压件。随包附有源码许可。
