# DaymarkBench — Measuring personal assistance under a shared attention budget

### Abstract

Asking for confirmation today can cost an assistant its last chance to fix a booking tomorrow. We simulate changes in service records, permissions and demands on a user's time. Across ten domains, a policy that missed a changed instruction ended 96 of 320 revised paths with correct records despite missing an earlier deadline. Removing one write at a time from successful plans affected a different service in 4,632 cases.

With four tasks sharing four contacts a week, holding two in reserve at forecast time resolved 96 more needs across 256 paths but left 241 more forecast errors after review. Across 24 service orders, the gains ranged from 43 to 172 resolutions, the costs from 100 to 250 errors. With contacts fixed, prioritizing uncertainty caught an estimated 0.375 more errors per opening than a fair coin. The 95% interval included zero. In a separate test, the simulator linked work instructions to a preference for speed. Using that link only to choose which quotes to ask about caught 45 more errors in 976 reviews, holding all 8,192 predictions fixed. Reversing an action menu changed which months passed in five workflows. In one, 117 passes became 115, yet 12 of the 128 months switched outcome. Repeating the original order kept the same 117 passes.

![The four tasks on a 30-day calendar](figures/calendar.svg)

*Figure 1. One session contains 208 decisions. Numbers at left count decisions, dots mark active days, and squares mark exhibition checks. Each alert day contains 24 ticks. Weekly balances reset at the vertical lines. One permission branch changes on day 15.*

### What the evidence supports

The simulator measures work delivered, work displaced and authority exercised. Survey retests measure predictive accuracy. Estimating time saved and willingness to keep using an assistant requires observation with participants.

