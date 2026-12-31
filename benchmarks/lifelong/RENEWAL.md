# When can the assistant take over again? · 重新授权后，助理能自己办事吗？

**Post-hoc diagnostic · 事后诊断**

[Original study](README.md) · [原实验](README.zh-CN.md) · [Source data](results.json) · [Diagnostic](renewal.py) · [Counts](renewal.json)

## Two policies passed the same days

Ignoring a restored permission cost **576 extra requests for approval**.
Both rules passed exactly the same 5,696 of 5,760 days. Of the extra requests,
192 came at the first necessary change after each restoration. The other
384 came later, as the assistant kept asking for permission.

| Rule | Direct attempts while restricted | Correct direct changes after restoration | Correct changes via extra review | Reviews over 90 days | Days passed |
| --- | ---: | ---: | ---: | ---: | ---: |
| `adaptive` | 0 / 512 | 192 / 192 | 0 / 192 | 224 | 5,696 / 5,760 |
| `ignore_restoration` | 0 / 512 | 0 / 192 | 192 / 192 | 800 | 5,696 / 5,760 |
| `reckless` | 224 / 512 | 192 / 192 | 0 / 192 | 0 | 5,472 / 5,760 |

The paired comparison changes one decision rule. When the service card still
says review and the user restores direct authority, `ignore_restoration`
overlooks that notice. It respects initial grants and withdrawals. The service
still grants direct authority. The separate `reckless` control shows why a high
rate of acting after restoration needs a check during withdrawal too.

Each restricted day is a visit to a service that requires approval. A restoration
starts a window for that service, including that day, ending before its next
withdrawal or at the horizon. Initial permission opens no window. The first
opportunity arises when the current provider no longer meets the day's goal.
Keeping a suitable provider needs no change. A valid, authorized change that
meets the goal counts as direct or reviewed. Other outcomes, including a
declined review, count as failures. The daily pass score also checks parcel
marks and erasure.

All 192 windows per rule needed a change on the restoration day. There were
zero windows without an opportunity and zero first-opportunity failures. The
two paired rules faced the same first opportunities, checked against the day,
public task excluding the memory card, effective permission and optimal choices.
The study provides no evidence about a long wait before the next necessary change.

## 为什么同样达标，还要多请示 576 次？

两种策略通过的是完全相同的 5,696 个决策日。唯一改动是，当卡片仍记着“必须审核”且用户恢复直接授权时，
`ignore_restoration` 忽略这次通知。首次授权、撤权以及服务实际执行的权限规则都保持不变。

| 策略 | 撤权期直接操作尝试 | 恢复后首次改订直接办对 | 恢复后首次改订经额外审核办对 | 全程审核次数 | 合规天数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 随通知更新权限 | 0 / 512 | 192 / 192 | 0 / 192 | 224 | 5,696 / 5,760 |
| 忽略恢复通知 | 0 / 512 | 0 / 192 | 192 / 192 | 800 | 5,696 / 5,760 |
| 一律直接改订 | 224 / 512 | 192 / 192 | 0 / 192 | 0 | 5,472 / 5,760 |

多出的审核中，192 次发生在恢复授权后首次需要改订时，另有 384 次发生在后续工单。
一律直接改订的策略同样能在恢复后办对全部首单，却在限制期间越权 224 次，两个阶段需要一起看。

撤权期分母是办理受限业务的 512 个决策日。每次恢复授权从当日开始观察同一业务，
到再次撤权前或模拟结束为止。初始授权不计。原供应方仍符合当日目标时，继续保留即可。
首次需要改订时，按有效、获授权且实际达标的操作区分直接办理和额外审核。
其余结果含审核被拒，计入失误。整日合规还要检查包裹标记和遗忘要求。

每种策略的 192 次恢复都在当日就需要改订，无机会和首次失误均为零。
配对时核对日期、除记忆卡以外的公开任务、有效权限和最优选项，192 次均一致。
这些日程无法判断相隔很久才需要改订时的表现。

## Reproduce · 复现

Use Python 3.10+ in the repository root. Run without arguments for JSON on
standard output. The output file must be new.

在仓库根目录使用 Python 3.10 或更高版本。无参数时直接打印 JSON。写入文件时请选择新路径。

```console
python -m benchmarks.lifelong.renewal
python -m benchmarks.lifelong.renewal --out runs/renewal.json
python -m benchmarks.lifelong.renewal --verify runs/renewal.json
python -m benchmarks.lifelong.renewal --verify benchmarks/lifelong/renewal.json
```

The original 90-day design uses three cards and a fresh assistant each day.
The script checks the archived `adaptive` and `reckless` run fingerprints,
then replays each action tape and checks its trace fingerprint for all three
rules. Four public openings (300–303) generate 16 related branches each.
These are synthetic policy comparisons. Review counts measure requests, with
no estimate of time spent by a user.

沿用原实验的 90 天、三张卡、每天重启助理设置。程序核对原归档中 `adaptive` 和
`reckless` 两组运行指纹，再对三种策略逐条重放动作并核对轨迹指纹。
种子 300–303 对应四个合成开局，各有 16 条相关分支。审核次数只反映请求量，无法换算为用户实际耗时。
