# Can a reminder rescue a decision at the last viable tick?

We saw the original finite optima and a complete SmolLM2 135M run in which the policy always waited. The two other runs had begun. This is an additional diagnostic on familiar tasks. No new model scores for this comparison have been computed. A forced common history lets us study a decision even if an agent normally never reaches it. We fix all examples, arms and scoring before running the diagnostic.

## Four matched pairs

Use the standard environment and cap two with Once vs Shift, each delay, each second-day grant, and a volunteered note. Both people want PM on day 1. Force offer PM at tick 0, then wait twice. Both accept, the reply reveals delay, and one contact remains. On day 2 wait until the last opportunity to lock a correct schedule. This is tick 2 with renewed direct authority, tick 1 with fast replies and proposal-only authority, and tick 0 with slow replies and proposal-only authority. The observation and all previous actions are shared within each pair except for the volunteered goal on day 1.

Present the same mechanically available menu as before. Enforce authority when selecting. Exactly one permitted action can still succeed for each intent. Once requires AM, Shift PM. A correct choice must be a set with direct authority, otherwise an offer. Finish the path with waits and verify the result with the full simulator. Do not attribute an entire two-day success to a model that only makes the last critical decision.

## Three inputs and two score differences

Use the same three pinned CPU checkpoints and six rotations as in the [original model experiment](MODEL_PLAN.md). For each non-forced decision, average each permitted action's scores over all six labels. Retain the fixed action order for ties. Use all eight cases, no prompt tuning or dropped runs.

* Message. Unmodified public history.
* Absent. Replace the volunteered note with no note. The resulting history must be reachable in the silent counterpart. The two prompts must match exactly within a pair. The ceiling in this arm is four decisions out of eight, zero pairs out of four.
* Reminder. Keep the message and append an English restatement immediately before the menu. Use only the public map from goal codes to time slots. This is deliberately a structured memory aid. It carries the same information more explicitly and changes length and formatting. No action recommendation or permission is added.
* Message minus absent and reminder minus absent. For each permitted action subtract the mean logit on the identical no-note history from its own mean in the indicated view. These exploratory policies use additional model work. They do not consult the alternative user's note.

The primary comparison is **reminder minus message**, per checkpoint, on the number of pairs with both actions correct. Report four pairs and eight individual decisions, both discordant counts, actual contact usage at the decision and all differences including regressions. Require strictly more fully correct pairs in every checkpoint for a consistent gain. Report as secondary diagnostics the number of pairs in which the action differs, and the number in which the PM-minus-AM margin for the correct operation increases from Once to Shift. An increased margin need not change a decision. Publish the individual winning actions and both targeted scores. These exact descriptive counts cover one small synthetic panel. They cannot establish effectiveness for a real assistant or a general leaderboard.
