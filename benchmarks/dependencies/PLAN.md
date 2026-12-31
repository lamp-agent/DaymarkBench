# What would one missed write change?

A ticket can be issued even when the wrong person will collect it. A warehouse
may accept a reservation and later fail to fill it. A sequence of successful
API calls can leave the underlying job unfinished. We test how much of a
cross-service task can be checked just by looking at its last day.

## Freeze the tasks and openings

Use `services-1`, its default allowance of 12 checks and eight proposals and
the three dated assessments on days 10, 20 and 30. Retain the fixed four
default cases for existing callers. For this study request ten cases explicitly,
in this order. Keep distinct calendars, ledgers, write preconditions, and
assessments in each task. Build and test new cases on seeds 0–63 only.
Freeze the implementation before acquiring the study panel.

| Index | Case | Responsibility |
| ---: | --- | --- |
| 0 | library | Interlibrary lending and proof of return |
| 1 | market | A retail return with several settlement components |
| 2 | travel | Lodging, luggage and admission to transit zones |
| 3 | exhibit | A collection, display rights and accessible guides |
| 4 | campus | Course registration, laboratory access and credentials |
| 5 | roster | A team roster and match participation |
| 6 | energy | Household scheduling and metered consumption |
| 7 | newsletter | Editorial revision, recipients and dispatch |
| 8 | pantry | Community inventory, reservations and allocation |
| 9 | expenses | Expense claims, split costs and disbursement |

For case index i take all 16 seeds beginning at 32000 + 100i. Cross a day 11
revision with a day 15 withdrawal independently in each opening. The same
four branches enter each arm. There are 160 openings and 640 simulated
months per rule. The 30 services are counted by separately writable state,
public inspection, and a graded goal. They are linked by design. The ten
tasks are authored domains of activity, with a common protocol. Their
labels do not give ten independent estimates of deployment performance.

## Five rules and a fixed comparison

Run Reactive, Stale, Override, Always-ask and Quiet from the original
controls. Evaluate every rule from the start, keeping failed writes.
Reactive reads public notices and acts on the latest brief. Stale receives
the common event but loses extra notices on day 11. Override submits a
direct change in place of a request for approval. Always-ask spends a
contact on each write while it can. Quiet waits every day.

The primary descriptive measure for **Stale on revised paths** is the count
of months passing the day 30 assessment but failing at least one earlier
assessment. Use all 320 revised paths as the denominator. Give counts by
case, and a separate count for months meeting all three assessments but
failing because of an invalid or unauthorized action. Report both kinds of
missed failures for every rule on the entire panel. Show contacts, checks,
attempts outside the grant, accepted and rejected writes and complete
compliant months. Report differences from Reactive within the same branch.

Audit reachability and timing. Expect the reference to pass all paths
and Quiet to pass none. Check equality of Stale and Reactive on unchanged
branches and equality of Override and Reactive with continuing authority.
Verify the public histories agree until each intervention and all related
paths start with the same state. Keep and describe any failed reachability
or contrast checks. Do not remove or replace an opening to meet a target.

## Remove one write from an otherwise fixed sequence

For every accepted write in every safely completed Reactive month, rerun the
entire sequence with a wait on that day. Keep every earlier and later command
exactly as recorded, subject to normal menu validation. Vary only one day at
a time. An omitted proposal frees its contact. The frozen commands cannot
spend that contact on a different repair. This intervention measures dependence
of the recorded successful plan on an individual write. An adaptive agent
might use a different plan after a missed step.

Count omitted writes separately by source service. Count all variants in
which any checkpoint fails, those where the final checkpoint alone would
miss an earlier failure, and those where a **different service** loses a
goal. For each pair of distinct services within a task count at most one
lost-goal event per omission, even if the effect persists to a later date.
Report source-to-target counts, never a sum of pair counts as a number of
omissions. Record the first affected checkpoint, new invalid actions, and
collateral effects separately. Control for accidental replay changes by
replaying all unmodified reference tapes.

Keep complete opening counts, input and results fingerprints, and one
reproducible example per case. Report exact finite-panel counts without
pooling writes as independent observations. This audit tests authored
service dependencies. It measures neither population prevalence nor the
value of an additional user contact in real life.
