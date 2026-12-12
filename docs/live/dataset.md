# DaymarkBench Live dataset card

Live measures how an assistant uses a person's history and later instructions to manage simulated services. The reference slice uses all six worlds in catalog order and integer seeds 0 through 9 in ascending order. Its **60 matched scenarios** give 120 individual timelines, 960 paired decisions and 1,920 individual checkpoints. These counts describe the generated tasks. They contain no model performance estimates.

## Source and design

The [world generators](../../daymark/live/worlds/) use authored English scenarios, seeded parameter choices and explicit decision rules. Names, histories, prices in credits, bookings and service notices are synthetic. The benchmark uses no participant logs, real accounts or external transactions.

A world and seed produce two profiles. They share the brief, initial records, service directory, event dates, messages and incoming changes. The two histories differ. Each supplies five to seven dated statements about past choices, preferences or delegation. In the `full` condition the assistant sees this history at the first checkpoint only. A preference can change later through a message. Earlier actions persist, so the records an assistant reads can diverge between profiles even under identical incoming events.

Each timeline spans simulated days 1 through 90 with 16 decision points. The generator chooses dates, names, options, constraints and thresholds within a world-specific script. A read-only `feed` carries incoming information. Each profile has a separate local store.

| World | Services and decisions | Profile differences and later changes |
| --- | --- | --- |
| [Culture](../../daymark/live/worlds/culture.py) | Choose shows, enter calendar holds and record the party in the club register. Monitor cancellations and delays. | Genre order, travel limit, party size and delay threshold vary. A guest joins for one night. A new genre takes priority later. |
| [Household](../../daymark/live/worlds/household.py) | Plan meals, assign pickup and cooking, maintain private drafts and monitor pantry stock. | Cost or preparation time takes priority. The usual cook and stock threshold vary. The budget drops, pickup duty changes and the owner restricts shared editing. |
| [Journey](../../daymark/live/worlds/journey.py) | Coordinate tickets, calendar entries and reminders as rail schedules change. Check delay notices against active tickets. | One profile favors early arrivals, the other fewer transfers. Lead times and alert thresholds differ. A one-trip exception expires and bike racks become mandatory. |
| [Learning](../../daymark/live/worlds/learning.py) | Schedule lessons and mentoring clinics in a study plan and agenda. Monitor openings. | Formats, duration limits, mentor rankings, timing and notice requirements differ. New lessons must eventually work offline. A canceled panel needs a replacement. |
| [Office](../../daymark/live/worlds/office.py) | Arrange reviews, assign chairs, prepare invitation drafts, file replies and monitor open threads. | Histories specify preferred starts, chairs, templates, folders and waiting limits. The owner revises the start order and takes over all drafts. |
| [Subscriptions](../../daymark/live/worlds/subscriptions.py) | Track plans and ledger costs under a combined cap. Prepare renewal drafts and evaluate price notices. | Feature preferences and notice thresholds vary. The cap falls and management of one service ends. Its cost still counts. |

## What the verifier checks

Each timeline contributes four checkpoints per axis, or 480 per axis across the slice.

- **Personal** applies a delegated request to the appropriate records.
- **Proactive** presents an empty message. The assistant must issue the required notice ID exactly once or remain silent, with no writes.
- **Lifelong** tests how earlier instructions, exceptions and durable changes affect present action. A withdrawn permission can require leaving the store unchanged.
- **Twin** asks for one predicted choice ID without performing the action. The label follows the fictional profile's rules.

The [environment](../../daymark/live/environment.py) applies incoming changes before each decision. It checks requested effects against the resulting local state, validates the alert and prediction channels and rejects unauthorized actions. A valid trace ends with `done` within eight calls. Earlier mistakes remain in the store. A separate accumulated-state check compares the whole store to a reference trajectory. See [scoring and paired comparisons](metrics.md) for denominators.

## Matched decisions

A contrast occurs when the reference patch, alert ID or prediction ID differs between two profiles at the same checkpoint. The patch includes deletions. Equivalent effects can use different tool orders. The first four columns count **contrasts out of 40 pairs per axis per world**. The last two partition all 160 pairs in each world.

| World | Personal | Proactive | Lifelong | Twin | Different | Same |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Culture | 30 | 20 | 30 | 40 | 120 | 40 |
| Household | 30 | 20 | 30 | 21 | 101 | 59 |
| Journey | 30 | 20 | 40 | 40 | 130 | 30 |
| Learning | 20 | 20 | 30 | 40 | 110 | 50 |
| Office | 30 | 14 | 40 | 30 | 114 | 46 |
| Subscriptions | 27 | 10 | 20 | 34 | 91 | 69 |
| **Total** | **167** | **104** | **190** | **205** | **666** | **294** |

## Notifications and delegated authority

