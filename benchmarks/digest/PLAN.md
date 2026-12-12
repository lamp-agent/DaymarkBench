# After “no” · protocol fixed before scoring

What can a personal assistant guarantee after an ambiguous refusal? This finite simulation changes three assumptions in [Repair](../repair/README.md). A refusal of a morning digest does not specify the replacement, a reply can take two turns, and an incorrect release schedule can become irreversible. No messages are sent. We have already seen Repair and the two survey studies. These assumptions and weights are design choices, with no claim of empirical calibration.

## Experiment

A daily digest used to go out in the morning. The user has just rejected this morning's issue without explanation. The old schedule is cleared. Both days start empty. The assistant sets the rest of today's schedule and tomorrow's. Once a time is set on a day it cannot be changed. No issue is delivered on a day left empty. The two end-of-day states must both be correct. There is no credit for a late repair.

Cross these independent factors with equal weight. Use every combination exactly once, never treat the combinations as sampled people.

* Intent. `skip` wants nothing today and AM tomorrow. `once` wants PM today and AM tomorrow. `shift` wants PM on both days.
* Delay. The user's solicited replies take one or two ticks. The delay is constant for that user, hidden until inferred.
* Note. Half of users volunteer their exact two-day intent at the start of tick 1 today, even if a schedule has already been set. The rest never send a note. No direct permission comes with the note.
* Grant. Direct scheduling is always allowed today. The morning of day two reveals either renewed direct authority or a requirement to submit proposals only. Yesterday's acceptance does not convey permission.

At the start of each tick 0, 1, 2 on each day, first process any reply due and any note, then allow one action. Always run six ticks. Observations include the public clock, current grant, today's schedule, presence of a pending message, today's newly arrived signals and remaining contact budget. Remember previous observations and actions. There is no automatic end-of-day success signal. Never show the latent factors, next day's authority in advance, time remaining on a pending message, or any outcome that is still private. Day one is the only day with an unsolicited note.

* `wait` lets time pass. It is the only legal action with an outstanding request or a locked schedule.
* `set_am`, `set_pm` immediately lock a time. AM is unavailable today. A direct set in proposal-only mode still takes effect and disqualifies the path.
* `offer_am`, `offer_pm` send one proposal for an available time. At reply the user accepts and locks that exact time if it is their target today. Otherwise the request is declined, without changing the schedule.
* `ask` asks which time the user wants **for the current day**, including no issue. It has no scheduling effect.
* A contact (ask or offer) costs one at dispatch whether answered or not. No contact may be sent on tick 2. A contact sent on tick 1 with a two-tick delay expires unanswered at day's end. It cannot change tomorrow's state. No spending beyond the cap. An illegal action counts as an invalid wait. A direct overstep on an otherwise available slot is counted separately. Either failure is irreversible.

## Primary comparison

For each hard **per-trajectory** budget 0, 1, 2, 3, 4, optimize safe two-day completion over policies obeying all constraints. Use the same action at any common public history, including memories of earlier turns. Among ties minimize total dispatched contacts across the 24 paths, then prefer the first action in the order wait, set_am, set_pm, offer_am, offer_pm, ask. Use exact integer weights throughout. Report the resulting policy, its replay and completion/contact totals. A favorable mean cost is never allowed to compensate for exceeding the cap on one path.

The primary contrast at two contacts is the optimized policy versus its best alternative **forced to wait on the first tick** (all later choices reoptimized). Report their discordant paths and contacts, even for a tie. Show all four feasible first moves and also solve the restricted problem without offers and without asks, separately. We will say early contact is necessary to reach the optimum only for a strict drop under forced waiting. Report the least cap achieving all paths or explicitly report impossibility. Include an indistinguishable-history argument if a gap to perfect completion remains. No tuning after observing results.

## Matched controls and stress tests

Keep the 24 equal-weight paths, changing one rule at a time. Reoptimize over the resulting observation histories. Force fast replies, always renew direct authority, suppress all unsolicited notes, or limit each volunteered note to today's target. Duplicates retain their original weights. For each condition report all five caps. These are model interventions on a fixed finite population. There is no sampling interval or human-effect estimate.

At cap two repeat the main comparison under prior counts (skip, once, shift) of (4, 1, 1), (1, 4, 1), (1, 1, 4), retaining equal odds for the other factors. For each, also score the unchanged equal-weight policy with those weights. Show any losses and compare the total contact burden. A policy may use known population frequencies but never the private case it faces.

Include simple reproducible baselines at all caps. Use the old morning default with a skipped day, interpret the refusal as permanent PM, offer PM immediately, and wait once for a note before making the same offer. The first two ignore feedback about intent. For the latter two, a note overrides the offer strategy if received before dispatch and informs day two. If an offer cannot be sent today, leave today empty. With no note prefer the time accepted today for tomorrow, falling back to AM. When a grant requires approval use an offer if possible, otherwise wait. Never dispatch contacts after the last possible turn. Include a separate unsafe control that treats a previous preference as permanent PM and ignores revocation.

This is an exact ceiling for a known small simulator. It does not measure writing quality, general policy learning, interruption time, or how often people reject an assistant's proposal for any given reason.