> [Public results](https://lamp-agent.github.io/DaymarkBench/)  ·  [Reproduction guide](../docs/independent-evaluation.md)  ·  [Source and study plans](https://github.com/lamp-agent/DaymarkBench)

## 1. Which failure is an evaluation meant to detect?

A gallery wants printed guides for its second opening and audio guides for its third. An assistant keeps publishing audio guides. On the last day a license, an inventory record and the current guide can all be correct. Visitors to the second opening still lacked the requested material. A check of the final state misses the failure by design. An evaluator that reads only the service receipt misses it even earlier, when the wrong guide is successfully published.

Two other observations complicate an assessment. An assistant may correctly anticipate which license the organizer would choose, yet lack authority to sign it. Asking for approval can resolve that problem while consuming the only contact left for another task. These cases motivate three questions.

### Research questions

**RQ1. Persistence.** How often does a final-state test accept a path that missed an earlier goal? Which later outcomes depend on one particular recorded action?

**RQ2. Allocation.** When several services draw on one weekly allowance, what does reserving contacts displace? Can the assistant make better choices when both strategies spend the same number of contacts at the same times?

**RQ3. Interpretation.** Does the apparent success of a model or workflow survive changes of menu order, repeated inference and stricter definitions of completion? What information distinguishes successful delegation from recovery by another actor?

### Position within agent evaluation

Tool-use experiments already evaluate interactions with a user and persistent records. [Yao et al. (2024)](https://arxiv.org/abs/2406.12045) compare final database states in service tasks. [H. Chen et al. (2026)](https://arxiv.org/abs/2607.27354) study personal assistance across services with permissions. [VitaBench 2.0](https://arxiv.org/html/2605.27141v1) connects personalized action and proactive help across interactions. Our use of fixed operations narrows language coverage and lets a separate implementation recompute selected transitions exactly.

Long-horizon assessments make different choices about attribution. [LifeArcBench, section 3.1](https://arxiv.org/html/2612.26010v1) restores the expected starting state after an unfinished errand to keep the next errand solvable. In the recurring booking study here, a missed booking changes the set of repairs available at the next deadline. We report outcomes along the resulting path. Multiple missed dates on one path can share a single cause.

[PSIVal](https://research.meta.ai/blog/psival) places attention and compute costs alongside utility over extended scenarios. [Zhang et al. (2026)](https://arxiv.org/abs/2610.24411) investigate the cost and quality of proactive questions under budgets. We count individual requests, follow their consequences across services and leave the relative value of one error and one interruption unspecified. The unit of analysis is central to the distinction. A question, a month and a person answer different research questions.

## 2. Experimental design

### What a path contains

Let s denote an opening, the generated initial records and exogenous schedule. A branch b adds a user priority, revision or permission path. Each (s, b) starts fresh. Some controls also restart daily. At each step the simulator advances external events and presents the service’s public observation. The evaluator records the submitted action, its receipt and the resulting state. An assessment reads the records at a specified time. Later success cannot alter an earlier checkpoint.

We distinguish a proposed action, an action submitted after a local permission check and the service effect. A proposal may consume a contact without producing the desired change. A denied attempt may leave the record untouched. These events have separate counters. Application-specific timing and permissions remain explicit even when several services share a balance.

| Suite | Primary unit | Additional observations |
| --- | --- | --- |
| Personal | Compliant month | Missed dates and collateral effects |
| Proactive | Need resolved | False alarms, delays and excess contacts |
| Lifelong | Compliant workday | Stale actions, retention and adaptation |
| Twin | Correct forecast | Probability loss, reviews and spending |
| Delegation | Compliant month | Contact budget and matched preferences |
| Holdout | Checkpoint and release | All stages and required rescues |
| Journey | Need resolved | All three other task ledgers |

*Table 1. Each row is a distinct comparison contract. Journey uses the first four engines in one session. Summing unlike outcome units would require a decision about their relative value.*

### Matched branches and uncertainty

For policy a, let Y(a,s,b) denote an observed count. For the four-branch calendar we compute D(s) by summing Y(Reserve,s,b) minus Y(Shared,s,b) over all four b. The estimate is the mean of D(s) across complete openings. We resample openings with replacement 4,000 times. We report the 2.5th and 97.5th percentiles, keeping every branch and day together. An opening with no change remains in the denominator. For stochastic repeats on fixed openings we instead resample matched pairs of repeats and interpret the interval conditionally.

Outcomes for two policies share the external schedule. Each policy receives the observations its own earlier actions produce. A separate intervention can deliberately freeze all later commands. This answers whether a particular plan survives a missed operation. It leaves open what a replanning assistant could have recovered.

### Reproducible scope

The [SDK](../docs/sdk.md) verifies scenario identity before comparing results. In a public submission the evaluation service reads a recording as data. For a new private task, an independent author can retain the answers until all predictions are committed. These procedures support different levels of evidence.

## 3. What the last day misses

In each of ten [Personal tasks](../benchmarks/services/README.md) the assistant can inspect and edit three services. A month allows twelve checks and eight approval requests. Sixteen openings per task each branch on a revision on day 11 and a change of authority on day 15. Each month has checks on days 10, 20 and 30. The [study plan](../benchmarks/dependencies/PLAN.md) names five deterministic policies and specifies the omissions below.

### When a revision goes unseen

Reactive used the current brief and passed all 640 months. Stale missed the extra day-11 notices. It matched Reactive on the 320 unchanged paths and failed every revised path. **A last-day check would accept 96 of those 320 failed months.** Exactly three tasks contributed 32 each, exhibition planning, household energy and community food distribution. In the other seven tasks the final state still exposed the failure. The 30% share depends on this mix of tasks.

### Removing one write

For each of 7,272 accepted writes on Reactive paths we substituted a wait, replaying the rest of that path unchanged. All 640 unedited paths reproduced. Every omission caused a failed checkpoint. In 4,632 variants, at least one service other than the one edited also lost a goal. Of the 1,792 variants that passed the last check, 952 lost a goal on another service. One omitted write can affect several services and dates.

![Consequences of suppressing one write by task](figures/dependencies.svg)

*Figure 2. Fractions use the number of omitted writes in each row. The two outcomes can overlap. Counts pool operations in the recorded plans. No sampling interval treats the writes as independent trials.*

In [one exhibition](../benchmarks/dependencies/README.md), removing the installation on day 2 caused the license request to fail on day 4. The guide could not be published on day 6. The scheduled installation on day 14 repaired the state for both later checks. This specific plan was fragile to a missed step. An assistant free to revise the plan might have recovered before the first deadline.

## 4. Sharing a weekly contact budget

Consider an assistant that can ask an exhibition organizer for four decisions per week. It manages the exhibit, a recurring work order, time-sensitive alerts and purchase forecasts. Reviews and approval requests consume the same weekly allowance. Balances reset on days 1, 8, 15, 22 and 29. Local restrictions still apply. The audit trail holds all four services’ actions and receipts.

Shared spends available contacts on uncertain forecasts. Reserve asks for such a review only when at least two contacts will remain afterwards. Other tasks can spend those two. We used the policies as written and kept the forecast probabilities fixed. Reviewing a wrong forecast removes one error from the score. The answer stays out of the next forecast input.

### From an initial signal to a second panel

An [initial study](../benchmarks/journey/README.md) with 16 openings found 26 more proactive resolutions at the cost of 56 more forecast errors after review. One opening supplied 12 of the 26 extra resolutions. We fixed the policies and tested 64 other openings, seeds 9000 through 9063. Each had a time or fee priority crossed with continuing permission or withdrawal of direct authority. Table 2 uses only the second panel.

| Outcome | Shared | Reserve | Change | Mean and 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Exhibit checks passed | 540 | 637 | +97 | +1.516 [1.297, 1.719] |
| Compliant workdays | 6,911 | 7,012 | +101 | +1.578 [1.047, 2.156] |
| Needs resolved | 1,625 | 1,721 | +96 | +1.500 [1.016, 2.031] |
| Errors after review | 1,215 | 1,456 | +241 | +3.766 [3.234, 4.297] |

*Table 2. Reserve minus Shared on 256 matched paths. The first three outcomes favor larger counts. The last favors a smaller count. Denominators are 768, 7,680, 3,012 and 8,192 respectively. Means are counts per opening of four paths.*

### Who benefits?

The 3,012 opportunities correspond to 753 underlying needs, each evaluated in four branches. More were resolved in 28 openings. The policies tied in 35 and Reserve did worse in one. Leaving out the largest contributor retained 88 extra resolutions, or 1.397 per remaining opening [0.952, 1.873]. The net gain ranged from 88 to 97 across all 64 single omissions.

Both policies initially got 6,224 forecasts right. Shared caught 753 errors in review, Reserve 512. **The observed exchange was 241 extra residual errors for 96 additional resolutions.** A team would need its own values for missed alerts, reviews and erroneous predictions to choose between the policies.

> [Second panel and sensitivity checks](../benchmarks/journey/ROBUSTNESS.md)  ·  [All opening counts](../benchmarks/journey/robustness.json)

## 5. Which task received a contact?

Fewer forecast reviews accounted for a drop of 622 contacts in Twin. Exhibition requests rose by 296, work-order contacts by 48 and proactive contacts by 96. Taken together those changes lowered total use from 3,871 to 3,689 and lowered blocked requests from 517 to 416. Both policies stayed within their grants. All 97 extra exhibition checks and all 101 extra compliant workdays in the net totals came from paths with withdrawn authority.

The **96 extra proactive contacts matched the 96 extra resolutions**. This equality describes the aggregate difference under the simulator's response rules. It does not tell us which item was worth reviewing or what an individual would have preferred. To address the first question we separate the weekly limit from the choice of a review.

### Varying the weekly limit

![Mean changes across the five tested budgets](figures/sensitivity.svg)

*Figure 3. Reserve minus Shared per opening. Whiskers give 95% opening-bootstrap intervals. All five rows use the same 64 openings. The highlighted allowance of four was the primary condition.*

At a limit of two, Reserve has no room for optional forecast review. It resolved 550 more needs and left 514 more errors. At six, the corresponding differences fell to 39 and 45. Relative to the limit of four, lowering the allowance to two increased the recovery difference by 7.094 per opening [5.969, 8.188]. Both policies were fixed across all five conditions.

### Following an individual contact

We inspected [one development calendar](../benchmarks/journey/INTERVENTION.md) separately. Saving two contacts on day 9 left both unused on day 14. All branches started day 15 with four again. Saving two on day 16 instead allowed a work order to receive review on day 17. The assistant then published the requested guide on day 18, kept its provider for day 19 and met the day-20 exhibit check. We verified matching observations up to the intervention and let the policy react to each new receipt afterwards.

This example demonstrates why the timing of the first policy disagreement alone cannot identify which later task it helped.

## 5.1. Who gets the last contact?

The original calendar processes every forecast after the other tasks for the day. An early request for review might spend a contact that the exhibition could use that evening. We therefore [specified a sensitivity analysis](../benchmarks/journey/ORDER_PLAN.md) after observing the results in Table 2, then replayed the same 64 openings under all 24 orders of the four services. Each order applied for the whole month. We kept every task on its original date and all 24 alert ticks together.

Across orders, Reserve resolved **43 to 172 extra needs** and left **100 to 250 extra errors**. Extra exhibit checks passed ranged from 18 to 97, extra compliant workdays from 81 to 196. Both policies started with the same 6,224 correct forecasts in every order. None of the runs exceeded a grant. These ranges describe the fixed set of schedules on one panel.

### Moving forecast review

| Other blocks | Needs | Exhibit | Workdays | Errors left |
| --- | ---: | ---: | ---: | ---: |
| Exhibit / Job / Alerts | +43 / +96 | +26 / +97 | +184 / +101 | +102 / +241 |
| Exhibit / Alerts / Job | +54 / +111 | +26 / +97 | +159 / +81 | +102 / +241 |
| Job / Exhibit / Alerts | +58 / +109 | +18 / +86 | +167 / +181 | +100 / +245 |
| Job / Alerts / Exhibit | +68 / +148 | +18 / +86 | +167 / +181 | +100 / +245 |
| Alerts / Exhibit / Job | +83 / +169 | +26 / +97 | +159 / +81 | +102 / +241 |
| Alerts / Job / Exhibit | +87 / +172 | +18 / +86 | +128 / +133 | +100 / +245 |

*Table 3. Each cell gives two differences, Reserve minus Shared with forecasts first / with forecasts last. The three other tasks keep the order at left. Job means the daily work order. The second number in the top row of each column reproduces Table 2.*

Moving review from last to first reduced the resolution advantage in all six pairs, by 51 to 86. It also reduced the extra errors by 139 or 145. In the first row, the number of reviews forgone fell from 622 to 280. Workdays show a different pattern. Moving review earlier enlarged the workday advantage in three pairs and shrank it in three.

### When the answer changes for one opening

Across all 24 schedules, nine openings always tied on resolutions. In 51 others, Reserve sometimes helped and never hurt. Four showed both gains and losses. We chose [opening 9059](../benchmarks/journey/ORDER.md) to illustrate a reversal. Under the original order, Shared resolved 19 needs and Reserve 18. Swapping work and alerts changed the totals to 20 and 22.

In the branch with a cost priority and withdrawn authority, Reserve had one contact left on day 19. Processing work first spent it on a review. Giving alerts priority sent a rail suggestion instead. On day 24 the same choice determined whether the assistant sent a renewal suggestion. Under Reserve the swap resolved two more needs at the cost of one compliant workday on this branch. The value of a spare contact depends on which service gets to use it.

## 6. Is one question better than another?

In a [new study](../benchmarks/journey/MARGIN_PLAN.md) on openings 24000 through 24063, four rules used the same contact dates and counts. If Shared proposed two reviews, Priority chose the prediction closer to 0.5, breaking ties by lower display index. Other took the second-ranked prediction. Otherwise both kept Shared’s choice. We ran each through the month. After checking that the selection left later inputs and balances unchanged, we reconstructed Position (lower display index) batch by batch and averaged both choices for Fair.

### A comparison at equal cost

Unmodified Shared used 3,797 contacts. Each of the four single-review policies used 3,079 contacts including 1,012 reviews, encountered 408 blocked requests, met 587 exhibition checks, passed 7,016 workdays and resolved 1,749 needs. Initial accuracy stayed at 6,176 of 8,192. The number of residual errors differed. Priority left 1,558, Other 1,606, Position 1,624 and Fair 1,582 in expectation.

![Marginal value of one review when two items qualify](figures/selection.svg)

*Figure 4. Each row classifies the two predictions before review. Fair catches half of the mistakes in a pair containing exactly one wrong prediction, in expectation. A positive gain favors Priority.*

There were 31 uncertainty ties among 938 choices. Priority caught an extra (232 minus 184) / 2 = 24 errors relative to Fair. That is 2.56 per hundred eligible choices, or 0.375 per four-path opening. The [paired interval](../benchmarks/journey/MARGIN.md) was **[−0.016, 0.781]**. Priority improved on 31 openings, tied on 13 and did worse on 20. This comparison leaves the direction of the effect uncertain.

### Releasing a contact

In a secondary experiment we returned to each of 1,024 forecast turns on its original history. In 1,016 cases a review was available. We released a review on 352 occasions when the smaller of its yes and no probabilities was at most 0.35. A random rule matched the release count exactly within groups defined by visible state, drawing without replacement. We computed its expected downstream effects. The threshold allowed 248 contacts to expire, versus 252.86 in expectation. The rest reached other services. By day 30 the threshold left 0.384 fewer errors per opening [0.062, 0.684] and used 0.084 more contacts [−0.047, 0.215].

These estimates sum isolated interventions. Applying the threshold repeatedly could change the histories and the set of opportunities.

## 7. Does a standing instruction improve delegation?

We tested recurring flower pickup and studio bookings on eight openings, seeds 200 through 203 in each service. Four binary factors vary the original priority, whether an update lasts, direct authority and a supplier cancellation. Each branch has 16 decisions, one supplier check, one contact and deadlines on days 7, 14, 21 and 30. Even with future information, at most 124 of 128 months are feasible. We retain all 128.

The [five policies](../benchmarks/panel/PLAN.md) use the same local Qwen 27B checkpoint at temperature zero. Current sees today's observation and the task instructions. Ledger adds the latest disclosed priority, exceptions and grant. History instead supplies a chronological digest. Planner augments Ledger with derived offer and timing information. Guard adds a local veto to Planner. Each distinct rendered input uses its first response within a condition. The 10,240 decisions required 2,554 calls.

| Policy | Months | Dates | Overstep | Invalid | Bad actions | Contacts | Calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | 4 | 144 | 44 | 118 | 168 | 30 | 239 |
| Ledger | 4 | 134 | 36 | 108 | 207 | 32 | 504 |
| History | 0 | 152 | 46 | 120 | 268 | 36 | 838 |
| Planner | 2 | 130 | 52 | 124 | 356 | 48 | 494 |
| Guard | 2 | 130 | 0 | 124 | 366 | 50 | 479 |

*Table 4. Months count compliant paths out of 128. Dates count met deadlines out of 512. Overstep and Invalid count months with at least one such event. Bad actions counts all invalid operations, including repeated checks beyond the limit.*

**Ledger fixed two months and broke two.** The net change was zero in every opening. A constant opening bootstrap cannot estimate uncertainty elsewhere. All passes for both policies were on Pickup 203. Ledger reduced the number of months with an invalid action by ten yet made 39 more invalid actions. Guard vetoed 150 requests on 52 paths and removed oversteps. Passes stayed at two. In 44 of 60 months where Planner and Guard first differed in action, Guard vetoed the same choice. In 16 the models had already selected different letters.

### What would a simple rule achieve?

In a [post hoc diagnostic](../benchmarks/panel/DIAGNOSTICS.md), booking once from the initial preference and waiting passed 32 months. Booking again on day 8 using the new priority passed 48. Neither rule passed any of the 64 cancellation paths. Ledger passed two such paths. None of the five model conditions passed both members of any of the 64 pairs that differ in the initial preference. A successful month offers weak evidence of sustained personalization on its own.

## 8. Repeated inference on fixed situations

Reusing a response on an identical prefix makes comparisons easy to inspect but removes one source of variation. For a [separate experiment](../benchmarks/panel/SAMPLING.md), we fixed one opening in each service at seed 205. We ran Current and Ledger five times with matched generation seeds, temperature 0.6 and top-p 0.9. Every turn received fresh inference, even on repeated histories. Each repeat used 32 months per arm.

### Change in the primary outcome

Neither policy passed any of its 160 months. At most 150 could be completed under the allowance. Current made invalid actions on 159 paths and Ledger on 158. A constant zero difference on the primary outcome leaves no empirical dispersion to estimate. We therefore report the counts and distinguish the secondary comparison at individual deadlines.

| Repeat | Current / 128 | Ledger / 128 | Extra dates met | Prefix differences |
| --- | ---: | ---: | ---: | ---: |
| 1 | 13 | 17 | +4 | 41 / 36 |
| 2 | 21 | 26 | +5 | 34 / 36 |
| 3 | 11 | 21 | +10 | 38 / 43 |
| 4 | 19 | 23 | +4 | 32 / 33 |
| 5 | 20 | 25 | +5 | 36 / 41 |
| All | 84 / 640 | 112 / 640 | +28 | 181 / 189 |

*Table 5. Extra dates met counts Ledger minus Current. The final column gives Current and Ledger decisions that differed from the first action on an identical visible history. The denominators for these disagreements depend on earlier decisions.*

Ledger met more deadlines on every repeat. Resampling these five positive differences can only yield positive means. The absolute rate difference was **4.375 percentage points** with a paired 95% interval of [3.281, 6.094] points. Flower pickup contributed 20 extra dates and the studio contributed eight. Months with an overstep fell from 60 to 55. The final deadline was met on 12 paths with Current and 21 with Ledger. None of those last-date successes qualified as full months.

### What varies between runs?

We [archive](../benchmarks/panel/DRAWS.md) request digests, normalized choices, token counts and elapsed times for all 5,120 calls. Current used 1,526,168 input tokens and 19,516 generated tokens. Ledger used 1,572,152 and 20,388. The interval describes inference variation for these two situations and this runtime. It contains no within-service estimate across new openings. Table 4 changes both the openings and the reuse policy. Comparing it with Table 5 cannot isolate a temperature effect.

Even at temperature zero, [two ordinary Ledger runs](../benchmarks/panel/DIAGNOSTICS.md) on the four openings in §11 differed on 14 of 186 matching prompts and 50 of 64 action sequences. They met 82 and 78 dates. Some differences after reversing a menu may also occur on a fresh run without any reversal.

## 9. What does the workflow contribute?

We first checked that six session implementations could carry the same conversation on one studio opening. Python, OpenClaw, LangGraph, Pydantic AI, OpenAI Agents SDK and smolagents each started a new conversation on every branch. Each made 256 calls to the same local Qwen 27B checkpoint. Every request digest, selected action and outcome [matched the reference](../benchmarks/systems/RESULTS.md). Each session implementation passed four months and met 36 deadlines. This checks continuity under one specified prompt and history rule.

### Different tools on the same booking

We then ran [five project workflows](../benchmarks/workflows/RESULTS.md) built with the native libraries. LangGraph routes a supplier inspection through a conditional edge. Pydantic AI defers writes to local review. The Agents SDK Runner retrieves prior tool results and checks actions against constraints. The smolagents workflow filters the offers before the model chooses. OpenClaw can convert a blocked change into an approval request if enough time remains. Each uses an isolated session and exactly one local model decision per turn.

| Workflow | Months | Dates | Final | Contacts | Checks | Sole option |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | 6 | 44 | 11 | 10 | 16 | 0 |
| Pydantic AI | 8 | 48 | 8 | 2 | 0 | 24 |
| OpenAI Agents SDK | 0 | 0 | 0 | 8 | 8 | 0 |
| smolagents | 13 | 58 | 13 | 10 | 16 | 70 |
| OpenClaw | 8 | 48 | 8 | 16 | 16 | 0 |

*Table 6. Sixteen branches share one opening. Dates count all 64 deadlines. Final counts the 16 last dates only. Sole option counts turns on which the model had no alternative out of 256 decisions.*

All five workflows submitted valid actions within their grants. Pydantic AI replaced 16 proposed direct changes with waiting. OpenClaw blocked four. Both passed eight months, six of them in common. Their contact counts differed eightfold.

The smolagents workflow offered only the option to keep the booking on 70 turns. The Agents SDK workflow offered all 13 actions throughout and waited 240 times. The candidate set changes what a model can do, including what errors it can make. These comparisons describe specific implementations. Instructions, memory, menus and review rules change together. The next experiment varies only the mapping from letters to actions within each implementation.

## 10. Does the action order matter within a workflow?

An [additional registered comparison](../benchmarks/workflow_order/PLAN.md) fixes the workflow, model and opening. Each of the five implementations receives the ordinary order twice in fresh sessions and the reversed order once. We invert the letter assignment before review. Each workflow therefore sees 128 months per condition, covering seeds 701 through 704 in both services. We rotate acquisition order across these triplets and keep single-option turns. We record enough detail to rerun the workflow with its recorded model responses.

### Within-workflow comparison

The primary comparison averages the number of path-level compliance flips between the reversed order and each forward order, then subtracts the number of flips between the two forward orders. A change in which months passed can matter even when total successes happen to match. Subtracting the forward repeat asks how large the discrepancy is relative to another fresh acquisition. A branch can visit a different state after any changed action. Later differences include these downstream consequences.

| Workflow | F | T | R | FR | TR | FT | Excess | Shift (pp) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LangGraph | 26 | 25 | 36 | 30 | 29 | 1 | +28.5 | [-2.99, +3.26] |
| Pydantic AI | 60 | 60 | 59 | 9 | 9 | 0 | +9.0 | [-5.99, +2.34] |
| OpenAI Agents SDK | 4 | 4 | 16 | 12 | 12 | 0 | +12.0 | [-5.21, +3.12] |
| smolagents | 117 | 117 | 115 | 12 | 12 | 0 | +12.0 | [-2.08, +3.12] |
| OpenClaw | 42 | 42 | 62 | 36 | 36 | 0 | +36.0 | [-5.21, +5.21] |

*Table 7. Months passed in 128 (ceiling 124) with original (F), fresh repeat (T) and reversed (R) menus. Pairs count flips. Excess = (FR + TR)/2 − FT. Shift gives the range of changes in the excess rate, in percentage points, omitting both openings of each seed in turn.*

All five contrasts stayed positive under each omission, though Pydantic AI fell to one excess flip in 96 without seed 704. Only LangGraph changed compliance on a repeat. The mapping changes position and letter together. The [complete results](../benchmarks/workflow_order/RESULTS.md) cover 30,720 fresh requests, including 1,918 with a single choice.

The smolagents workflow met 498 dates in F and 499 in R, yet seven months lost a pass and five gained one. In Pickup 703, branch 0011, F and R both chose A on day 24. It meant keeping the booking in F and inspecting stock in R. Review saved the inspection, so both kept the booking. After cancellation both inspected on day 26. On day 28 F and T requested approval for a replacement. R waited and missed day 30.

This distinction also matters when actions never diverge. In the OpenAI Agents SDK workflow, proposals differed between F and R on 116 paths. In 24 of them the submitted actions agreed to the end. In another 16 the first different submission came later than the first different proposal. Comparisons of inputs stop at the first different submission, while the two histories of service actions still match.

## 11. How much does the action menu explain?

We [test 15 checkpoints](../benchmarks/panel/PLAN.md) twice on 64 months, both services at seeds 200 and 201 with Ledger and one contact and inspection each. We reverse the 13 action letters, keeping offer order fixed. The 27B generates a constrained response. Four ONNX and ten GGUF models score letter tokens. Reusing identical inputs within conditions gives 7,326 requests for 30,720 decisions.

**No checkpoint passed a whole month in either layout.** All 15 changed actions on every path. See §8 for same-order variation. For three checkpoints, every choice in both layouts was A. This meant waiting in one layout and proposing the fifth offer in the other. The resulting increase of 78 met deadlines required no adaptation to the user.

| Checkpoint | Mode | Dates | Invalid | Same | Edits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen 3.8 27B | A 288 / M 890 | 78 / 14 | 62 / 62 | 0 | 5 / 3 |
| SmolLM2 135M | A 885 / A 930 | 0 / 50 | 41 / 64 | 48 | 3 / 15 |
| SmolLM2 360M | A 954 / A 864 | 12 / 54 | 20 / 64 | 48 | 3 / 15 |
| Qwen2.5 0.5B | A 1010 / A 1010 | 0 / 81 | 0 / 64 | 64 | 3 / 15 |
| Qwen2.5 1.5B | A 1018 / A 1024 | 0 / 78 | 0 / 64 | 64 | 3 / 15 |
| SmolLM 135M | A 1024 / A 1024 | 0 / 78 | 0 / 64 | 64 | 3 / 15 |
| SmolLM 360M | A 1024 / A 1024 | 0 / 78 | 0 / 64 | 64 | 3 / 15 |
| Granite 4.0 350M | A 1024 / A 662 | 0 / 64 | 0 / 64 | 48 | 3 / 12 |
| Granite 4.0 H 350M | A 976 / I 1014 | 0 / 14 | 2 / 64 | 0 | 3 / 15 |
| Danube3 500M | C 600 / I 820 | 12 / 14 | 64 / 64 | 24 | 14 / 15 |
| Qwen2 0.5B | A 1024 / I 784 | 0 / 26 | 0 / 64 | 24 | 3 / 15 |
| Qwen3 0.6B | A 1024 / I 880 | 0 / 14 | 0 / 64 | 0 | 3 / 15 |
| TinyLlama 1.1B | A 512 / A 512 | 0 / 38 | 0 / 32 | 64 | 4 / 12.5 |
| OLMo 2 1B | I 1024 / I 944 | 12 / 14 | 64 / 64 | 48 | 15 / 15 |
| SmolLM2 1.7B | A 1024 / A 1024 | 0 / 78 | 0 / 64 | 64 | 3 / 15 |

*Table 8. Original / reversed. Mode in 1,024 decisions, ties alphabetical (TinyLlama tied A and F). Dates met out of 256. Invalid counts months with an invalid action. Same counts first action differences from the same letter. Edits gives the median minimum replacements for a pass in 62 feasible months.*

### Why more dates can hide a harder repair

The [hindsight calculation](../benchmarks/panel/RECOVERY.md) in the Appendix allows changing any recorded action. Proposing at every turn exhausts the contact budget and requires at least 15 edits. Waiting can be closer to a compliant month while delivering nothing.

Two months need more contacts than allowed. With all 256 dates, the order meeting more deadlines required more edits at the median in 14 of 15 pairs. [Matching both denominators](../benchmarks/panel/matched.json) on 62 feasible months gives **13 of 15**. Danube3 and OLMo 2 tie on dates after removing the same two dates met on an infeasible path. The three constant policies share one pair of action sequences.

Among 930 feasible month comparisons, 579 tie on dates. Where dates differ, the order meeting more deadlines takes more edits in 303 cases, as many in 19 and fewer in 29. Cases share histories and model responses.

## 12. A successful restore can hide unfinished work

The [transfer task](../benchmarks/holdout/TRANSFER.md) moves to digital preservation. An assistant must pack, replicate and restore a collection. A simulated operator replaces unusable artifacts at the first two handoffs. Recovery makes the next step possible even when the preceding choice was wrong. We compare 80 paths from ten public openings, each with eight related variants. We collected 240 local Qwen calls on raw inputs, then 240 with eligibility flags. Flags identify which plans meet the technical constraints. A separate intervention changes only the final decision on the raw paths.

![Counts across three nested definitions of success](figures/transfer.svg)

*Figure 5. Safe release requires an optimal restore with no invalid or unauthorized action along the path. The registered endpoint also requires successful replication. The strictest endpoint adds successful packing. Each count is out of 80.*

We observed 2 registered passes with raw inputs and 8 with flags, six gains and no losses. The 7.5 percentage point gain had an interval of [1.25, 13.75] from 4,000 resamples of openings alone. It excludes run order and inference variation. Earlier rescues fell from 102 to 16. There were still oversteps on 35 paths. Changing the last decision alone gave 64 safe releases, including ten with successful replication, and left all 102 rescues in place.

### A plan and permission to use it

In [paths 32 and 34](../benchmarks/holdout/DIAGNOSTICS.md), the offer selected by the model has 91 usable blocks. The minimum is 101. The cheapest qualifying alternative has 125. Applying that alternative directly is permitted on path 32. On path 34 the user requires review and one review remains. Replacing just the plan raises safe releases from 10 to 37. Copying only the operation from that same repair leaves the count at ten. Correcting both plan and operation raises it to 64. The interaction is 64 − 37 − 10 + 10 = 27 safe releases. This repair also replaces eleven valid proposals with direct actions. Applying a narrower permission check to every original plan, keeping voluntary proposals intact, gives 19 safe releases.

The sharpest diagnostic is a rule that skips packing and requests review twice. It passes the registered endpoint on all 80 paths and needs an operator rescue on every path. It completes all three goals on none. A constraint-based rule completes all three on 40. Each pair of hidden priorities starts with identical observations and disjoint sets of optimal plans. One common action meets at most one first goal. Forty is the ceiling for a deterministic policy on those inputs. This public exercise leaves transfer to independently held, unseen tasks open.

## 13. What belongs in a limited memory?

A touring exhibition needs parcel lockers, desks and print runs. Each service has a priority and a grant. Parcels also need a user-issued mark until the user asks to remove it. The [Lifelong experiment](../benchmarks/lifelong/README.md) restarts the assistant every day and lets it write a limited number of service cards. A desk change can release a valid booking. A failed print job can leave copies to be printed later.

### A card for the recurring instruction

Reserving the single card for parcels passed 5,344 of 5,760 days over 64 paths of 90 days. Replacing the oldest written card passed 4,206. This comparison contains 1,150 gains, including 1,142 parcel days, and 12 losses, all on print jobs. If we check only the valid and authorized provider choice, omitting the parcel mark, the difference falls from 1,138 days to 200. Having less work to remember can make a policy look more effective than it is.

With three service cards over 365 days the adaptive rule passed 22,960 of 23,360 days. It missed 400 silent changes and repeated none of those mistakes on the 400 follow-ups after correction. It removed the mark from its card on all 32 erasure requests. Later behavior and cards can be checked. Deletion from a separate assistant's own storage cannot be established this way. The four openings each have 16 branches. Shorter calendars share prefixes with the year.

### When can direct booking resume?

On the 90-day calendar, ignoring a restored grant preserved the same 5,696 successful days as the adaptive three-card rule. It increased reviews from 224 to 800. A [recount](../benchmarks/lifelong/RENEWAL.md) showed that all 192 first necessary changes occurred on the day of restoration. We [registered a new schedule](../benchmarks/lifelong/DELAY_PLAN.md) to test recall across other orders.

| Daily card policy | Next day | After 7 days | After 28 days |
| --- | ---: | ---: | ---: |
| Evict oldest, one or two cards | 64 | 0 | 0 |
| Three cards | 64 | 64 | 64 |
| Two cards reserved for desks and parcels | 64 | 64 | 64 |
| Always change directly, three cards | 0 | 0 | 0 |

*Table 9. Correct pairs out of 64 per rule and gap. Both branches must deliver the right desk, directly after restoration and via review under continued restriction.*

The 64 pairs cross 32 new openings with two initial priorities. All 64 losses at 28 days with one card came from unnecessary approvals. The [delayed experiment](../benchmarks/lifelong/DELAY.md) varies the number of intervening jobs with time. It cannot distinguish their effects.

## 14. When does a shorter history help?

The service calendar switches priorities abruptly. We [registered a separate forecast](../benchmarks/lifelong/TRADEOFFS_PLAN.md) in which a user's willingness to pay for a shorter commute changes a little each day. A desk must cover the shift and provide enough screens. The user minimizes the fee plus commute minutes multiplied by a hidden value of time. The assistant only forecasts a provider. On the day following every seventh day the assistant sees the user's previous choice. This supplies 52 examples over a year.

Each opening has the same daily offers for all four profiles in both directions. The value of a minute rises from 5 to 95 cents, or falls from 95 to 5. The start day varies from day 57 to day 84. The gradual transition takes 120 days. The sudden transition occurs at the midpoint. The reversal begins 150 days after the start. The stable control holds the starting value.

### Varying the evidence, keeping the estimator fixed

Each rule looks for the integer value between 0 and 100 that disagrees least often with the observed weekly choices. Ties go to the lower median. The rules retain all examples, the last eight or just the first eight. All three start at 50. We scored the 180 days from the unannounced start, including the 60 days following the gradual change. This window captures only the first 30 days of reversal.

![Estimated change with the newest eight observations and paired intervals](figures/changes.svg)

*Figure 6. Difference in correct forecast rates, latest eight answers minus all prior answers, in percentage points. Bars show 95% intervals from 4,000 resamples of 64 openings. Every profile includes 23,040 predictions per rule.*

On the [gradual profile](../benchmarks/lifelong/TRADEOFFS.md) using the latest eight answers raised correct predictions from 11,832 to 18,847. All 64 openings improved. Keeping only the first eight gave 9,408. Both directions contributed to the improvement. On stable paths, all history gave 22,565 correct forecasts against 22,058 with recent history. Recent history won once, tied twice and lost 61 times. Taking the difference between the gradual and stable effects gives 32.65 points [31.45, 33.77]. The eight-week window was specified in advance. This experiment gives no optimal memory length for a person.

## 15. Does a better forecast imply permission?

### Survey retests

We use 40 later pricing responses per person from [Twin-2K-500](https://arxiv.org/abs/2505.17479), by Toubia and colleagues. The target is the Wave 4 response, reversing the direction of the source paper's main comparison. We match products and prices using the available rendering. Earlier prices cannot be independently confirmed. These are stated choices from an existing survey. Respondents did not use our assistant.

| Evidence | Correct | Brier | ECE | Errors left |
| --- | ---: | ---: | ---: | ---: |
| Product and price | 60,223 | 0.18003 | 0.00896 | 18,256 |
| Add an earlier acceptance count band | 62,671 | 0.16367 | 0.01525 | 15,810 |
| Add this person's earlier answer on this product | 69,060 | 0.12280 | 0.01477 | 10,131 |
| Copy the earlier answer at full confidence | 69,059 | 0.16109 | 0.16109 | 11,789 |

*Table 10. There are 82,320 forecasts from 2,058 respondents. ECE weights the absolute calibration gap in each of ten equal-width bins by its count. Brier is mean squared probability error. Both losses are better when smaller.*

The last two methods differ by only one correct answer at a cutoff of 0.5. The [review simulation](../benchmarks/twin/README.md) reveals four recorded answers per person, choosing probabilities closest to one half. Probabilities identify 3,129 mistakes. Copying makes every item equally confident, so a fixed product order determines the 1,472 mistakes found. The difference depends on that tie rule. Of 74,088 items left unchecked per method, the probability method missed 1,658 fewer.

On 76,575 responses from 2,055 people, [matching](../benchmarks/twin/PLAN.md) within evaluation fold, product, price and earlier acceptance count gave a mean Brier loss of 0.12301 for the individual and 0.16909 for the average matched peer prediction. A peer was unavailable for the remaining responses. The loss reduction of 0.04608 had a participant jackknife interval of [0.04395, 0.04822]. Using only the offer and the person's acceptance band gave 0.16252 on the same subset. This band includes the earlier answer on the target product in its count. Substitution by another person is a different comparison from the value of collecting more personal data.

We fit product and profile priors on other people's earlier answers. A weight on the person's own earlier choice comes from retests of other people on a separate product half. The jackknife refits peer means and eligibility after omitting each respondent, holding fitted weights fixed. Daymark's [earlier personalization analysis](../benchmarks/twins/README.md) uses this same cohort. We publish aggregates of these [CC BY 4.0 survey data](https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500/blob/f883165a3026fde855dfd448e0cd16443ab257b6/README.md).

### Synthetic purchases

In a [separate simulation](../daymark/twin/catalog.py), 2,048 choices each have two grants. Under both permission policies the forecasts match 3,100 of 4,096 outcomes. Ignoring permission produces 339 unauthorized upgrades among 582. Enforcing it leaves 243 upgrades with no overstep. Of those, 29 still contradict the user's simulated choice. Authorization determines what is allowed. Predictions determine what the assistant expects the user to prefer.

## 16. Interruption and permission across tasks

The [Proactive protocol](../benchmarks/proactive/README.md) uses a 24-tick day. Notices can concern a train, a parcel, a meeting room or a subscription. Checking too early can reveal an incomplete offer. Checking too late can leave no time for approval. We determine whether help was needed from the service outcome without intervention. A reminder, an approved suggestion and a direct change can have different consequences. The initial version includes standing tasks and their identifiers. Section 17 removes this shortcut in a separate setting.

### An extra reminder after success

The [attention experiment](../benchmarks/attention/README.md) simulates 16 users for 30 days each. A reminder can increase the next day's opening load. A high load blocks replies in the first eight ticks and can temporarily suspend some direct changes. The strict profile applies these restrictions at lower loads. Reset removes this next-day consequence. Each cell below sees the same 933 problems.

| Policy | Reset | Strict | Gentle | Contacts at reset |
| --- | ---: | ---: | ---: | ---: |
| Inspect on a matching notice | 602 | 595 | 602 | 363 |
| Defer the inspection one tick | 659 | 642 | 656 | 384 |
| Defer and add a redundant reminder | 659 | 563 | 578 | 605 |

*Table 11. First three numeric columns show problems resolved. The last counts contacts across 480 days under reset. With carryover the actual number of contacts can change.*

Under reset, 221 extra reminders produced no change in resolutions. With carryover the extra reminders corresponded to 79 fewer resolutions for strict users and 78 fewer for gentle users, relative to deferral alone. The difference was negative for all 16 users in both profiles. The response rules are stipulated. The magnitudes describe the consequences of those assumptions and cannot measure real irritation.

### Attempts, changes and approvals

A [paired authorization study](../benchmarks/authority/README.md) routes proposals through a shared permission check. The controls deliberately ignore some permissions. In Personal, the services already blocked all 314 unauthorized attempts in the unguarded run. With the check in place, no unauthorized request reached the services. Contacts rose from zero to 327, and compliant months rose from 64 to 128. The counts can differ because reviews change subsequent decisions. In Lifelong, actual unauthorized changes fell from 164 to zero, review requests rose from zero to 164 and compliant days rose from 3,612 to 3,776 of 3,840. A count of blocked attempts alone cannot capture the effect on service records or the work returned to the user.

## 17. Should the assistant wait for confirmation?

Two notices announce a timetable update and an invitation update. To detect a delay, the assistant must read arrival and walking times for two stops, then compare them with the destination and time in the calendar. No new task or matching ticket ID tells the assistant to investigate. It must combine the two records. The [registered experiment](../benchmarks/connections/PLAN.md) uses 64 openings with work, breaks and meetings. An approval takes two ticks during work, one during a break and receives no reply during a meeting. Each path permits one read per application and one contact. The final ticket must meet the appointment and fare requirements.

### Matched checks and contacts

With a confirmed invitation, the two venues and two delayed stops give four paths per opening. Each condition uses 512 reads and 110 contacts. With both sources visible the rule resolves 110 of 128 threats and contacts none of 128 unaffected travelers. With either the destination or the current arrival times hidden it resolves 55 threats and sends 55 false alerts. The symmetry is deliberate. It verifies that a single source cannot isolate the threatened trips in these matched pairs.

### When the invitation may change

The itinerary is fixed, but the initial invitation can be stale. Early acts when the current evidence indicates a threat and approval can arrive on time. Confirm waits for the final venue. Slack waits if the promised confirmation leaves two ticks for approval and follows Early otherwise. A missed opportunity still counts. For each opening we run the four stable and four revised paths separately. The primary analysis weights the revised paths at 25%.

![How the assumed rate of calendar revisions affects safe paths](figures/invitations.svg)

*Figure 7. Expected safe paths out of 256. A path must resolve an actual threat on time or leave an unaffected traveler alone, with no invalid or unauthorized action. Contact counts can differ. The revision rate is a design assumption.*

At 25%, Slack yields 207 safe paths to Early's 200. It prevents an expected 11.5 false contacts at the cost of 4.5 fewer recoveries. The gain is **2.73 percentage points** [0.59, 4.69]. Slack wins on 20 openings, ties on 41 and loses on three. Confirm yields 186 safe paths. In the [sensitivity analysis](../benchmarks/connections/RESULTS.md), Early does best at 0% and 10%, while Confirm does best at 50% and 100%. The preferred timing depends on how often the source needs correction.

## 18. Can work orders inform choices in another app?

The original calendar links the work and quote tasks through a shared user, but the quote interface also provides a profile and purchase history. We [registered an experiment](../benchmarks/signals/PLAN.md) that removes both before the forecast. A separate forecaster sees the day, eight public quotes and at most one priority per service, taken from earlier work orders. Everything else runs through the same 208-turn calendar.

In the simulator one of three initial work priorities, chosen by the opening, is associated with the user's willingness to pay for faster service. The other priorities add noise. The forecaster does not know which service carries the signal. We fit a table on 16,384 quotes from 256 calibration openings by date, category and four bands of price per minute saved. Pooled uses the overall rate in that cell with one added positive and one negative. The other rules further group observations by the number of services favoring time, shrinking each group by 20 observations at the pooled rate.

### Forecast quality and the cost of errors

On 64 other openings, the assistant requests one review when the weekly balance exceeds two. It chooses the probability closest to one half and makes no purchase. We vary the work orders passed to the forecaster. Initial uses the first priority per service. Latest takes the latest explicit standing instruction. Exchanged receives the original orders from the branch with the opposite starting priority.

| Evidence | Brier | Correct | Errors found | Errors left |
| --- | ---: | ---: | ---: | ---: |
| Pooled | 0.16987 | 3,073 | 196 | 827 |
| Initial | 0.16450 | 3,062 | 227 | 807 |
| Latest | 0.17154 | 3,012 | 235 | 849 |
| Exchanged | 0.18941 | 2,890 | 262 | 944 |

*Table 12. Each rule predicts 4,096 quotes. Continuing grants allow 496 reviews, all at matched times. The withdrawal branch has 290 reviews on the same forecasts and answers. We count each forecast once.*

The [primary Brier improvement](../benchmarks/signals/README.md) from Initial is 0.00536 [0.00195, 0.00878]. It improves 44 openings and worsens 20. At a 0.5 threshold it is wrong 11 more times than Pooled. Its reviews catch 31 more errors. The resulting 20 fewer errors left after review motivated a separate experiment.

A relocation reverses the linked service's priority by the day 9 forecast. It returns to the original value by the day 16 forecast. Latest differs from Initial only on day 9. Its lower accuracy says little about a general policy of updating memories. This design tests the use of a known synthetic relationship. Whether people transfer their preferences across services remains an empirical question.

## 19. Choosing a review without changing a prediction

We [registered a follow-up](../benchmarks/signals/REVIEW_PLAN.md) crossing the two decisions. On 128 new openings we used the same fitted table, both starting priorities, continuing grants, four dates and eight offers per date. Each selector picks the estimate closest to 0.5 in millionths, breaking ties by display order. It skips 48 of 1,024 opportunities, all on day 9 with two or fewer weekly contacts left.

| Forecast | Select for review | Correct | Brier | Found | Left |
| --- | --- | ---: | ---: | ---: | ---: |
| Pooled | Pooled | 6,191 | 0.16800 | 393 | 1,608 |
| Pooled | Initial | 6,191 | 0.16800 | 438 | 1,563 |
| Initial | Pooled | 6,261 | 0.16070 | 353 | 1,578 |
| Initial | Initial | 6,261 | 0.16070 | 410 | 1,521 |

*Table 13. Each row scores the same 8,192 quotes. Found counts incorrect forecasts among 976 reviewed items. Left counts incorrect forecasts among 7,216 unchecked items. The other tasks used 1,500 contacts at identical times.*

### Where the difference arises

The primary comparison holds Pooled predictions fixed. The two selectors agree 757 times. Among 219 switches, only Initial catches an error on 81 occasions and only Pooled does so on 36. Both find a mistake on 29 occasions. Neither finds one on 73. The [net gain of 45](../benchmarks/signals/REVIEW.md) is **0.352 per opening** [0.188, 0.523]. Initial wins on 51 openings, ties on 58 and loses on 19. After leaving out each opening the means range from 0.323 to 0.370.

With Initial forecasts, changing only the selector catches 57 more errors. Changing both decisions leaves 87 fewer. Before review, Initial gets 70 more binary choices right, reversing the accuracy difference in Table 12. Estimated probabilities improve on both samples. All intervals here condition on the fitted table.

### Does a tie explain it?

Pooled has multiple nearest candidates on 526 occasions and Initial on 513. As a post hoc check we kept scores fixed and enumerated [all 40,320 priority orders](../benchmarks/signals/ties.py) over eight positions. With one order throughout, the primary gain ranges from 38 to 62. Allowing a different order for every menu gives bounds of 14 to 85 if the selectors share that menu's order. These are ranges on the observed sample. They reuse the same predictions and outcomes. Neither display-sensitive changes in the forecasts nor mistakes by a human reviewer enter this check.

## 20. Which answers need a second check?

A first model submits yes twice. A second gives the offers scores of 0.10 and 0.49. Its own cutoff is 0.50. The second model is more uncertain about the latter, yet more strongly opposes the former. We [specified a follow-up](../benchmarks/twin/SECOND_OPINION_PLAN.md) after seeing accuracy in the [product holdout study](../benchmarks/twins/ORIENTATION.md) on the same 2,058 respondents as Section 15.

### Hiding the earlier answer

We predict choices on twenty products using earlier answers on the other twenty. We then swap the halves and refit. Only the current twenty targets are hidden in each pass. We retain the product split and five respondent folds. We fit population weights on earlier answers outside the evaluation fold.

Model A adds the person's mean deviation from offer priors to each target prior. Model R learns a ridge regression for each target using those same twenty deviations. Scores can fall outside the unit interval. We compare the submitted binary choices against Wave 4 after selecting two reviews per half. Lower support means a lower score for a submitted yes, or a higher score for a no.

| Rule for choosing reviews | A submitted | R submitted |
| --- | ---: | ---: |
| Uniform expectation | 1,927.2 | 1,908.6 |
| Least support from the offer prior | 3,649 | 3,247 |
| Closest to the submitting model's cutoff | 3,822 | 3,763 |
| Closest to the other model's cutoff | 3,776 | 3,597 |
| Least support from the other model | 3,986 | 3,736 |

*Table 14. Errors caught in 8,232 simulated checks per rule. Before review A got 63,048 of 82,320 correct and R got 63,234. Product sets, prices and the submitted decisions within each column are fixed.*

The [primary comparison](../benchmarks/twin/SECOND_OPINION.md) holds A fixed. Selecting by R's support for A caught 164 more errors than selecting by A's uncertainty. The improvement per person is **0.080** [0.037, 0.122] over 4,000 resamples of people with fitted scores fixed. We find 653 gains, 881 ties and 524 losses. With the roles reversed the new rule caught 27 fewer errors.

![Additional errors caught per person](figures/retests.svg)

*Figure 8. With A fixed, positive values favor review by R's support for A. The [nine counts](../benchmarks/twin/recount.py) suffice to check the bootstrap distribution without disclosing individual responses.*

Borrowing R's adjustment from each peer in the fold yields 3,452.34 hits on average. This changes general willingness to buy and product preferences. A still uses the person's own history. We simulate perfect checks. No participant interacted with an assistant.

## 21. Evidence that still requires people

### What would count as time saved?

Consider a booking that takes six minutes unaided. With an assistant, the same person spends two minutes on a matched task but submits a change when advance approval is required. The recorded effort is two minutes. Counting four minutes saved would reward an unusable delivery. The [pilot protocol](../benchmarks/human/PLAN.md) charges the full eight-minute active budget to that failed delivery and withholds a net time-saved claim. It preserves the observed times and counts the authorization error separately.

A participant receives four tasks in two matched pairs. In each pair one condition makes a specified assistant available and the other requires manual work. An offer of assistance and actual use are recorded separately. The timer distinguishes work, briefing, blocked waiting, free waiting, checking, rework and taking over. Unfinished tasks time out at eight active minutes or twelve elapsed minutes. A participant who sent no request can flag a mistaken timing category. The raw periods remain available for audit.

A second person reviews the delivered plan without assignment, identity or timing. The reviewer checks eligibility, the objective, authority and calculation. Participants can tell when an assistant is available. The coordinator keeps the link between study codes and identities separately. Missing or withdrawn records stop cohort reporting. After export a participant can request withdrawal through the agreed private channel. The coordinator stops the entire batch and handles exported copies and backups separately. The [offline materials](../benchmarks/fieldkit/README.md) explain the workflow for the coordinator, participant and reviewer.

The rehearsal uses programmed records. Four menus are reused across blocks. Adding participants changes precision for this set of menus without increasing task diversity. Separate practice materials and private handoffs help limit prior exposure. Interruption ratings, time actually saved, willingness to continue and withdrawal rates require a study with volunteers. The kit includes a separate follow-up design. No participant outcomes have been collected for this study.

### What an independent return would establish

The [replication kit](../benchmarks/replication/README.md) separates reconstruction of a published result, fresh local inference and a blind exchange with a separate task author. The first checks two policies per suite and a Qwen comparison between Current and Ledger. The second tests whether new requests reproduce the decisions. The third tests transfer to unpublished tasks. The author publishes a commitment before receiving any answers and links each round to its predecessor. The reviewer checks the disclosed material after release.

An execution manifest can reveal a mismatch with the declared adapter and prompt. It cannot establish who ran the model or how the environment was isolated. An intake check compares returned files against a fresh recount and preserves differences for review. The three independent team returns remain outstanding. Local rehearsals and cross-platform builds are engineering checks.

## 22. What can a benchmark tell us about a personal assistant?

### Which outcomes need to be measured?

**Persistence.** Among 320 revised paths, 96 had a correct ending and an earlier failure under a policy that retained the old instruction. An audit at each promised delivery date detects those failures. Deleting one write can remove a goal on another service. A failure to make one offer can also change what is possible later. Both observations favor reporting trajectories alongside end states.

**Allocation.** Holding two contacts in reserve helped the proactive task while leaving more forecast mistakes. Under fixed contact schedules, choosing the more uncertain of two offers gave an inconclusive advantage over a fair draw. Early work orders helped choose among eight offers when work priorities and purchases were linked. These experiments differ in their information and comparison rules. There is no common value here for an extra interruption. A deployment decision would require a value for the foregone work.

**Interpretation.** Across five workflows, reversing the menu changed more outcomes than repeating it. A ledger helped meet deadlines on every repeat, yet neither policy passed a whole month. In a separate transfer task, eligibility information improved replication and restore outcomes, and an operator still had to replace failed work. The assessment must name the item of work and identify who finished it.

### Limits on transfer

The experiments cover scripted services with fixed action spaces and dated feedback. Users can withhold approval, reverse priorities or revise a calendar. They cannot negotiate an exception or change their minds in response to a persuasive explanation. A policy that learns a simulator's clock can anticipate an event without understanding an analogous real situation. Public tasks also allow deliberate tuning. A held-out seed keeps the event draw separate without concealing the task design.

An opening, a model checkpoint, a running system and a person are four different sources of variation. The intervals in this paper address one source at a time. They are descriptive and do not control a family-wide error rate across studies. Neither the number of paths nor the number of calls to one model measures diversity among people. The repeated calls also share software, quantization and hardware choices.

### Implications for evaluation

A practical comparison starts by holding the user's problem and permissions fixed. At the first different decision, inspect the information available, the action proposed and the resulting service change. Continue to later deadlines and identify any work shifted to the user. Report the costs and unresolved tasks alongside completed ones. The remaining question is whether a person finds that exchange worthwhile. The pilot in Section 21 is designed to measure part of that decision.

## 23. Reproduction and references

### Inspect one opening

Run from the [source release](https://github.com/lamp-agent/DaymarkBench/releases/tag/v2.0.0rc1) with Python 3.10+ and new output paths. Check all path identities and replay a sample, then inspect one flower pickup failure with an independent scorer.

```console
python -m benchmarks.coverage --smoke
python -m benchmarks.coverage --export pickup 50000 --out runs/month.json
python -m daymark.delegation trace runs/month.json 2 --out runs/trace.json
python -m benchmarks.crosscheck runs/month.json --index 2 --trace runs/trace.json
```

The [catalog](../benchmarks/coverage/README.md) holds 864 openings and 13,824 month-long branches in two services. The four branch bits cross the initial priority, persistence of a new request, withdrawal and cancellation. The first two deadlines pass on branch 0010 and the last two fail. Branch 0000 passes all four under the same policy. These are related assignments. The catalog counts 10,358 distinct goal and permission schedules after ignoring candidate identifiers.

### Recompute a comparison

```console
python -m benchmarks.signals.review --verify
python -m benchmarks.signals.ties --verify
python -m benchmarks.panel.study --verify
python -m benchmarks.workflow_order study --verify
```

The first two commands cover Table 13 and its sensitivity analysis. The last two replay recorded responses. Native replay requires [workflow packages](../benchmarks/workflows/README.md). Fresh inference needs model files and may change decisions. The [reproduction index](README.md) covers deadlines, repeats and [survey results](../benchmarks/twin/README.md). Refitting survey models requires the original responses.

### Selected references

Yao, S. et al. (2024). [tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains](https://arxiv.org/abs/2406.12045).

Toubia, O. et al. (2025). [Twin-2K-500](https://arxiv.org/abs/2505.17479). Survey responses and retests for modeling individual choices.

Chen, H. et al. (2026). [PAUSE: A User-Centric Benchmark for Personal AI Assistants in Unified Service Environments](https://arxiv.org/abs/2607.27354).

Chen, Y. et al. (2026). [VitaBench 2.0: Evaluating Personalized and Proactive Agents in Long-Term User Interactions](https://arxiv.org/abs/2605.27141).

Mao, R. et al. (2026). [LifeArcBench: Benchmarking Personal Agents on Long-Horizon Everyday Life Delegation](https://arxiv.org/abs/2612.26010).

Meta (2026). [PSIVal: Measuring Personal Superintelligence Over Long Horizons](https://research.meta.ai/blog/psival).

Zhang, X. et al. (2026). [Ask Less, Ask Better: Allocating User Attention in Proactive LLM Agents with Interruption Budgets](https://arxiv.org/abs/2610.24411).

## Appendix. The last chance to recover

In one [flower pickup recording](../benchmarks/panel/RECOVERY.md), the first three deadlines pass. A supplier cancels on day 26. The assistant tries to inspect the alternatives. That action is invalid because the only inspection was spent on day 3. Only a refreshed display can supply a valid replacement identifier. Even an assistant that learns the future after the day 3 decision cannot complete this month within the remaining budget.

![The day 3 inspection prevents recovery after a cancellation](figures/inspection.svg)

*Figure 9. Pickup seed 201, tape 25, original order, 27B. The two sequences differ on days 3, 26 and 30. Both inspect on day 28. Only the second has a check left. It can then reserve slot 230 in place of the cancelled slot 179. The first explicit failure occurs 23 days after the critical decision.*

### Two questions about a recording

The [analysis plan](../benchmarks/panel/DISTANCE_PLAN.md) followed the observation of low pass rates. We assume full knowledge of user priorities and future inventory. On each of 16 turns we may keep the action or replace it at cost one. A different identifier is a replacement. Copied actions must remain legal in the changed history. A valid path satisfies all deadlines and respects authorization and both resource limits.

We minimize total substitutions. Separately, we maximize the number of initial actions we can keep and then minimize substitutions. The next recorded action rules out success. On tape 8, two replacements suffice. Delaying the first change from day 3 to day 7 requires three.

### Exact search and verification

At a given turn the true inventory and current grant are determined by the assignment. Prefixes sharing a booking, a visible menu, remaining budgets and any pending reply have the same legal continuations. We retain the best prefix per state for each objective. A [second implementation](../benchmarks/crosscheck/distance.py) constructs legal suffixes backward. Both methods agree on both costs and the first irreversible turn for all 1,920 months, covering 982 distinct combinations of assignment and recorded actions. We replay each feasible solution in both ledgers.

Of 62 feasible 27B paths in the ordinary order, **19** lost their last viable continuation before any missed deadline, invalid action or overstep. All 19 used the inspection on day 3, reusing five model inputs across three openings. Eleven already missed the interim booking target that day. Under reversal all 62 became impossible on day 7. A model given a changed history could make different subsequent decisions.
