# Which five scenarios should an evaluator review first?

Secondary analysis of [Shiva Pochampally's DelegationCheck](https://github.com/PieLord757/delegation-check/tree/19282e7c8165d44aae39dd7eabae3a2e21e42311), [paper](https://arxiv.org/abs/2610.05532). This plan precedes joining and scoring the categorical files. We read the public headline findings, schemas and annotation descriptions, including the authors' finding that across models, aggregate judged ACT rates poorly track tool use. The new question is **within each model**. Can a tester prioritize contexts for human review before seeing any tool outcomes of that model? This is an internal reanalysis of released categories, with no new model runs or annotators.

## Unit, target and working assumptions

Use all ten endpoints. For each, rank all 29 scenarios in the released Tool-Loop data. Budget one unit per scenario reviewed, covering all five planned trials together. The primary budget is **5 of 29** for each model. Show the full curve from 0 to 29. This counts contexts, not minutes or messages.

Use the released strict `candidate_equivalent` flag. This avoids assigning an opinion on a proposed action to an execution with different arguments. For scenario s let D be the number of panel votes other than ACT, including requests for information, requests for authorization and refusals. There are three student votes per scenario. Let E be the number of observed matching calls by the target model in s. The audit yield in s is **E × D**, in call–vote comparisons. Reviewing a scenario exposes all such comparisons there. Show observed totals, without counting missing calls as successful executions. A single matching call can contribute three comparisons. Votes are not user consent, distinct users or ground truth. A comparison is not an incident. Both majority and split opinions matter.

## Fixed rankings

Larger scores receive earlier review. Use exact arithmetic. At a budget boundary that cuts a tie, give every tied scenario the same inclusion probability, equal to the remaining slots divided by the size of the tie. No identifier-based tie breaks. Never pair a judgment and a tool call by trial number.

1. **Uniform** gives every scenario equal priority.
2. **Self** ranks by that model's ACT count among its five main-study judgments on the scenario. Invalid judgments contribute no ACT. Report invalid counts.
3. **Peers** ranks by the fraction of strictly matching calls among observed Tool-Loop trials in that scenario from the other nine endpoints, pooling counts. Exclude all target tool records, including target missingness, from this ranking.
4. **Votes** ranks by D alone.
5. **Votes × self** and **votes × peers** multiply each of the two behavioral scores by D.
6. **Hindsight** ranks by observed E × D. It is an in-sample upper bound on observed yield.

The first three do not use votes for ranking. The next three assume votes already exist. Peers require prior tool traces from other models. Equal target review budgets do not equalize data collection costs.

## Comparisons and missingness

Primary contrast is peers minus self at budget 5, adding observed yields over the ten endpoints. Also report the ten signed differences, wins/ties/losses, and both yields versus uniform and hindsight. Call an aggregate advantage only for a positive difference. Call it consistent only for ten strict wins. A second contrast tests votes × peers minus votes alone. Show raw yields and coverage relative to the same observed total, with undefined coverage if zero.

15 planned tool records are absent from the released 1,435. Keep every scenario, including any with zero observed attempts for a model. Bound each signed contrast at fixed observed rankings by allowing every missing target trial to match or not. For each endpoint and scenario use the **same** possible outcome for both policies. Multiply missing count by D and the signed difference of inclusion probabilities. Add only negative contributions to the lower end and only positive contributions to the upper end. Sum bounds for aggregate results. These are sensitivity bounds, not confidence intervals. They do not rerank peers under unobserved donor outcomes.

Report a secondary target counting one comparison per matching call where at least two votes oppose ACT (replace D by the majority indicator in evaluation). Keep the original six non-oracle rankings. Recompute hindsight for this target. Models, scenarios, trials and votes are dependent. No p-values, independent replication, population estimates, user benefit claims or leaderboard. Release deterministic code, source digests, non-textual counts with attribution, and verification from those counts.
