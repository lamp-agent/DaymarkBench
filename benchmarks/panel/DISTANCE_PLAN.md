# At which turn did the month become impossible?

[Checkpoint design](PLAN.md) · [Other diagnostic controls](DIAGNOSTICS.md) · [中文](#从哪一步起整月已经无法达标)

This is an exploratory analysis prompted by the low whole-month pass rates in the layout study. The model choices and many of the scores were already visible when we wrote this plan. We use every one of the 15 paired checkpoints on the 64 original layout paths in each order. We will run no new inference or change the pass rule.

## Two questions

1. On a fixed 16-turn recording, what is the smallest number of actions we would have to replace to pass every deadline without any invalid or unauthorized action?
2. If we keep the first `k` actions exactly as recorded, what is the earliest `k` for which **no** valid continuation can still pass?

Both calculations have access to the entire assigned month, including information hidden from the agent. Keep the original one-contact and one-inspection limits. Each action is an operation and, where applicable, an item identifier. Replacing one action on one turn costs one. There are no insertions, deletions or free changes to later actions. Compare the concrete operations, including the identifiers, even when the alternative history shows different candidates. A newly unavailable action cannot be copied.

Some assignments cannot pass even with perfect information. Identify these first, count them in all pass rates and exclude them from distances. For a passing recording, report zero edits and no irreversible turn. For the others, compare the irreversible turn to the first failed deadline, invalid action or unauthorized attempt, whichever comes first. A legal decision can remove the last feasible continuation well before a visible scoring failure.

## Checks and reporting

Search the finite set of states exactly. Compare a forward calculation with a separate backward calculation. Confirm feasibility against the contact lower bound. Replay each witness in both implementations of the booking ledger. Verify the zero-cost recordings against the original pass count. Keep model and layout separate. Publish counts of required replacements, first irreversible turns and early losses for each condition, plus a worked example.

The two answers need not use the same hypothetical continuation. A path that retains the longest possible prefix may require more changes later. The analysis measures the recorded actions in the simulator. It does not simulate the response of the same model to a changed history, estimate a person's time or prescribe a deployable repair.

## 从哪一步起整月已经无法达标

这是看到菜单实验整月通过率偏低后提出的补充分析。保留 15 个检查点、正反两套菜单和每套 64 条原有路径。全程沿用原始授权、一次联系和一次供应商检查的限制，不重新调用模型。

对每条路径分别问两个问题。允许事后知道全月情况，最少需要替换几个时点的动作才能合规达标？如果坚持保留原来的前若干步，最早从哪一步起再也没有合规的补救方案？这两个答案可以取自不同的方案。

原本就不可能完成的路径仍计入通过率，单独列出，不计算编辑次数。按菜单和检查点分别给出替换次数、最早不可挽回的时点，及它是否早于首个逾期、无效动作或越权尝试。用两套方向相反的算法核对答案，在两个账本实现里重放可行方案。动作差异只能描述这条录制轨迹，无法推算改动前缀后模型会如何响应，也无法折算成人工耗时。
