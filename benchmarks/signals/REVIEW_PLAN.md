# Which quote should an assistant ask about?

**Registered follow-up · `journey-signals-review-1` · 跨任务复核顺序实验**

The [first study](PLAN.md) motivated this question. Across its 4,096 forecasts,
Initial reduced Brier loss by 0.005364466 compared with Pooled, yet got 3,062
threshold decisions right to Pooled's 3,073. After 496 reviews each, Initial
left 807 errors and Pooled 827. Both the predictions and the reviewed items
changed. Can we reduce the number of errors left by changing only which item
is reviewed?

## Independent test calendars

Freeze this plan and [implementation](review.py) before running the new panel.
Develop only on calibration seeds 0 and 1 and test seeds 2 and 3. For the
registered evaluation keep the original [frequency table](calibration.json)
from openings 48000–48255. Its internal SHA-256 is
`bd55fb17b8a5538fdc6bf90d765a66e6c56057967d599c5c514f7ca30aebd79d`.
Use every opening from 49200 through 49327 once. No refitting, replacement or
filtering. Neither the first test panel nor the development panel contributes
to the new results.

For each opening take the two initial work priorities, time and fee, with
continuing grants only. For each priority, run four fresh [Journey
sessions](../../daymark/journey/engine.py) on the same opening, all 208
turns with authorization checks, the weekly limit of four contacts and the
Reserve assistant on non-forecast tasks. Each cell contains 128 openings ×
2 priorities × 4 dates × 8 quotes = **8,192 forecasts**. The cells share
outcomes. Districts and priority branches share draws within an opening.

## Cross two decisions

Use the first study's two probability estimates in integer millionths.
**P** uses date, category and price band. **I** adds the number of work services
whose first observed standing instruction favors time. Remove the pace profile
and purchase history before the assistant sees the quotes. Remove work
priorities from the input to every P calculation. Each I calculation uses
only instructions observed by the forecast turn, including earlier work that
day. Forecast on days 2, 9, 16 and 23.

| Cell | Probability scored | Probability used to choose a review |
| --- | --- | --- |
| PP | Pooled | Pooled |
| PI | Pooled | Initial |
| IP | Initial | Pooled |
| II | Initial | Initial |

Predict yes at 0.5 or above. When more than two weekly contacts remain, review
one quote whose selection probability is closest to 0.5, breaking ties by
display order. Otherwise review none. Never buy. A review uncovers any error
on the selected quote. It cannot revise another prediction or grant authority.
Run every cell through the original checkout. Check the action, charged
contact and resulting errors against the recorded forecast and selected
position. Require identical public quotes, outcomes, weekly balances, contact
times and non-forecast decisions, receipts and authority checks between
cells. Store scores and positions by date with fingerprints of the calendars.
Replay from those scores and check them against the fixed table.

## Analysis

Let U be the count of threshold errors on unreviewed items. The primary
observation is **U(PP) − U(PI)** per opening of 64 quotes. Positive values mean
the Initial selector left fewer mistakes with Pooled predictions held fixed.
Report the sum, the mean per opening, and opening wins, ties and losses.
Resample whole opening differences in seed order, with replacement, 4,000
times using one Python `Random(12381)` and `choices(differences, k=128)`.
Use sorted bootstrap means at zero-based positions 99 and 3899 for a
descriptive 95% interval. Require a positive lower endpoint for evidence of
an advantage. Also report the range and signs of the 128 means obtained by
leaving out one opening at a time. No sign or size of effect changes reporting.

Report the following descriptive checks without further decision rules.

* In every cell count reviews, errors found and errors left. Report accuracy
  and Brier loss before review over all quotes. Give Initial minus Pooled
  accuracy and Pooled minus Initial Brier loss.
* Count dates with an actual change of review position once per person and
  date. For Pooled predictions count how often only the new position was
  wrong, only the old one was wrong, both were wrong or neither was wrong.
  The first count minus the second must equal the primary total.
* Measure improvement in errors left per opening. The selector effect is the
  average of PP − PI and IP − II. The forecast effect is the average of
  PP − IP and PI − II. The interaction is (IP − II) − (PP − PI), positive
  when switching the selector helps more with Initial forecasts. Include
  the four conditional differences and the joint change PP − II.

The simulator links work priorities to willingness to pay by design.
The interval conditions on the fixed calibration table. This comparison
cannot establish the value of interrupting a person, actual review quality,
changes in decision time or permission to spend.

## 中文摘要

首轮实验同时改变了预测和复核顺序。本次在 128 个新开局中将两者分开，每格使用相同的
8,192 笔模拟报价。主要比较固定 Pooled 预测时，改用工单初始偏好挑选复核项后，
每个开局的未复核错误数减少多少。复核次数、联系时点、权限和其他任务保持一致。
按整个开局重采样，并逐一剔除开局检查稳定性。模拟复核可以直接核对答案，
无法据此判断真人是否希望被询问或授权付款。
