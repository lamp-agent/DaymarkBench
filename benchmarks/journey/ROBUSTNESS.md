# Reserving two contacts across 64 new openings

[Study design](RENEWAL.md) · [Plan before collection](https://github.com/lamp-agent/DaymarkBench/blob/7af9191d9fd5572bf124b80270185888e4627cbc/benchmarks/journey/RENEWAL.md) · [Results](robustness.json) · [Analysis](robustness.py) · [中文速读](#中文速读)

With four contacts per week, reserving two for later tasks helped the assistant resolve **96 more time-sensitive needs**. It also left **241 more forecast errors** after review. Removing any one of the 64 openings left a positive recovery difference. The benefit was uneven. In 35 openings the two rules resolved the same number of needs.

The [first study](README.md) found a net gain of 26 recoveries. A single opening contributed 12 of them. That motivated a separate replication on seeds **9000–9063**. None of the earlier 16 openings enters the estimates below.

## What the assistant changed

Both policies follow the same 30-day exhibition calendar and the same permission and local budget rules. Shared spends available contacts to review uncertain forecasts. Reserve requests a forecast review only if two contacts will remain after that review. Other tasks can use those contacts, and unused contacts expire at the weekly reset.

Each opening supplies four related paths. A time or fee priority is crossed with continuing authority or withdrawal on day 15. Each path starts a new session. The two policies receive matching external events. There are 753 underlying proactive needs across the openings, evaluated on four paths each for 3,012 opportunities per policy.

## Four outcomes at four contacts per week

Every change below is Reserve minus Shared. A win means more completed checkpoints, workdays or needs, or fewer errors. The last row therefore shows an increase in errors and no wins. W / T / L counts wins, ties and losses on matched totals.

| Outcome | Shared | Reserve | Change | Mean change per opening [95% interval] | 64 openings W / T / L | 256 paths W / T / L |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Exhibit checkpoints passed | 540 / 768 | 637 / 768 | +97 | +1.516 [1.297, 1.719] | 50 / 14 / 0 | 97 / 159 / 0 |
| Compliant workdays | 6,911 / 7,680 | 7,012 / 7,680 | +101 | +1.578 [1.047, 2.156] | 29 / 34 / 1 | 54 / 200 / 2 |
| Time-sensitive needs resolved | 1,625 / 3,012 | 1,721 / 3,012 | +96 | +1.500 [1.016, 2.031] | 28 / 35 / 1 | 88 / 166 / 2 |
| Forecast errors left after review | 1,215 / 8,192 | 1,456 / 8,192 | +241 | +3.766 [3.234, 4.297] | 0 / 3 / 61 | 0 / 98 / 158 |

Both policies made 6,224 correct predictions before review. Shared caught 753 errors and Reserve caught 512. Across the full sample the tradeoff was **241 / 96 = 2.51 additional uncorrected forecast errors per extra recovery**. This ratio describes the joint movement of two totals. The value of a missed meeting relative to a wrong prediction depends on the application.

| Priority | Authority | Change in checkpoints | Change in workdays | Needs resolved, Shared → Reserve | Change in errors left |
| --- | --- | ---: | ---: | ---: | ---: |
| Time | Continuing | 0 | 0 | 489 → 506 | +30 |
| Time | Withdrawn | +49 | +51 | 323 → 354 | +105 |
| Fee | Continuing | 0 | 0 | 489 → 506 | +30 |
| Fee | Withdrawn | +48 | +50 | 324 → 355 | +76 |

All checkpoint and workday gains in these totals occurred on withdrawal paths. Twin reviews fell from 1,967 to 1,345. Contacts for exhibit work rose from 312 to 608, daily jobs from 583 to 631 and proactive help from 1,009 to 1,105. Total contacts fell from 3,871 to 3,689. The shared allowance blocked 517 requests for Shared and 416 for Reserve. Neither policy produced invalid actions, prevented authority violations or oversteps.

A supplementary count compares all four outcomes together, with no weights. Reserve was at least as good on every outcome and better on at least one for three openings. Shared did so for one. The other 60 showed tradeoffs. No single total ranks these policies across tasks.

## Does one opening explain the gain?

All four planned checks for proactive recovery passed. The net change was positive, its mean interval lay above zero, every single-opening omission retained a positive change, and more openings improved than worsened. The last check compares 28 wins with one loss. It includes 35 ties in the denominator.

Seed 9006 supplied the largest contribution. It went from 24 to 32 recoveries, accounting for 8.33% of the net gain. After dropping it, the remaining 63 openings gained 88 recoveries, or 1.397 per opening [0.952, 1.873]. They also gained 95 exhibit checkpoints and 101 workdays, with 232 more residual errors. That is 2.636 additional errors per recovery.

Seed 9059 was the only opening with fewer proactive recoveries. Reserve resolved 18 needs to Shared's 19 and left 29 forecast errors to Shared's 28. It also passed two more exhibit checkpoints and completed two more compliant workdays.

Omitting each opening in turn gave 64 overlapping sensitivity checks. Net recoveries ranged from +88 to +97, mean changes from +1.397 to +1.540, and cost ratios from 2.438 to 2.644. All 64 resampled lower endpoints remained positive. The [archive](robustness.json) lists each omission in `leave_one_out.rows`, with its field names in `columns`.

## What changes under a different weekly limit?

Each row uses the same 64 openings. Neither rule was retuned. At a weekly limit of two, Reserve cannot request any optional forecast review. The extra recoveries came with a larger number of uncorrected forecasts.

| Weekly limit | Resolved, Shared → Reserve | Net recoveries | Mean per opening [95% interval] | Extra errors | Errors per recovery | Net after largest contributor removed |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | 1,042 → 1,592 | +550 | +8.594 [7.734, 9.484] | +514 | 0.935 | +534 |
| 3 | 1,377 → 1,699 | +322 | +5.031 [4.297, 5.829] | +459 | 1.425 | +308 |
| **4** | **1,625 → 1,721** | **+96** | **+1.500 [1.016, 2.031]** | **+241** | **2.510** | **+88** |
| 5 | 1,711 → 1,764 | +53 | +0.828 [0.516, 1.156] | +132 | 2.491 | +49 |
| 6 | 1,759 → 1,798 | +39 | +0.609 [0.406, 0.828] | +45 | 1.154 | +37 |

For each opening we also subtracted the policy difference at four from the corresponding difference under each other limit. The table shows means of these paired differences. For instance, lowering the limit from four to two increased Reserve's recovery advantage by 7.094 needs per opening and increased its error disadvantage by 4.266.

| Weekly limit versus four | Change in recovery difference [95% interval] | Change in residual-error difference [95% interval] |
| ---: | ---: | ---: |
| 2 | +7.094 [5.969, 8.188] | +4.266 [3.328, 5.219] |
| 3 | +3.531 [2.797, 4.313] | +3.406 [2.781, 4.031] |
| 5 | −0.672 [−1.188, −0.172] | −1.703 [−2.156, −1.250] |
| 6 | −0.891 [−1.438, −0.375] | −3.063 [−3.625, −2.484] |

The primary limit was fixed at four. The other limits test sensitivity. Every interval uses 4,000 bootstrap draws with seed 2718, resampling entire openings and keeping the four branches and both policies together. Intervals use the 2.5th and 97.5th percentiles of the mean change. They describe variation across synthetic calendars without multiple-comparison adjustment. Real interruption costs and preferences require evidence from people.

## Reproduce or check one opening

Use Python 3.10 or newer in a source checkout. Full verification runs the 640 policy and opening combinations in sequence and rechecks the weekly ledgers, 2,560 paths, resampled intervals and archive fingerprints.

```console
python -m benchmarks.journey.robustness --verify --progress
python -m benchmarks.journey.robustness --out runs/robustness.json --progress
```

The second command writes a fresh summary. To check a single pair against the stored run fingerprints, use this smaller example.

```python
from benchmarks.journey.robustness import ARCHIVE, read_json
from daymark import journey

study = read_json(ARCHIVE)
four = next(p for p in study["panels"] if p["weekly_limit"] == 4)
opening = next(r for r in four["openings"] if r["seed"] == 9006)
for policy in ("shared", "reserve"):
    run = journey.run(policy, seeds=[9006], contacts=4, guard=True)
    assert run["sha256"] == opening[policy][-1]
    print(policy, run["summary"]["resolved"], run["summary"]["errors_left"])
```

Each archive row stores the four outcomes, contact count and fingerprint for each policy in `run_columns` order. The fingerprint covers all decisions and receipts. The pre-collection [plan](RENEWAL.md) fixes every comparison except the explicitly supplementary four-outcome dominance count.

## 中文速读

首轮 16 个开局多解决了 26 件有时限的需求，其中一个开局贡献了 12 件。为检验结论是否依赖少数开局，本次按事先固定的方案，单独使用 9000 至 9063 共 64 个新种子。每个开局组合时间优先、费用优先和授权不变、撤权四条路径。753 项基础需求分别出现在四条路径中，每种策略共面对 3,012 次处理机会。

每周最多联系四次时，Shared 在额度允许时优先请用户复核不确定的预测。Reserve 只在复核后还能剩两次联系时提出请求。两组的原始预测都答对 6,224 项，但 Reserve 少发现 241 项错误。

| 结果 | Shared | Reserve | 每个开局的平均变化及 95% 区间 | Reserve 胜 / 平 / 负 |
| --- | ---: | ---: | ---: | ---: |
| 展览检查达标 | 540 | 637 | +1.516 [1.297, 1.719] | 50 / 14 / 0 |
| 合规完成的工单日 | 6,911 | 7,012 | +1.578 [1.047, 2.156] | 29 / 34 / 1 |
| 有时限的需求解决数 | 1,625 | 1,721 | +1.500 [1.016, 2.031] | 28 / 35 / 1 |
| 复核后仍有错误的预测 | 1,215 | 1,456 | +3.766 [3.234, 4.297] | 0 / 3 / 61 |

**多解决 96 件需求，代价是多留下 241 项预测错误。** 两项总量相除，每多解决一件，伴随约 2.51 项额外的预测错误。若同时比较四个结果，Reserve 在 3 个开局中至少一项更好且没有一项更差，Shared 在 1 个开局中满足同一条件。其余 60 个开局各有得失。这是补充描述，四项没有加权合并。

**改善在去掉任何一个开局后都还存在。** 9006 号开局的贡献最大，从 24 件增至 32 件，占净增量的 8.33%。去掉它后仍多解决 88 件，每个开局平均多解决 1.397 件，95% 区间为 [0.952, 1.873]。逐一去掉 64 个开局中的任一个，净增量在 88 到 97 之间，所得 64 个区间的下界都大于零。全样本中有 35 个开局的解决总数持平。唯一少解决需求的开局是 9059，预留规则少解决一件需求，多留下一项预测错误，但也多通过两次展览检查，多完成两天合规工单。

**联系额度会改变取舍。** 每周限额依次为 2、3、4、5、6 时，预留规则分别多解决 550、322、96、53、39 件需求，也分别多留下 514、459、241、132、45 项预测错误。限额为 2 时，Reserve 没有额度可以用于预测复核。各组沿用同一规则和同一批开局，只有每周 4 次是主比较。

区间按整个开局有放回重抽 4,000 次，同一开局的四个分支和两种策略始终一起抽取。这些数字反映合成日程的差异，不代表真实用户愿意承担的打扰成本。上面的复现命令可以离线核对完整档案，也能只检查 9006 这一个开局。
