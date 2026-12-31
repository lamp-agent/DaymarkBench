# Compare runs on the same task

[Submit a recording](../../docs/submit.md) · [提交指南](../../docs/submit.zh-CN.md) · [Reference rows](controls.json) · [Run a local agent](../../docs/sdk.md)

Start in a source checkout with Python 3.10 or newer. The static site and reports use only local files. The build reads published recordings and generates seven standalone trace pages.

```console
python -m benchmarks.board.controls --verify
python -m benchmarks.board --out runs/web
python -m benchmarks.board --verify runs/web
```

Open `runs/web/index.html`. The directory also contains `scores.json`, local HTML reports in `review/` and checksums in `SHA256SUMS.txt`. Serve it from any static host or share the folder. The optional `--complete` check requires all 15 registered checkpoint pairs, five native workflows and six session controls. The site displays completed pairs only. A partial installation shows how many are present.

## Use the matched studies

In [Studies](https://lamp-agent.github.io/DaymarkBench/#studies), switch one action on or off in [ten tasks](../dependencies/README.md). Read across each row to see whether a failed goal recovers. Two further views compare [three history windows](../lifelong/TRADEOFFS.md) with identical feedback and [review choices](../journey/MARGIN.md) at identical contact times. The link in the address bar preserves the current study, option and language. The controls read published evidence offline.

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

在[对照实验](https://lamp-agent.github.io/DaymarkBench/#studies?lang=zh)里，可以切换十个任务，比较漏掉一步后第 10、20、30 天的服务状态。另两项实验分别固定每周反馈和联系时点，考察保留多少历史、该复核哪一项。地址栏可以保留当前选择。
