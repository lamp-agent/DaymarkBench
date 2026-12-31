# A month of delegated bookings

[中文](README.zh-CN.md) · [Protocol](../delegation/README.md) · [Independent replay](../crosscheck/README.md) · [Path index](catalog/paths.tsv) · [Manifest](catalog/manifest.json)

Suppose a flower pickup meets the first two deadlines. Can the assistant still keep it on track after the user withdraws permission to rebook? On the same opening, compare `pickup/50000/0000` with `pickup/50000/0010`. With the built-in `patient` policy, the first meets all four deadlines. The second misses days 21 and 30.

## Reproduce a month

Run from a source checkout with Python 3.10 or newer. All commands use the standard library and work offline. Choose fresh paths for new files and directories.

```console
python -m benchmarks.coverage --smoke
python -m benchmarks.coverage --export pickup 50000 --out runs/month.json
python -m daymark.delegation verify runs/month.json
python -m daymark.delegation trace runs/month.json 2 --out runs/day-by-day.json
python -m benchmarks.crosscheck runs/month.json --index 2 --trace runs/day-by-day.json
```

Export reconstructs one opening, checks its rows against the index and saves all 16 action tapes. The four bits in the path ID are the baseline priority, lasting request, withdrawal of direct authority and silent supplier cancellation, in that order. Read the bits as binary to find the zero-based tape index. The separate four-digit column records success on days 7, 14, 21 and 30. A safe month requires four successes and no invalid or unauthorized actions.

## Check the catalog

```console
python -m benchmarks.coverage --verify
python -m benchmarks.coverage --build runs/new-catalog
python -m benchmarks.coverage --verify runs/new-catalog
```

The catalog freezes `delegation-1`, seeds 50000–50431 inclusive and one policy setting. The assistant has no history, can contact the user once per month and may receive corrections. No additional views, budgets or reruns enter the path count.

| World | Openings | 30-day paths | Safe months | Deadlines met | Contacts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Flower pickup | 432 | 6,912 | 5,312 | 24,986 / 27,648 | 5,559 |
| Rehearsal studio | 432 | 6,912 | 5,206 | 24,802 / 27,648 | 5,823 |
| Total | 864 | 13,824 | 10,518 | 49,788 / 55,296 | 11,382 |

Each of 108 shards covers eight consecutive seeds in one world. The manifest records the SHA-256 of each shard’s raw TSV rows and of the ordered list of run hashes, plus the hash of the entire LF-terminated index.

**Smoke mode** reads all 13,824 rows and replays the first shard per world, 256 paths in total. It checks row order, field formats, index hashes and the one-contact limit. It recounts openings, paths, scheduled decisions, deadlines met, final-day successes, safe months and contacts for each shard. It also matches the two profiles under each treatment and counts how often both pass. These subtotals must agree with the manifest for each shard, each world and the full index. A safe month must meet all four deadlines.

**Full verification** runs all 221,184 decisions, one opening at a time. The primary simulator and a separately implemented ledger must agree on each month. Use this mode to verify the actual actions, permissions, visible histories, trace and run hashes, and distinct sequence counts across the whole catalog. Outside the replayed sample, smoke mode can check only consistency with the index and bounds on fields that depend on the full trajectories.

## What differs between paths?

- **13,824 observation sequences** differ under this policy. All 16 branches of an opening share their first observation and can share many subsequent decisions.
- **10,368 target and permission sequences** remain after grouping by world, all acceptable offers at each deadline and permission updates across all 16 steps. Offers include their local IDs and attributes. When the new request already matches the usual preference, changing its duration changes the message but leaves the target unchanged.
- **10,358 sequences** remain when the comparison drops offer IDs and retains all other offer attributes, including ties. Both counts ignore seed, display order and branch ID. Each shard counts only the combinations it introduces in catalog order.

For uncertainty estimates, stratify by world and resample entire openings with their 16 paired branches intact. The path IDs index synthetic assignments. Different prices, travel times and offer sets can still exercise the same decision rule. This public control run supports reproducibility checks. It cannot establish performance on unseen domains or time saved for real users.

## Other studies

The manifest reads these units from the linked archives and keeps them separate. It checks for seed overlap with the listed Delegation studies. This command does not rerun those studies.

| Archive | Unit reported separately |
| --- | --- |
| [Live](../design-audit.json) | 1,200 designed 90-day timelines |
| [Delegation](../delegation/results.json), [Reliability](../reliability/results.json), [Crosscheck](../crosscheck/results.json) | 1,184 monthly assignments after merging repeated world and seed pairs |
| [Lifelong](../lifelong/results.json) | 64 full years, excluding shorter prefixes |
| [Forks](../forks/qwen-study.json) | 480 decisions per view |
| [Watch](../watch-study.json) | 200 single days per layout |
| [Proactive](../proactive/results.json) | 256 single days per signal condition |
| [Twin](../twin/results.json) | 32 offer openings |
| [Holdout](../holdout/results.json) | 160 three-step chains per view |