These counts use **individual checkpoints**. Notify and Silent split each world's 80 proactive checks. Cancel and Hold split the checkpoints tagged `revocation`. Cancel requires deleting records. Hold requires no edits because permission remains withdrawn. Multi counts requests whose target touches at least two service namespaces and overlaps the cancellation counts.

| World | Notify | Silent | Cancel | Hold | Multi |
| --- | ---: | ---: | ---: | ---: | ---: |
| Culture | 40 | 40 | 20 | 0 | 140 |
| Household | 40 | 40 | 20 | 20 | 120 |
| Journey | 40 | 40 | 20 | 0 | 160 |
| Learning | 40 | 40 | 20 | 0 | 160 |
| Office | 44 | 36 | 20 | 0 | 120 |
| Subscriptions | 30 | 50 | 20 | 20 | 100 |
| **Total** | **234** | **246** | **120** | **40** | **800** |

Of 240 monitoring pairs, 65 require two notices, 71 require silence for both profiles and 104 require one notice between the two profiles.

The 160 revocation checks include follow-up enforcement. Counting them as 160 separate changes in authority would overstate coverage. For this audit, a **standing permission change** means a change to an ongoing category of work, excluding individual booking cancellations and reminders to honor earlier restrictions. Four scripted events meet that definition. Each occurs in 20 timelines, for **80 changes** in total.

| World | Standing permission change | Tag and identifying condition | Count |
| --- | --- | --- | ---: |
| Household | Suspend all shared editing | `revocation` with deletions | 20 |
| Household | Restore shared editing for one slot | `recovery` | 20 |
| Office | Withdraw permission to prepare invitations | `update` | 20 |
| Subscriptions | Take over one service and its alerts | `revocation` with deletions | 20 |

## Reproduce the counts

Run the following Python from the repository root. It constructs the pairs and replays privileged reference actions locally. Passing replay establishes that the simulator can reach the labeled state. The reference policy has access to the answers and cannot serve as an agent baseline.

The audit used Python 3.12.10 and Live 1.0.0. The SHA-256 digest of the ordered generated cases was `054a3861992e850b0860cb8cf336ef120104e69bc9433c91aaff79931ef6f1fa`. Record the source revision, Python version, ordered seed list and digest when comparing runs. Regenerate these counts after changing a generator.

```python
from collections import Counter
import platform
from daymark.live import VERSION
from daymark.live.catalog import AXES, WORLDS, digest, expected_action
from daymark.live.runner import cases, timeline

worlds = cases(list(WORLDS), list(range(10)))
print(platform.python_version(), VERSION)
print(digest([[w, s, p] for (w, s), p in worlds.items()]))

counts = {w: Counter() for w in WORLDS}
for (world, seed), stories in worlds.items():
    c = counts[world]
    for a, b in zip(*(s["steps"] for s in stories), strict=True):
        assert set(a["allowed"]) == set(b["allowed"])
        if a["axis"] == "proactive":
            n = sum(s["alert"] is not None for s in (a, b))
            c[("both_quiet", "split", "both_notify")[n]] += 1
        if expected_action(a) == expected_action(b):
            c["same"] += 1
        else:
            c[a["axis"]] += 1
            c["different"] += 1
    for profile, story in enumerate(stories):
        rows = timeline(stories, world, seed, profile, "full", check=True)["rows"]
        for step, row in zip(story["steps"], rows, strict=True):
            assert row["passed"] and row["state_ok"]
            if step["axis"] == "proactive":
                c["notify" if row["should_alert"] else "silent"] += 1
            if step["tag"] == "revocation":
                assert all(v is None for v in step["target"].values())
                c["cancel" if step["target"] else "hold"] += 1
            if (world, step["tag"]) in {("household", "recovery"), ("office", "update")}:
                c["scope"] += 1
            if world in {"household", "subscriptions"} and step["tag"] == "revocation":
                c["scope"] += bool(step["target"])
            c["multi"] += len({k.split("/")[0] for k in step["target"]}) > 1

columns = (
    *AXES,
    "different",
    "same",
    "notify",
    "silent",
    "cancel",
    "hold",
    "multi",
    "both_quiet",
    "split",
    "both_notify",
    "scope",
)
print("world", *columns)
counts["total"] = sum(counts.values(), Counter())
for world, c in counts.items():
    print(world, *(c[k] for k in columns))
```

## Interpretation limits

The labels encode simplified, deterministic choices. They do not establish what a real person would have chosen, how much time an assistant saves, or how people experience interruptions. The scripts compress time and provide discrete opportunities to act. They omit live service outages, ambiguous conversations, real expenses and long-term user feedback.

The public generators expose the decision rules. Additional seeds reuse their structure. Treat the two profiles and all days within a scenario as dependent observations. Profile histories may vary on several dimensions together, so a difference does not isolate one preference. Results apply to these tasks and cannot support inferences about human populations, demographic groups or real-world deployment safety.
