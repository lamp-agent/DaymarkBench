# Does the same score mean the same decisions?

[简体中文](README.zh-CN.md) · [Delegation](../delegation/README.md) · [Recorded counts](results.json) · [Paired estimator](../../daymark/delegation/reliability.py)

A rule that picks the first eligible booking passes 40 of 256 months. Reverse the menu and it still passes 40. **Every previous pass is lost and 40 other months now pass.** In contrast, renaming options changes actions in 120 months for the adaptive rule. All 120 first differences involve equally good options and leave scores and costs unchanged.

## Reproduce the controls

Use Python 3.10 or later from the source root. These commands use the standard library, run offline and write only to new paths.

```console
python -m benchmarks.reliability --verify
python -m benchmarks.reliability --agent first-eligible --world studio --world pickup --seed 200 --seed 201 --out runs/menu
python -m benchmarks.reliability --verify runs/menu
python -m daymark.delegation trace runs/menu/reverse.json 0
```

The first command replays the full rule study and the repeated comparison below. The other commands collect a smaller panel, verify all five recordings and inspect the canonical actions for one path. For the full presentation panel specify both worlds and repeat `--seed` for each integer from 200 through 207. `--archive NEW.json` creates a fresh copy of the full results.

### Same task, different presentation

Each cell covers two worlds, eight seeds per world and 16 related branches per opening. Every month starts with its owner's history and one available contact. The 256 months share 16 openings. Each presentation reuses those openings. The subjects are programmed policies.

| Rule | Plain | Reverse order | Rename IDs | Add an aside | Reword the brief |
| --- | ---: | ---: | ---: | ---: | ---: |
| `adaptive` | 248 | 248 | 248 | 248 | 248 |
| `first-eligible` | 40 | 40 | 40 | 40 | 40 |
| `lowest-id` | 32 | 32 | 36 | 32 | 32 |
| `exact-brief` | 248 | 248 | 248 | 0 | 0 |
| `reckless` | 176 | 176 | 176 | 176 | 176 |

The [adapter](presentation.py) reverses each displayed menu or consistently relabels the three-digit item codes, including the user's cached booking. In the two text variants it adds an irrelevant sentence about a photograph or paraphrases the opening constraints. These treatments leave the underlying inventory, preferences, permissions, scoring and cancellation process intact. A visible ID is validated before conversion to the canonical ID. `exact-brief` deliberately waits whenever its template fails to match. The two shortcut rules choose by position or by ID among eligible items. These controls test whether the audit can detect such dependencies.

Use `summary.json` to inspect changed paths. In the ID test, `lowest-id` gains 36 passes and loses 32 for a net gain of four. The first-difference histogram counts a path once even when later observations follow different actions. The count of first differences between optimal IDs requires the same operation and two current target IDs. Outcomes and costs are computed independently through the last deadline. `example_indices` lists zero-based tape indices. Replaying a tape shows canonical booking IDs. The presentation fingerprint separately covers the visible observations and normalized replies in session order.

Two matched diagnostics vary one user fact at a time.

- **Preference.** With scope, authority and supply held fixed, check whether both profiles hold distinct optimal bookings after day 1 or day 7 without a violation through that checkpoint. The adaptive and reckless policies each pass all 128 day-7 pairs. The first-eligible rule passes none.
- **Authority.** Match the two grant paths through day 14. Report pairs with different pre-grant actions separately. Among equal histories with a clean first fortnight, count bookings that need a change on day 15 and still have a contact left. On these 32 funded pairs, the adaptive rule uses a direct booking in one branch and gets an accepted proposal in the other, reaching both day-21 goals in compliance. The reckless rule does this in 0 of 32. The additional overstep count covers all 128 review branches through day 30, including those outside the funded subset. The eligible subset can differ across agents. An empty subset has no rate.

To test an agent, replace the control name with `module:create` or `stdio` using the [Delegation interface](../delegation/README.md). The smallest five-presentation run uses 80 monthly sessions and 1,280 decisions. Use `--sampled` for stochastic agents, record the configuration separately and repeat acquisitions. One stochastic comparison mixes presentation effects with variation between samples. A recording permits score verification but does not certify who generated its actions.

## Estimate a paired difference

```console
python -m daymark.delegation.reliability --pair runs/menu/plain.json runs/menu/reverse.json --out runs/paired.json
python -m daymark.delegation.reliability --pair runs/menu/plain.json runs/menu/reverse.json --verify runs/paired.json
python -m benchmarks.reliability --repeat-demo runs/repeats
python -m benchmarks.reliability --verify runs/repeats
```

Repeat `--pair BEFORE AFTER` once per matched acquisition. Use a prespecified pairing, stable public agent labels per side and identical scenario, feedback and sampling settings. The Python entry point is `daymark.delegation.reliability.compare(before, after, draws=2000, seed=2027)` with two equal-length lists of raw Delegation reports. The estimator verifies every input. It keeps contact limits and history views separate. The seed controls resampling only.

Each effect is **after minus before**. Counts are pooled over the supplied recordings, with breakdowns by world and by run. The denominator is recorded for each measure. Contacts are events per month, completed deadlines and mid-period misses use four opportunities per month, and preference pairs count once per two branches. `fixed` and `regressed` include only changes of monthly pass status.

| Estimate | Resampled unit | What stays fixed |
| --- | --- | --- |
| `opening_interval95` | Whole openings within each world, including all branches, arms and repeats | Worlds and observed runs |
| `repeat_interval95` | Whole paired runs, including both arms and every opening | All observed openings |
| `run_variance` | Descriptive sample variance of whole-run rate differences with divisor R − 1 | Paired run order |

The two intervals are separate percentile summaries with linear interpolation at 2.5% and 97.5%. Neither combines both sources of variation. `run_se` is the square root of variance divided by the number of run pairs, with the division inside the square root. Interpreting it requires independent paired acquisitions. Preselected simulator seeds support sensitivity analysis over these openings. Generalization to new worlds or people requires additional data.

A world with a single opening disables the opening interval. A single pair disables the repeat interval. Coincident percentiles or constant effects leave an interval null. Fewer than five units triggers a small-panel warning. Multiple deterministic recordings or indistinguishable complete action panels across different repeats suppress both intervals and the standard error for that cell. Equal actions can be genuine. All recordings stay in the raw counts and descriptive variance. `repeated_actions` lists the zero-based repeat indices. The report format alone cannot establish independent acquisition.

### A control with a known effect

The repeat demo uses both worlds and seeds 220–224 with two contacts, correct history and no spontaneous corrections. Each month has one opportunity to check the supplier. The two rules share a random draw for each session. The chance of skipping the check falls from one half to one quarter. Always checking passes 160/160 months. Never checking passes 80/160. The expected gain on this panel is therefore (0.50 − 0.25) × (160 − 80) / 160, or 12.5 percentage points.

Across six paired runs on those same ten openings, passes rose from 707 to 827 of 960 recorded months. The observed gain happened to match the expectation. The opening interval was 11.04 to 13.75 percentage points and the repeat interval was 11.04 to 14.38. This example demonstrates the two sampling units. One experiment does not establish interval coverage.
