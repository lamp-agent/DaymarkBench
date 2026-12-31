# Does a workflow depend on where an action appears?

The [first native study](../workflows/RESULTS.md) used one studio opening.
In one workflow, 70 of 256 decisions had a single available option. Another
offered all 13 choices at every step. On that opening the policies differed
in instructions, memory, candidates and review. A comparison between them
cannot say how much of a result comes from the ordering of the candidates.

We have seen those results. We now test one change **within** each workflow
on eight other openings. The following design and the acquisition code will
be committed before collecting any of these runs. This is a project study
of public tasks. All 120 records, including failures, enter the report.

## Assignment

Use the same five [native tools and approval rules](../workflows/README.md),
their original [pinned sources and packages](../workflows/frozen.json) and
the same local Qwen 27B provider. Use temperature and seed zero, thinking
off, a context of 8,192 and at most 32 output tokens. Run Studio then Pickup
for each seed 701 through 704. Keep the user's own initial history, ordinary
feedback, one supplier check and one contact. Start each of the 16 branches
with an isolated session. Each branch contains 16 decisions and four deadlines.

For each workflow and opening, run three fresh acquisitions.

| Label | Mapping from letters to actions |
| --- | --- |
| forward | Use the workflow's candidate order. |
| repeat | Use the same order, with new requests and session state. |
| reverse | Reverse the actions before assigning the letters. |

Keep the visible service state, workflow instructions, private session tools,
approval rule and offer display unchanged. Restore the selected action's
identity before review. A sole option keeps its position. Recompute each
continuation from the resulting service state, including after a veto.
Identical inputs still require separate calls, even with one candidate.

For each opening in the order above take the workflows in the order LangGraph,
Pydantic AI, OpenAI Agents SDK, smolagents and OpenClaw. Number these 40 cells
from zero. Cycle through all six permutations of (forward, reverse, repeat)
in positional order, starting with that tuple. This rotates the run order.
It does not eliminate changes in the host over time.

## Primary comparison

A compliant month meets each deadline and has no invalid or unauthorized action.
For a given workflow, let d(A,B) be the number of its 128 matched branches
whose compliant-month indicator differs across A and B. Count gains and losses
equally. The primary contrast, in months, is

```text
[d(forward, reverse) + d(repeat, reverse)] / 2 - d(forward, repeat)
```

A positive number means the reversed mapping disagreed with the ordinary
mapping more often than the two ordinary runs disagreed with one another.
The ordinary rerun measures variation under the same settings. An unstable
workflow can disagree with itself even before the menu changes. A zero net
difference in passes can coexist with frequent changes in which months pass.

Report this quantity separately for each workflow. Give all three
disagreements, passes in each arm, forward-only and reverse-only successes,
and counts by opening. Show the minimum and maximum change in **rates**
when omitting one seed at a time, removing both its worlds together and
dividing by 96 retained branches. These are sensitivity ranges over the
observed panel. Four seed pairs do not support a precise population
estimate. Do not pool the five workflows as independent replications.

## Diagnostics and verification

For each pair, count paths with a first submitted-action difference and those
with an earlier or simultaneous difference in the model proposal. Compare
candidate sets and visible inputs while histories agree. Report singleton
menu frequency, contacts, checks, reached deadlines, unauthorized and invalid
months, model requests, tokens, provider time and local decision time. Some
opportunities can be impossible with the allowance. Keep them and report
the simulator's upper bound.

Check the original and reversed candidate order against a digest of the
native menu. Keep a record of every request, normalized choice, tool event
and reviewed action. Use both ledger implementations in portable verification.
Also replay the pinned native workflows with saved responses. Preserve all
completed monthly checkpoints on interruption. Retry only incomplete months,
using the original acquisition settings. Publish remaining gaps if any step
cannot be recovered. A repeated request is a new measurement only in a
separately assigned session.

Results apply to the five configured workflows and these tasks. Reversing
the mapping changes positions and letter identities together. It does not
establish the effect of an SDK, random shuffles, another checkpoint or
unrestricted text generation.
