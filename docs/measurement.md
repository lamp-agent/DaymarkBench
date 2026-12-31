# What evidence makes a personal assistant reliable?

[Project home](../README.md) · [SDK contract](sdk.md) · [Independent study guide](independent-evaluation.md) · [Related work](literature.md)

Suppose a colleague hands you the latest account statement. A refund appears under “paid.” Did the card receive the correct amount? Were the points returned? Did the merchant leave store credit alone? A single visible label can accompany different ledger states. In [the returns task](../benchmarks/services/market.md), the evaluator reads the actual records at three dates.

The same problem arises in a monthly comparison of assistants. A correct state on the last day can conceal weeks of delay, an unauthorized edit or work done by a human. DaymarkBench exposes the points in a sequence where those explanations differ.

## 1. Define what the user delegated

For each task, specify the user's goal at each checkpoint, the actions delegated to the assistant, the actions requiring review, the allowed contact budget and what would happen without help. A path is the ordered interaction from a fresh assignment through its last assessment. A branch is one path that shares its initial situation, or opening, with others. A new branch can change the user's priority, a provider event or the scope of permission.

Keep changes to the outside world fixed across a policy pair. Run each policy from the beginning. Once its first action differs, later observations are allowed to diverge. Feeding identical future messages after a missed cancellation could send a notice about an item that no longer exists.

There are three distinct comparisons.

| Design | What stays fixed | Question |
| --- | --- | --- |
| Prospective paired run | External assignment and events | How did the two policies perform over their own trajectories? |
| One changed decision | History up to that decision, then the same policy on the resulting state | What can this action change downstream under this continuation rule? |
| Fixed trace replay | All recorded actions except a stated edit | What depends on the omitted or repaired step if no one replans? |

The [one-day intervention](../benchmarks/journey/INTERVENTION.md) uses the second design. In [a transfer diagnostic](../benchmarks/holdout/DIAGNOSTICS.md), changing a final proposed plan and changing how it seeks authorization can both matter. The order in which the two edits are introduced changes the apparent contribution of each.

## 2. Separate a proposal, a write and a result

The policy sees an observation, including the last receipt when available. The engine validates its next action, applies current authority and budget rules, asks the service to settle any eligible write, and records the resulting state. Each task defines the time at which a goal is assessed. A service can reject a well-formed action, accept the wrong change or defer an effect. A later correction cannot erase the fact that an earlier check failed.

For an all-deadlines task, a safe path must meet each dated goal, respect authority and avoid invalid actions. A forecast instead receives a proper probability loss and an initial correctness count. Post-review errors and spending have their own denominators. The simulator can know which request would have gone wrong without help. A real deployment needs its own evidence for that counterfactual.

[Authorization controls](../benchmarks/authority/README.md) log both proposed actions and actions that reach the simulator. If a wrapper reroutes direct changes into requests for approval, count the prevented attempts and the new reviews. A reduction in submitted violations can follow directly from the wrapper's rule. The user may still receive an unwanted result that was within the grant.

## 3. Give the assistant a finite share of the user's attention

[Journey](../benchmarks/journey/README.md) runs 208 decisions in 30 days. One session manages an exhibition, processes a daily work order, monitors six days of alerts and forecasts four sets of choices. Asking for a review draws on the same weekly balance as asking for a change in another service. Unused contacts expire at the reset. Separate restrictions on each service still apply.

With four contacts per week, a deterministic policy that preserved two contacts at forecast time resolved 96 additional needs across 256 matched paths and left 241 more prediction errors after review. Its 96 additional proactive contacts account for the entire increase in resolutions under these response rules. In 35 of 64 openings, the number of recoveries stayed the same. [The fresh-opening study](../benchmarks/journey/ROBUSTNESS.md) shows results at five limits. Each limit reuses the same openings.

At the same number and timing of contacts, which forecasts deserve review? In a [second experiment](../benchmarks/journey/MARGIN.md) with 938 such choices, reviewing the most uncertain item left 24 fewer errors than a fair coin would in expectation. Across 64 fresh openings, the interval ranged from 0.016 more errors to 0.781 fewer per opening. The direction remains uncertain.

A contact is a discrete request for attention. Assigning it a duration requires measurement. Even if two policies use the same number of contacts, one might ask the harder questions or interrupt at a worse moment. The [attention simulation](../benchmarks/attention/README.md) makes one mechanism explicit by letting repeated alerts delay future replies. The [human pilot](../benchmarks/human/README.md) specifies how to record elapsed and active review time with participants.

## 4. Look for a simpler explanation

**A higher score can come from the interface.** Reverse the mapping between action letters and operations. Keep offers, instructions and deadlines fixed. A model that always emits the same letter can now meet different deadlines. [These layout runs](../benchmarks/panel/README.md) compare each checkpoint with itself because templates, quantization and inference methods differ between models.

**A passed month can require very little adaptation.** On one eight-opening panel, booking once from the initial preference and then waiting passes 32 of 128 months. The same control passes neither member jointly in any of the 64 preference pairs. [The diagnostics](../benchmarks/panel/DIAGNOSTICS.md) separate ability to handle a changed brief from success when the original plan happens to survive.

**A forecast can be good and still need review.** In a reanalysis of [Twin-2K-500](https://arxiv.org/abs/2505.17479), copying the person's earlier binary choice and fitting a probability model give almost identical correct counts, 69,059 and 69,060 of 82,320. With four simulated reviews per person, the respective residual errors are 11,789 and 10,131. The [survey analysis](../benchmarks/twin/README.md) uses previous answers to the same product. It addresses stated choices on retest. The permission experiments use separate synthetic orders.

## 5. Match the unit of uncertainty to the experiment

For an outcome, first pair the two arms within every branch. Sum those changes within the opening. The mean of these opening totals is a difference per opening. Retain complete openings when resampling. If a comparison has only a single opening in each domain, repeated generation can describe variation at those openings but cannot supply a sample of other openings.

The [path catalog](../benchmarks/coverage/README.md) has 13,824 months in 864 groups of 16. Treating those months as independent would count shared decisions many times. In the [architecture comparison](../benchmarks/panel/README.md), a net change of zero hid two gains and two losses. Report each direction, the cases affected and the number of opportunities alongside the total.

## 6. Decide what a third party can check

A portable record can support deterministic replay of decisions and an account of the scored state changes. It cannot prove who operated the model, how long a person spent on the task, or what a new model call would produce. Reported model timings cover the acquisition environment and include its load. Use the [replication protocol](../benchmarks/replication/README.md) to distinguish replay, new inference and transfer to independently authored tasks.

When a study uses public cases, publish the declared prompts, generator revision, unit of analysis, exclusions, controls and setup. For an unreleased assignment, a separate author can retain the answer key, commit to the task family, deliver one question at a time and obtain predictions before releasing scoring material. A [submission to the public board](submit.md) has a different purpose. Its evaluator replays a recording as data. It does not execute contributed agent code.

The release gate compares matching designs only. It flags lost outcomes even when gains elsewhere are larger. For a deployment decision, inspect the affected paths and set an explicit policy for the costs that the particular user accepts. The board keeps those outcomes in their original units.
