# Does the adaptive advantage survive a stronger starting rule?

The [first experiment](PLAN.md) found 3,013 changes using adaptive review and 2,933 with fixed weights at four queries. The earlier-only surprise rule found 3,083. This exploratory follow-up keeps those results and the same primary budget. We have seen all original aggregate outcomes, including the reversal at eight queries. We have not computed the following new policy. The question is whether feedback still adds value when the starting order is the strongest observed four-query baseline.

## One policy with no training retests

For this follow-up, project training records to product, price and earlier answer. Do not use the later answers of any training participant. Keep the same folds, population, first question and tie handling as surprise. For each offer use the smoothed earlier yes probability from surprise. With equal prior probability a retest repeats the stored answer or draws a new one. The half weight is an explicit modeling assumption. In the redraw component multiply the offer's yes odds by z, where z is drawn once per participant from the same three-point prior as in the first study. For each z, the chance of a change is half of the probability that the redraw differs from the earlier answer.

Compute the posterior predictive probability of change and choose the largest. Update z after each actual receipt using the likelihood of change or no change. Include the fixed-prior policy as an implementation check. With reciprocal symmetry its ranking equals surprise before rounding. Require the published first choices to match. Report any later difference between the fixed-prior and surprise orders. Do not search over shrinkage, prior weights, budget or folds.

## Decision rule

Primary comparison is the new update rule minus surprise at four queries. Report the same paired whole-participant mean difference, fixed-ranking interval and five-fold sign rule from the first plan. Also report all studied budgets, direction of change, individual wins and losses, comparisons to the earlier adaptive policy and the updated choice count. This is a new test on familiar data. It cannot validate the method on new participants collected later, new items or real interruptions.
