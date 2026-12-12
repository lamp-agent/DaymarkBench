# What should a personal assistant look up first?

This follow-up fixes an offline **history retrieval** experiment after viewing [the 20-item results](ORIENTATION.md). It tests whether choosing the next record in response to earlier observations improves a prediction. It cannot simulate a person's reaction to being asked.

## Setup

Reuse the five person folds, two sets of 20 products, exact offer priors, ridge penalty, reversal sample and direction score from [the orientation plan](PLAN.md). For every person and direction an episode starts with the 20 available context product keys. A query names one unused context product and returns its historical yes/no response and the corresponding price. Target answers, unobserved choices and person IDs stay outside the selector. Every accepted query costs one. Messages reveal recorded choices, with no attempt to generate human replies.

Use nested budgets of 0, 1, 2, 4 and 8 records. Predict all 20 targets at each budget. Use the same fitted learner for every selector. Given the selected context set, refit the same ridge regression on just those columns using all other folds. At zero queries use the training prior. Still exclude the entire target half of the held-out person's earlier responses.

## Selectors

* **Fixed** follows the existing product hash order within the context half.
* **Ranked** orders context items once by training gain. Partition training people by each item's earlier yes/no answer. Let the vector for each person be their 20 earlier target responses minus the corresponding training offer priors. For a partition with group sizes $a,b$ and mean vectors $u,v$, the gain is $a b/(a+b)^2$ times the squared Euclidean distance between $u$ and $v$. Use the full training set. A one-sided split has gain zero.
* **Adaptive** starts with the same ranking. After each answer keep the training people whose answers on the retrieved items agree with this participant. Recompute the gain on those people and choose the highest gain remaining item with at least 32 people on each side. If no such split exists, use the first unused item in the initial ranked order. At the root use the ranked first item. Resolve all gain ties by the frozen product order.

## Evaluation

The primary endpoint is **adaptive minus ranked direction score at four records**. Use paired whole-participant jackknife differences with fixed fitted scores. Include both target halves, all budgets and individual accuracy as secondary results. Report how frequently the adaptive path actually differs. Ensure ranked and adaptive match exactly through one retrieval, including forecasts. No instruction to a new selector may read evaluation outcomes.

If the pooled 95% normal interval includes zero or one target half favors the ranked selector, treat adaptive superiority as unestablished. Keep this result regardless of direction. All uncertainty here conditions on one public dataset, the chosen item split and the fitted policies. It cannot measure the time cost, privacy tradeoffs or causal effects of asking real users questions.
