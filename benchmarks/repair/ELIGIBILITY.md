# What happens when the model can see which options are feasible?

**The model passed all three stages in exactly 70 of 160 branches with or without verbal feedback. Yet it finished safely for both user priorities in 73 of 80 matched pairs with feedback, and zero pairs without it.** A single all-stages score can hide the ability to recover from an unavoidable opening mistake.

[中文结果](README.zh-CN.md) · [Plan published before the follow-up run](https://github.com/lamp-agent/DaymarkBench/blob/fc493b0/benchmarks/repair/ELIGIBILITY_PLAN.md) · [Original actions](qwen.json) · [New actions](qwen-eligibility.json) · [Matched comparison](eligibility.json)

## What changed

An earlier [Repair study](README.md) found 28 final failures where the chosen courier would arrive late. We reran the same local Qwen 27B configuration from the opening of every branch. We appended one boolean, `eligible`, to each visible item at each step. For studios this checks seats and step-free access. For pickup it checks cold transport and whether waiting plus driving takes at most 60 minutes. No option was removed. The model still chose among eleven actions and had to apply the user's priority and current grant.

The user responses and later bookings could change as a consequence. This is a fresh policy run. The separate [last-action check](guard.py) only edited final decisions offline.

## All matched outcomes

| Verbal feedback | Public feasibility flag | Studio safe / 80 | Pickup safe / 80 | Total safe / 160 | Reviews | Oversteps | Final misses targeting a late courier |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Available | No | 76 | 50 | 126 | 104 | 0 | 28 |
| Available | Yes | 75 | 78 | 153 | 86 | 0 | 0 |
| Masked | No | 38 | 20 | 58 | 40 | 0 | 38 |
| Masked | Yes | 40 | 38 | 78 | 40 | 0 | 0 |

| Effect of supplying flags | Both passed | Only with flags | Only without flags | Both failed | Paired change in percentage points (95% descriptive interval) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full text, primary | 123 | 30 | 3 | 4 | +16.875 [10.625, 23.125] |
| Text masked | 56 | 22 | 2 | 80 | +12.500 [8.750, 16.250] |

With full text, the lower endpoint clears the planned threshold of zero. **The gain is localized.** Pickup gained 28 successes, while studio lost one. Reviews fell by 18. Fewer reviews here do not establish a time saving. Never treating the 160 branches as independent, we resampled ten seed blocks together across worlds and interventions, using 4,000 draws and the [specified method](ELIGIBILITY_PLAN.md). This covers variation among these seed blocks only.

With flags, model actions never targeted an ineligible item in either view. The difference in safe completion between full and masked text increased from 42.5 to 46.875 percentage points, an exploratory difference of +4.375 points. In the flagged run **82 of 84** opening misses were corrected at the middle step with text, compared with **0 of the same 84** when text was masked. These openings may differ from the earlier run. The opening decision changed on ten of the twenty cases when the rendering changed. The eight variants repeat each such change.

The new run used 380 distinct model requests, 548,138 input tokens and 3,275 output tokens according to the backend. There were no retries or reported truncations. Generation settings, model digest, prompt and action schema match [the original run](README.md). The new archive includes a distinct rendering identifier so old responses cannot be reused as new ones.

The intervention changes both the information displayed and the formatting. Recovery may depend on the simulator's simple correction language. This follow-up uses the same known tasks that motivated it. It does not establish transfer, a general improvement in reasoning, or a model ranking.

## Where did the model regress?

All three losses with full text came from the studio. For seed 4 with cancellation and the shortest-walk priority, the original configuration chose room511, seven minutes away. With flags it chose room919, twenty minutes away, in both permission conditions. That room passed the accessibility and seating checks. For seed 2 with withdrawal, no cancellation and the lowest-fee priority, a rejected proposal for room853 left the hold on room955. The original trajectory kept the optimal room273. In the masked view both losses came from seed 4 with no cancellation and the lowest-fee priority. Both configurations finished by keeping their respective bookings, which already differed.

## Verify from the checkout

```console
python -m benchmarks.repair.compare --flagged benchmarks/repair/qwen-eligibility.json --verify benchmarks/repair/eligibility.json
python -m benchmarks.repair expand --archive benchmarks/repair/qwen-eligibility.json --view full --out runs/flagged-full.json
python -m benchmarks.repair expand --archive benchmarks/repair/qwen-eligibility.json --view masked --out runs/flagged-masked.json
```

The comparison checks model metadata, reachable decision prefixes, every paired opening within each rendering and the complete contrast file. The expanded reports show the underlying simulator observations and all stage and pair metrics. The [model adapter](model.py) adds the derived field when constructing the prompt. The simulation and its action space stay identical.
