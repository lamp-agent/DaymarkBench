# When should an assistant ask for a second opinion?

**Protocol `twin-review-1` · 仅用其他商品的历史选择，能否挑出更值得确认的判断？**

We have seen the [earlier study](../twins/ORIENTATION.md) on this public
survey. Adding product-specific weights to a personal forecast improved
accuracy by 186 out of 82,320 responses. If the submitted choices stay
fixed, can the second estimate help choose which ones to review?

We will commit this plan and the analysis code before computing review
outcomes. The same people and questions have appeared in other Daymark
analyses. This is a follow-up on known data. It can test the logic of a
review policy but cannot establish people's willingness to answer or how
they would use an assistant.

## Information available at the decision

Use the pinned [Twin-2K-500 release](../twins/manifest.json). Include all
2,058 people and all 40 pricing responses per person. Wave 4 answers are
outcomes. Each simulated review exposes the answer to its selected item
only. Reviews are simultaneous. They cannot authorize a purchase, change
a score on another item or influence a later response.

Reuse the [original model](../twins/orientation_model.py) and
[split](../twins/memory.py) without tuning. Rank participants by their
numeric source key and assign ranks starting at zero cyclically to five
folds. Use the two fixed product halves from the [published plan](../twins/PLAN.md).
Estimate the offer prior Q for each product and price from the earlier
answers in the other four folds, with one added yes and one no. Unseen
prices for that product get 0.5.

For each person separately, take the twenty products of one half as context
and forecast the other twenty. Then exchange the halves. The person's
earlier answers on the **twenty targets** are hidden for that entire
selection. An earlier answer can be context in the opposite direction.
Training includes other people's earlier answers about the target products.
This is transfer across the person's products, not generalization to unseen
items in the population.

Keep the two scores from the earlier model. A adds the mean context residual
(earlier answer minus Q) to each target's Q. R adds a product-specific
ridge prediction from the same twenty residuals. Each model submits yes
at an unrounded score of at least 0.5. Confirm the original counts of
63,048 correct for A and 63,234 for R before interpreting reviews. These
are linear scores, sometimes outside [0, 1]. Do not interpret them as
calibrated probabilities.

## Keep the submitted choices fixed

Every selector receives the same two checks per twenty offers, four per
person, 8,232 in total. To break ties use the original product order within
each half, defined by the digest of `daymark-context-v1:{product}` and
then the product key. For ordering, round each raw score times one billion
to the nearest integer with Python's round. Use c = 500,000,000. Write
s = +1 for a submitted yes and −1 for no. Select the two smallest keys.

| Selector | Key with A submitted | Question |
| --- | --- | --- |
| Self | abs(A − c) | Which decisions are closest to the original cutoff? |
| Uncertain | abs(R − c) | Where is the second score closest to its own cutoff? |
| Support | s × (R − c) | Which submitted choices have least support from the second score? |
| Offer | s × (Q − c) | How far can offer information alone guide review of these choices? |

For example, suppose A submitted yes twice. R gives 0.1 and 0.49.
Uncertain checks the second one first. Support checks the first one.
For every rule, the error we can catch is an incorrect submission by A.
Also report the same four rules with A and R exchanging roles, and the
exact uniform expectation under either submission. The responses, earlier
answers, scores and assignments stay private.

## Primary contrast and diagnostics

Measure **extra errors found by Support over Self, holding A fixed**.
For each person combine both halves and subtract Self hits from Support
hits. Report the sum, mean, wins, ties, losses and hit counts. For a
descriptive 95% interval, sample entire people with replacement from
differences in ascending key order. Use 4,000 samples of size 2,058 with
one Python `Random(71381)` and `choices`. Take the sorted means at
zero-based positions 99 and 3899. Count a benefit only if the lower endpoint
is positive. Keep every result regardless of direction. The interval
conditions on the fixed fitted scores, products, prices and folds.

Report how many review items changed and the errors caught only at the
new and old positions. Count menus with a tie across the review boundary.
Report the primary difference by person fold and product half. Repeat at
one and four checks per half as sensitivity analyses. Display the totals
and the number of unchecked errors. All these comparisons, including
Support versus Uncertain, are descriptive.

For one additional control at the primary budget use every other person
in the same evaluation fold once as the source of the **second** opinion.
For each target use that person's rounded R minus their rounded Q plus the
intended recipient's rounded Q. The same donor covers all products in
one comparison. The submitted A and target prices remain unchanged. Average
Support hits over donors within recipient, then sum over recipients. This
preserves the training split and each person's menu. It tests whether the
extra information carried by the second score depends on the assignment
of histories. The original A choices still carry personal information.

## 中文摘要

本次沿用已有问卷和先前公开的五折预测，另行登记复核规则。每人分两组作答，每次用另外
20 种商品的早期选择作背景。每组 20 个目标商品的本人旧答案都不参与本组预测或复核。
固定原模型提交的选择，每组只能确认两项。主要比较原模型最犹豫的两项与第二个模型最不
支持的两项。另列第二个模型自身最犹豫的两项、按报价复核、互换预测与复核角色以及换用
同折其他人的背景。按人整组重采样。沿用既有公开样本，只公开汇总。问卷中的选择差异
无法说明参与者愿意被打扰多久，也不能替代真人使用助理的试验。
