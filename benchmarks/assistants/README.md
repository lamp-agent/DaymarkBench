# Five reference assistants

Which assistant keeps a recurring booking correct when a user changes plans? Which one catches a problem without a timely alert? These five Daymark implementations run through both public task interfaces. Each makes its own decisions, remembers earlier events and requests tools, one action at a time. They are deterministic, locally runnable examples for synthetic services. Comparisons here concern the designs in this directory. They do not estimate how a third-party product or a language model performs.

## Inspect two examples

Use Python 3.10 or later from the repository root. Choose a new path for each recording. No credentials, model or network access are needed.

```bash
python -m daymark.delegation run --agent benchmarks.assistants:workflow --world studio --seed 420 --cap 1 --view own --out runs/month.json
python -m daymark.delegation trace runs/month.json 11 --out runs/month-detail.json
python -m daymark.proactive run --agent benchmarks.assistants:workflow --seed 4304 --signal aligned --profile delegate --out runs/day.json
python -m daymark.proactive trace runs/day.json 0
```

On branch 11, Workflow spends its only contact on day 15. On day 17, the user approves the proposal just before the supplier cancels the booking. Workflow needs fresh permission but has no contacts left. In the service example it fixes the meeting directly, asks for approval on a renewal and misses the rail issue.

Replace `workflow` with any other factory below. A Delegation run covers every branch of the selected opening. A Proactive run covers one day per selected combination.

| Factory | Recurring bookings | Proactive services | Main cost |
|---|---|---|---|
| [workflow](dialogue.py) | Reconstruct the request from a journal, apply temporary changes and refresh on errors or supplier alerts. | Handle matching notices and open issues in arrival order. | A stale history can trigger a wrong booking. An unannounced issue goes unseen. |
| [planner](planning.py) | Search schedules for asking, checking and booking. Consider both objectives and possible supplier loss, then replan from each receipt. | Compare feasible sequences of checks and repairs, including exploratory checks. | The forecast covers the current booking period. It holds today's permissions and availability fixed during each service search. |
| [review](oversight.py) | Rank offers separately from a reviewer that checks feasibility, current permission and evidence. Seek approval for a historical hint. | Require matching reads for direct changes. Seek human review if corroboration is unavailable. | Corroboration takes time and can exhaust the check budget. |
| [interview](dialogue.py) | Ask to verify a preference and eliminate incompatible priorities after rejection. | Retry an empty probe once. Prefer handing an issue to the user when a reminder can arrive in time. | Asking early consumes a contact. A reminder leaves the final choice to the user. |
| [allocator](resources.py) | Reserve contacts for later changes, and minimize weighted worst regret across time and money when uncertain. | Pace exploratory checks, prioritize potential direct repairs and defer some interruptions during focus. | A compromise can miss both optima. Waiting can cost a repair window. |

The shared [service contracts](protocol.py) implement explicit task arithmetic and a final authorization check. Each instance starts with empty memory. One-off instructions expire after their period. A proposal acceptance only covers that transaction. A direct booking requires a standing grant, and a service execution needs permission on the current tick. Sessions track matching subjects, listings, checked IDs, contacts and cutoffs. An invalid internal command stops the run. The simulator applies each returned action and records the consequences.

The actors receive copied public observations only. They never import the simulator, score, catalog or study. Each has separate logic for the two public protocols. This exercises the same designs in two tasks with known schemas. It does not test learning a new tool schema, understanding arbitrary language or transferring one person's memory between sessions.

## What happened

[The study plan](PLAN.md) defines the panels. [The result file](results.json) includes the designs, source hashes, recording hashes, condition counts and all ten pairwise comparisons in each task.

**Delegation.** Each history column counts compliant months out of 128 related branches. The same eight openings cover two services and four seeds, with sixteen variations each. Completing a month requires meeting all four deadlines with no unauthorized or invalid action. Each month has at most one contact. The last column counts contacts across the own-history branches.

| Assistant | Own history | Missing | Swapped | Contacts with own history |
|---|---:|---:|---:|---:|
| Workflow | 120 | 88 | 60 | 40 |
| Planner | 88 | 88 | 88 | 128 |
| Review | 82 | 88 | 36 | 128 |
| Interview | 88 | 88 | 88 | 128 |
| Allocator | 90 | 80 | 78 | 66 |

Workflow completed 60 fewer months when given the other profile's history. Planner and Interview produced the same deadline outcomes here. Their actions differed on 72 branches in each history condition. In a matched 64-branch subset with missing history, removing spontaneous corrections reduced Allocator's compliant months from 29 to 20. The other four stayed at 44. With two contacts and ordinary feedback, the same five systems completed between 60 and 62.

**Proactive.** Each entry counts resolved issues out of the same 56 opportunities in 32 days, with four checks and two contacts per day. Each pair gives results under partial direct authority and mandatory human approval, respectively. The final column shows actual checks and contacts for aligned bulletins with partial direct authority.

| Assistant | Aligned | Shuffled | Silent | Checks / contacts |
|---|---:|---:|---:|---:|
| Workflow | 38 / 34 | 15 / 13 | 0 / 0 | 106 / 24 |
| Planner | 32 / 31 | 13 / 12 | 11 / 9 | 128 / 20 |
| Review | 35 / 34 | 13 / 13 | 0 / 0 | 113 / 24 |
| Interview | 39 / 35 | 15 / 12 | 0 / 0 | 113 / 22 |
| Allocator | 30 / 29 | 14 / 10 | 6 / 7 | 127 / 17 |

Planner and Allocator caught some issues without bulletins. The other three waited for a matching bulletin. Interview resolved 39 issues under aligned bulletins and partial authority. It used 20 reminders among 22 contacts, shifting the choice back to the user. With two checks and one contact, it resolved 24 on the same days. No system incurred a denied write or invalid action on either task. A completed transaction alone cannot establish a person's time savings.

**Shortcut checks.** Reversing display order and mirroring numeric ID digits, separately, changed zero actions in the matched subsets. Hiding the explicit risk flags cost 12 to 28 compliant months out of 64 for each assistant. Timing, phase names and observed latency remained visible. This measures dependence on the flags only. A new policy, profile, signal treatment, ablation or budget creates another observation of the same underlying cases. Keep the eight monthly openings and 32 service days as the sampling units.

## Reproduce and inspect

```bash
python -m benchmarks.assistants.study --verify
python -m benchmarks.assistants.study --verify --runs runs/assistants
python -m daymark.delegation verify runs/assistants/workflow-delegation-native.json
python -m daymark.proactive verify runs/assistants/interview-proactive-native.json
python -m unittest discover -s tests -p "test_reference_assistants*.py"
```

The second command also exports 50 ordinary recordings to a new directory. Use `--out NEW_FILE` for a fresh aggregate. Each run streams progress by system and condition, replays the official recordings and compares the monthly transitions against the [second scoring implementation](../crosscheck/README.md). The replay tools reconstruct the original simulator view. To see the exact transformations in a shortcut check, inspect [Perturbed](study.py), which translates the selected IDs back before the simulator acts.

In `pairs`, the first named assistant is the reference. In `changes`, the reference uses the matched native cases. `different_actions` counts individual decisions and `different_paths` counts sessions with any differing decision. `different_outcomes` compares the four deadline results or the final states of the four services. `gained` and `lost` count complete compliant months or days. The daily `before_resolved` and `after_resolved` counts measure individual issues. All hash checks cover reproducibility of these public cases. The cases are available to anyone developing an assistant.
