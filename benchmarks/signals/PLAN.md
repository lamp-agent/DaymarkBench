# Can an earlier work order help forecast a purchase?

**Registered study · `journey-signals-1` · 跨任务记忆实验方案**

The [shared calendar](../journey/README.md) links an assistant's tasks through
one session, permission changes and a weekly contact limit. Its original
purchase forecast also supplies a profile and past choices. Here we remove
both. We ask what can be inferred about willingness to pay for a faster
service from priorities given for **other work** in the same month.

## Link known in the simulator, hidden from the forecaster

The original [person](../../daymark/journey/engine.py) has an initial
preference for time or price on one of three work services. That service
varies by opening. The same initial preference is linked to the simulated
pace that affects choices on eight household and work quotes. Other service
priorities add noise. New service instructions can supersede earlier ones.
A later change in the user's spending behavior is shared by all branches.

We know this mechanism. The fitted rules below receive no pace, target
service identity, simulator probabilities, condition name, user key, seed,
branch, trace, true choices or purchase history at prediction time.
A transferable relationship is present by construction. This experiment
measures its recoverability and the consequences of applying a specific
memory policy. It cannot establish such a link for real people.

## Split, observations and controls

Freeze this plan and the implementation before fitting or collecting results.
Use only seeds 0–3 during development. Fit once on **256 openings
48000–48255**, with the two possible initial priorities and continuing grants.
Test once on **64 new openings 49000–49063**, both priorities and both
permission branches. No filtering, seed replacement or fitting on test data.

Reuse the four original engines, all 208 turns, the four-contact weekly
limit, the authorization check and the Reserve assistant on the three
non-forecast tasks. Each branch starts fresh. Before a forecast, clear
the direct profile and all purchase history. The forecaster receives only
the day, eight public quotes and a list of service priorities. Each priority
must come from an instruction already observed by the assistant on that
path or in the explicitly paired control below. On day 2 two services have
given an initial priority. On days 9, 16 and 23 all three have done so.

* **Pooled** receives no work instructions.
* **Initial** retains the first explicit priority per work service.
* **Latest** replaces each with the latest explicit standing instruction.
  Ignore one-off exceptions and corrections in this predictor. Actual work
  orders still use the full instructions.
* **Exchanged** receives Initial's priorities at that time from the paired
  path with the opposite starting priority. Use the same opening and grants.
  No later update can enter an earlier forecast. This is a targeted mismatch,
  not a draw from an independent population.

Use work instructions up to and including the work turn earlier on the
forecast date. The existing calendar reverses the linked service's priority
at its third visit and restores it at its fifth. For this particular rule,
Latest must equal Initial on days 2, 16 and 23, and Exchanged on day 9.
Check these identities and count day 2 inputs that actually change on
exchange. Keep paths on which the linked service has yet to appear. The
Latest contrast can only measure the effect of this one temporary reversal.

For every method, submit the eight probabilities without a direct purchase.
If more than two weekly contacts remain, request exactly one review, choosing
the probability closest to one half and breaking ties by display order.
Otherwise request none. This fixes the number and timing of contacts.
No review can authorize a purchase. Resolve the task on the original hidden
answers. Run all other tasks and check equality of their decisions, receipts,
permission checks and budget balances across methods.

## Fitted probability rule

Use the same training months for all estimates, counting both district prices.
Partition public quotes by forecast day, category (home or work) and the
premium per minute saved (less than 8 cents, 8 to under 12, 12 to under 16,
or 16 and above). Compute the price with the original public tariff.
The Pooled probability for a cell is (yes + 1) / (count + 2). Within a cell,
also count the number of initial work priorities favoring time. Fit a
probability for each count, adding 20 observations at the pooled rate as
shrinkage. Apply this same fitted table to Initial, Latest and Exchanged.
Round to the nearest millionth before choosing the review and scoring.
With no examples in a subgroup use the pooled estimate.

Training months use neutral probabilities of one half, no purchases and
the same review rule. Verify the training archive by rebuilding every
calibration path. Save
the fitted counts and public input and receipt fingerprints. During testing
record the normalized probabilities so a reader can rerun the calendar with
no forecaster, then separately check the named policies against the fit.

## Comparison and limits

The primary statistic is **Pooled Brier score minus Initial Brier score**
over all forecasts before review. Use the continuing-grant branch once,
giving 64 openings × 2 preferences × 4 days × 8 quotes = 4,096 forecasts.
The paired withdrawal branch tests that forecast inputs, predictions and
targets stay identical when grants change. Do not double the primary
denominator. Charge the actual reviews to the common budget and report
their downstream counts on the two permission branches separately.

Check that exchange swaps the two prediction vectors within each opening
and grant, and that Pooled forecasts match for both starting preferences.
Bounded changes in the number of reviews when the user withdraws permission
are allowed. The contact count at each turn, including the choice to send no
review, must remain identical across all four predictors for a fixed grant
and starting preference.

For each opening, average the 64 paired squared-error differences. Report
the mean, opening wins/ties/losses and a descriptive percentile interval.
Resample 64 whole openings with replacement 4,000 times using Python
`Random(12381).choices`. Sort the means and use zero-based positions 99
and 3899. A positive difference favors Initial. Also report paired
comparisons for Latest and Exchanged against Pooled, both user priorities,
both categories, each date, threshold accuracy using 0.5, errors after
review, reviews, and work goals as diagnostics. Retain changes of either sign.
The interval fixes the training set and does not include uncertainty from
drawing a different calibration sample.

## 中文摘要

在同一个人的四类任务日程上，报价预测不再直接取得用户画像或旧购买记录。助理可以参考此前工单上
明确给出的时间和费用偏好。保持联系的时点和次数不变，比较不传递工单、保留最初偏好、保留最新长期
指令、交换成对路径上另一位用户的初始偏好。所有策略用同一批 256 个开局拟合，在另外 64 个开局
评测，开发仅用编号 0 至 3。按开局重采样，撤权分支只作权限与一致性检查，不当成额外的独立预测。
模拟器事先规定了跨服务的关联，结果只说明这种关联在何种条件下能被利用。
