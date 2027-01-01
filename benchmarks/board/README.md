# Compare runs on the same task

[Submit a recording](../../docs/submit.md) · [提交指南](../../docs/submit.zh-CN.md) · [Reference rows](controls.json) · [Run a local agent](../../docs/sdk.md)

Start in a source checkout with Python 3.10 or newer. The static site and reports use only local files. The build reads published recordings and generates seven standalone trace pages.

```console
python -m benchmarks.board.controls --verify
python -m benchmarks.board --out runs/web
python -m benchmarks.board --verify runs/web
```

Open `runs/web/index.html`. The directory also contains `scores.json`, local HTML reports in `review/` and checksums in `SHA256SUMS.txt`. Serve it from any static host or share the folder. The optional `--complete` check requires all 15 registered checkpoint pairs, five native workflows, their order comparison and six session controls. The site displays completed pairs only. A partial installation shows how many are present.

## Use the matched studies

You can open [Studies](https://lamp-agent.github.io/DaymarkBench/#studies?study=dependencies&item=exhibit) in either language. Each control reads local evidence. The URL retains the language, selected example and intervention. Try these questions.

* [What breaks after a missed action?](https://lamp-agent.github.io/DaymarkBench/#studies?study=dependencies&item=exhibit) Compare nine service states across three deadlines for each of [ten tasks](../dependencies/README.md).
* [Which history survives a preference change?](https://lamp-agent.github.io/DaymarkBench/#studies?study=changes&item=ramp) Compare [three memory windows](../lifelong/TRADEOFFS.md) with identical weekly feedback.
* [Which forecast is worth checking?](https://lamp-agent.github.io/DaymarkBench/#studies?study=selection&item=priority) Keep [contact dates](../journey/MARGIN.md) fixed. Then separate the effects of a [prediction and the choice of what to review](https://lamp-agent.github.io/DaymarkBench/#studies?study=signals&item=P).
* [When should the assistant speak?](https://lamp-agent.github.io/DaymarkBench/#studies?study=timing&item=25) Vary how often the meeting invitation changes. Compare needs resolved, false alerts and safe outcomes.
* [Which service gets the first chance to ask?](https://lamp-agent.github.io/DaymarkBench/#studies?study=calendar&item=PLA&slot=1) Change the order of three tasks, then move the forecasts. Compare all [24 schedules](../journey/ORDER.md) using the same four contacts a week.
* [Can an agent meet more deadlines by always choosing A?](https://lamp-agent.github.io/DaymarkBench/#studies?study=menu&item=smol2_17) Reverse the menu and inspect how often the agent makes invalid requests and how many changes it needs to finish.
* [When was recovery still possible?](https://lamp-agent.github.io/DaymarkBench/#studies?study=recovery&item=inspection&plan=nearest&turn=14) Start on day 26. Switch to the original actions and revisit day 3 to see what happened to the only inventory check. The alternative is a hindsight calculation.
* [Would the same workflow pass a different month?](https://lamp-agent.github.io/DaymarkBench/#studies?study=workflow&item=langgraph&opening=pickup-703&branch=1011&pair=ft) Pick one of 16 branches. Follow the first choice that changed, the first different submission after review and the dates each run missed. The [study](../workflow_order/README.md) keeps the original run (F), a fresh original-order run (T) and a reversal (R). Use `pair=fr`, `tr` or `ft` to compare two of them. The four bits of `branch` select initial priority, a lasting request, withdrawal of direct permission and a supplier cancellation.
* [Does a second opinion help?](https://lamp-agent.github.io/DaymarkBench/#studies?study=survey&item=a&reviews=4) Change the number of reviews or swap the two forecasters. The records come from an [existing survey](../twin/SECOND_OPINION.md).

## Read a row

First choose a task and allowance. Use the tabs to inspect the task result, authority and action validity, or resource use. Within a group, a higher task score comes first. Equal scores share a rank. Filtering changes the displayed comparison group. The menu-order study keeps the registered checkpoint order and pairs each model with itself.

* The task, scenario digest, acquisition family and sampling mode must match within a ranked group. Two rows from different groups can share a simulator while exposing different choices to the model. The comparison tool subtracts totals. Use the [paired replay](../../docs/sdk.md) to locate changes on individual trajectories.
* Personal and Proactive count individual violations. Lifelong counts decisions. Twin counts unauthorized upgrade attempts per offer and malformed packets per decision. Delegation and Transfer count paths with at least one violation. Contact counts refer to requests for attention. In Twin, Lifelong and Transfer the corresponding column counts reviews.
* Decision totals include repeated histories. A single Twin decision forecasts eight quotes. The fixed memory and layout studies reuse identical prompts within a condition. They can have many fewer model requests than simulated decisions. For the CPU scorers, a call is a next-token scoring operation. Timing is local provider time in seconds. A missing counter stays empty.
* Project rules are rebuilt from the source tree. The five workflow implementations and the six session controls answer different questions. Only workflows choose and review local tool actions. Community submissions are checked as data. Publication of their traces does not authenticate their declarations. No private-task result is accepted through the public exchange format.

For a single built-in control, run `python -m benchmarks.board.controls --verify --spot studio patient`. Its scenario and record digests must match the published row. Model and workflow rows link to their own evidence. Replaying those actions requires no model or third-party runtime.

## Publish accepted entries

After a submission passes review and is merged, use a clean checkout of the new default branch. Keep the source revision and the digest printed by the build in the publication log. Generate an empty destination with `--out runs/web --complete` and check it with `--verify runs/web --complete`. Review the new group, its provenance, trace and contact budget in both languages. Confirm that the old groups retain their scenario digests.

Update the existing `gh-pages` branch in a separate clean checkout. Copy the contents of `runs/web` including `.nojekyll`. Stage only the files in `SHA256SUMS.txt` plus the checksum file, preserving bytes and line endings. Compare the staged inventory with that list. Publish a normal commit naming the source revision. Check the deployed checksum list and open a filtered link on the public site. Incoming submissions never publish themselves.

## 中文说明

先选择任务和预算，再比较同组记录。权限违规的分母随协议变化。持续委托与任务迁移统计发生过违规的路径，数字分身按报价统计越权、按整批预测统计格式错误。一次预测决策覆盖八份报价。模型调用次数和模拟决策数分开记账，未记录的开销不填零。规则对照、模型条件、工作流、纯会话对照和第三方提交分别展示。

在仓库根目录运行上面三条命令，打开 `runs/web/index.html`，选择“中文”。完整目录可以离线使用。提交公开结果请参考[中文指南](../../docs/submit.zh-CN.md)。

在[对照实验](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=dependencies&item=exhibit)里，可以比较十个任务漏掉一步后第 10、20、30 天的服务状态，也能比较同一组反馈下的记忆策略、不同干预时机，以及把有限的复核机会用在哪些预测上。地址栏保留语言、实验与当前选项。

* 打开[第 26 天的库存检查](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=recovery&item=inspection&plan=nearest&turn=14)，切回原记录，再看第 3 天。两次检查之间相隔 23 天，只有一次检查额度。替代方案使用了事后已知的信息。
* 查看[始终选 A 的模型](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=menu&item=smol2_17)。反转菜单后多完成了多少次交付？需要修改多少步才能合规完成整个月？
* 打开[同一工作流的三次记录](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=workflow&item=langgraph&opening=pickup-703&branch=1011&pair=ft)，点选一格，查看该月的初始偏好、后续要求、授权与取消情况。可以对照模型最早在哪一步改变了选择，审核后提交的动作何时不同，以及哪次交付没有办好。链接里的 `branch` 是四位路径编号，`pair` 可选原序与反序（`fr`）、重跑与反序（`tr`）、原序与重跑（`ft`）。
* [把复核预测移到最前面](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=calendar&item=PLA&slot=1)，再改动展览、工单和提醒三者的先后。24 种顺序共用 64 个开局，每周都只能联系用户四次。
* 在[已有问卷](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh&study=survey&item=a&reviews=4)上交换预测者与复核者，或改变每人复核的题数。数据来自既有研究，与新试点分开。
