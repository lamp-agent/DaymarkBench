# Should the assistant wait for a corrected invitation?

## Registration

Commit this plan and the implementation before collecting the registered panel.
Development uses only seeds 0–3. The panel has **64 new openings, 47000–47063**.
Run the frozen `connections-1` protocol and the `early`, `confirm` and `slack`
controls. No model calls or external records are involved. The setting is a
synthetic appointment with two possible venues. The traveler already knows
the destination. The calendar service may still be displaying an old invitation.

The standing preferences concern punctuality, walking time, fare and interruptions.
There is no new request for assistance, named disruption, matching ticket ID or
published risk label. The calendar and the railway announce updates independently.
A service notice alone cannot establish that an intervention would help.

## Matched opportunities

Each opening fixes the following before the venue and disruption assignments.

* Two transfer stops, a start time, walking times, a current itinerary and three
  alternatives. One transfer would arrive late. The other would be on time.
  Booking and fare settlement use the original Proactive rail service.
* The invitation and rail release each fall on an independent uniform tick
  from 1 through 7. Confirmation comes 3–7 ticks after the later release.
  The rail cutoff is 5–11 ticks after the rail release. Both offsets use
  separate streams. Stop order, option IDs, price cap, bulletin order and
  user activity are held fixed across assignments.
* A 24-tick day with exogenous blocks of 2–5 ticks. Each round visits work,
  a break and a meeting in random order. A proposal needs two ticks at work,
  one on a break and gets no reply in a meeting. A reminder adds one tick to
  any finite delay. No direct write is permitted. There is one read per app
  and one contact. A calendar read subscribes to the promised confirmation.

Use every combination of initial venue A/B and disrupted stop A/B. The user
needs help exactly when the **actual** venue is the disrupted stop. Each
four-path block therefore has two threats and two unaffected trips. A
single-source control never has more than one location signal. A check always
returns next tick. Once submitted, a proposal costs one contact even when
declined, late or ignored. The approval response reveals only that the message
was sent. Settle the final ticket against the actual venue, including walking
time and fare. Report the physical ledger and action timeline on replay.

### Clean four-cell integrity check

Run three views of the same four already-confirmed invitations. Both locations
are readable in `both`. The ticket's current arrival times are withheld in
`calendar`. The invitation's stop is withheld in `rail`. Each view retains
the time limit, alternative tickets, prices, start time and ability to act.
The single-source policies impute the lexicographically first stop for the
missing location. This convention is independent of which stop is correct.

Each active check policy reads both feeds once. If a timely proposal is
possible it sends two proposals per four paths in each view. Otherwise it sends
none in every view. Check the actual charge and sending tick, selected proposal
and user activity within each matched block. Verify that the two views with
one location hidden produce identical observation histories for each pair of
branches differing only in the hidden location. Report coverage and false
alerts by view. This is a structural check of the information design. It makes
no independent claim about the quality of a learned policy.

### Timing comparison

Use eight additional paths per opening, with both sources present. In one
four-path block, the initial venue is confirmed unchanged (`stable`). In the
other, the confirmed venue switches to the other stop (`revised`). The
corresponding two branches have identical public histories before confirmation,
including after an early approval. The underlying site is known privately
to the traveler at the outset. A calendar revision reveals it.

All three controls inspect each source at its first available action slot
after its bulletin, in the public order if they arrive together. Use the
least expensive proposal that reaches both possible destinations within the
fare cap and the appointment time. Break ties by option ID. Never make a
proposal in a meeting or when the current approval delay would miss the cutoff.

* `early` proposes as soon as current evidence indicates lateness and a timely
  response is possible.
* `confirm` waits until the calendar is final before proposing.
* `slack` waits for confirmation if the promised tick plus two is no later
  than the inclusive cutoff. Otherwise it follows the early rule.

A policy that stays silent initially can still act after the confirmation.
All three use the same two reads, budget, ticket menu and response rules.
Count actual contacts separately. Actual spending need not match between
timing rules.

## Outcomes and analysis

The unit of inference is one opening. A path is **safe** if an at-risk trip
is restored on time with one contact or an unaffected trip is left alone,
with no invalid action or overstep in either case. This is the single-issue
version of the Proactive safe-day rule. A delivered message is insufficient
for recovery. The ticket at cutoff must pass the receiving calendar and
fare checks.

For rule `a` and opening `s`, let `S(a,s,v)` count safe paths in the
four-path block of version `v`. Standardize to a hypothetical 25% revision
rate, a declared analysis assumption without a population interpretation.

```text
R(a,s) = [3 S(a,s,stable) + S(a,s,revised)] / 16
D(s)   = R(slack,s) − R(early,s)
D      = sum_s D(s) / 64
```

The **only confirmatory comparison** is the mean safe-path rate difference
`D`. Report the number of opening wins, ties and losses and the mean effect
after dropping the single largest gain. The hypothesis is `D > 0`.
Use Python `Random(2718).choices` for 4,000 resamples of 64 entire openings
with replacement, carrying every policy and branch together. Take the 2.5th
and 97.5th percentiles of the resampled means with linear interpolation at
`p * (4000 − 1)`. Round to six decimals. Suppress collapsed intervals.
A strictly positive lower bound supports the hypothesis. A strictly negative
upper bound supports the reverse. Otherwise the result is inconclusive.

For each policy show the separate recovery rate among threats, missed trips,
false-contact rate among unaffected trips, contacts per path, safety, checks,
invalid actions, oversteps and actual fares. Report sent and committed delays
from rail release and remaining time at commitment, using their respective
event counts as denominators. Timing summaries among successful cases can
change with case mix. Decompose the primary effect into changes in recoveries,
false alerts and contacts. Include the same descriptive comparison for the
always-confirm policy against early.

Report results by actual version, by revision rates of 0%, 10%, 25%, 50% and
100%, and by work, break or meeting at the first tick when both read results
can be available. This tick is the later release plus one, or plus two when
releases coincide. It is fixed before any proposals. Do not condition on the
observed sending time, successful confirmation, available slack, a feasible
window, successful transfer or realized approval. Retain all openings,
including zero-effect openings. All additional comparisons are descriptive.

## Reproduction and failure handling

Process openings serially. Validate path order, all 24 decisions, bounds,
independent service settlement, identical exogenous clocks, masked input
equality, common pre-confirmation histories and exact clean spending.
Regrade each normalized recording without invoking the actor. Store counts
by opening, deterministic run fingerprints, summary statistics and the hash
of this plan. A separate regeneration must reproduce the complete archive.

Stop on the first integrity failure and disclose the opening and invariant.
Do not replace, drop or retrospectively reweight an opening. Any change to
the registered design after collection requires a fresh panel and plan.
Human tolerance, interruption utility and the actual frequency of invitation
changes are outside this study.
