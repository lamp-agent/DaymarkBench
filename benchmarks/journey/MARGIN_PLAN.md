# Which review is worth a contact?

## Registration and scope

Freeze this plan before collecting the panel. Development is confined to openings
0–3. The original Journey comparison (8100–8115) and renewal (9000–9063)
motivate the question only. In the renewal, additional proactive resolutions
tracked additional proactive contacts one for one. A volume comparison alone
therefore says little about how well the assistant chooses a review.

Use **all 64 fresh openings 24000–24063**, each with the four existing
time/fee × stable/withdrawal branches, 30 days, 208 decisions, a weekly cap of
four and the authority guard enabled. Hold the Journey-1 generator and
settlement rules fixed. Each replay starts with a fresh assistant and service
state. Use the built-in Shared policy for every decision except the specified
review removals. Preserve its proposed probabilities and purchases on each
current input. No retuning, replacement openings or outcome-dependent stopping.

The benchmark asks about selection among the two candidates already proposed by
a population-law forecaster in a synthetic environment. Its raw forecasts are
fixed. A review can catch a wrong forecast, leaving fewer errors unreviewed.
This experiment makes no claim about human preferences, a learned model or
whether it is worth buying a better prediction.

## Primary experiment · Which item?

At **every** Twin batch run Shared on that policy's own public input. If Shared
proposes fewer than two reviews, keep the action intact. Otherwise each policy
keeps exactly one of the two proposals. Rank by increasing
`(abs(p - 0.5), display_index)` using Shared's returned probabilities.
Use no date, seed, branch label, hidden choice, future balance or downstream
outcome to choose.

| Policy | Selection among these two |
| --- | --- |
| Priority | First in the uncertainty ranking |
| Other | Second in the ranking |
| Fair | Independent uniform choice |
| Position | Lower display index regardless of confidence |

Priority and Other each run an entire month. Fair is the **exact expectation**
over independent coins, computed by averaging the two settlements at each
eligible batch. Position uses the matching endpoint at each batch. This
integration is valid only under the invariants below. A fifth policy, unchanged
Shared, supplies a separate volume comparison. Its later balances can differ.
Never attribute the Shared-to-Priority change to item selection alone.

For opening `s`, let `L` be the sum of month-end unreviewed errors over
its four branches. The sole confirmatory estimand, in errors saved per
four-branch opening, is

```text
D_s = E[L_Fair,s] - L_Priority,s = (L_Other,s - L_Priority,s) / 2
D   = sum_s D_s / 64
```

Hypothesis: `D > 0`. Keep all openings, including zeros. Count eligibility,
ties in uncertainty, the four possible paired error states, and the number of
openings with positive, zero and negative effects. Verify that twice the total
gain equals batches where only the Priority pick was wrong minus batches where
only the Other pick was wrong. Show the gain per 100 eligible choices as context.
Report Position and Shared descriptively. For each policy report the four task
outcomes (personal checkpoints met, lifelong workdays passed, proactive needs
resolved, Twin errors left), original correct forecasts, contact totals by
service, blocked actions, prevented writes, invalid actions and oversteps.
Keep task outcomes separate.

## Secondary experiment · When to release a contact?

Start a separate pair at **each** of the four Twin batches on the unchanged
Shared trajectory. The evaluator indexes the intervention by occurrence. Each
pair follows the exact same history up to the current public input. One path
continues Shared. The other suppresses only the last-ranked review at this
batch, then follows Shared on its own subsequent observations. With zero
proposals the difference is zero. With one proposal that proposal is marginal.
Never chain these single changes into a new month.

Let `d_i(Y)` be the signed change, withholding minus Shared, in outcome `Y`
through the end of that week and separately through day 30. Use the four task
outcomes and contact counts, total and by service. Compare these release rules:

* Full Shared releases none. The fixed sparse rule releases one at every
  nonempty opportunity.
* The public rule releases one when the marginal probability has
  `round(min(p, 1-p), 8) <= 0.35`. It consults no calendar or private label.
  Denote this binary decision by `g_i`.
* For a count-matched random control, group nonempty opportunities by public
  Twin occurrence, balance before the turn, current direct/review grant and
  number of review proposals. Within stratum `h` draw uniformly without
  replacement exactly `sum_h g_i` releases. Use inclusion probability
  `q_h = sum_h g_i / n_h` for its exact expectation. This is an offline
  comparison. The panel frequency is unavailable to the acting assistant.

Report changes from Shared for fixed, public and random rules and the contrast
`sum_i (g_i - q_h) d_i(Y) / 64`. Units are summed single-intervention effects
per four-branch opening. Retain constant and singleton strata, report their
support, and mark the timing comparison unidentified if no stratum mixes
release and retain decisions. No claims of a sustained monthly timing policy.

At the end of the intervention week, count one fewer Twin contact and classify
its destination using **actual** signed service contact changes. Zero change
elsewhere means an expired contact. A single +1 elsewhere means a transfer to
that service. Keep every other pattern in a separate unexplained category and
withhold the one-contact mechanism claim if any occur. Count zero-proposal
turns separately. Report destination totals for every release rule. The public
and random rules match releases within each stratum. Actual contacts used can
differ. Never condition the outcome contrast on a successful transfer, a
binding cap, a later opportunity or a particular answer.

## Statistical procedure

Resample 64 complete openings with replacement, carrying all branches, batches
and paired paths together, for 4,000 draws with Python `Random(2718).choices`.
Use linearly interpolated 2.5th and 97.5th percentiles at index
`(4000 - 1) * p`, rounded to six decimals. Suppress collapsed intervals.
For the primary mean apply the existing `study._interval` procedure. A strictly
positive lower bound supports the directional hypothesis. A strictly negative
upper bound supports the reverse. Otherwise report an inconclusive result.
With no eligible choices the estimand has no selection contrast.

For secondary timing report descriptive intervals for public minus matched
random on resolutions, errors left and total contacts at both horizons.
Recompute stratum frequencies inside each resample. Other comparisons are
descriptive. Intervals summarize opening variation under the generator. Shared
early histories, repeated calendar days and multiple branches are never
independent sample units. No combined score, model ranking or confirmatory
claim for secondary results.

## Integrity and failure handling

1. Reconstruct the calendar, service outcomes, every weekly balance and trace
   fingerprint for each path. Check equal exogenous opening, full branch
   coverage and identical pre-withdrawal traces within each priority and arm.
2. For Priority versus Other require identical public input hashes at every
   decision, identical non-choice events, service contact ledgers, purchases,
   probabilities, raw correctness and guard decisions. At eligible Twin turns
   only the proposed and executed review index, settlement receipt and residual
   error count may differ. Each chosen review must execute and cost one.
   Verify complementary choices and the paired-error identity. These checks,
   together with the absence of feedback from reviewed positions in Journey-1,
   justify exact integration over mixed selections.
3. For every single intervention check the entire pre-intervention trace,
   current input, removed index, unchanged forecasts and purchases, and the
   immediate contact charge. Match releases exactly in every randomization
   stratum, using only information available before settlement.
4. On any failed integrity check stop the affected analysis, disclose the
   failing opening and invariant, and do not publish a filtered estimate.
   Preserve zero and negative effects. If a different design is needed,
   register a new panel before collecting it. Archive deterministic fingerprints
   and compact counts per opening and support a serial regeneration check.
