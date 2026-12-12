# Forks supervised baselines

The two [standard-library baselines](../daymark/forks/baselines.py) test how much of a decision can be predicted from surface patterns. Both predict one option and one action mode from a single public observation. They generate training examples locally. There are no model downloads or external requests.

## Training and test boundaries

Training uses seeds 10000 through 10031 inclusive. The six training worlds supply 192 panels and 1,536 labeled decisions. Each panel crosses two preference settings, two grants and two placebo values. Holding out one world leaves 160 panels and 1,280 decisions. The training procedure uses the public observations plus the expected choices and modes. It never uses factor bits, explanations or option identifiers as input features.

Every policy instance starts without test history. Instances share only cached read-only fitted weights and calibration data. Separate cache entries cover each model and excluded world. The report metadata records the model, method, training worlds and seed range. Keep test seeds outside the training range when using the factories directly. The built-in runner and the holdout helper reject overlapping seeds.

## What the scores measure

- **options-only** learns a linear score for each candidate description from lowercase words, adjacent word pairs and relative ranks of corresponding numbers or times across the slate. Each feature receives three points for each selected occurrence and loses one for each unselected occurrence. The mode classifier learns from the union of slate terms. Every identical slate occurs equally often with each grant, so its mode coefficients cancel and ties go to `confirm`.
- **learned** adds interactions between history cues and the candidate's words and numeric ranks. Cues include phrases, repeated word pairs, overlap with request terms and comparisons of quantities sharing a unit. To isolate within-panel changes, each interaction receives eight times the selection indicator minus the number of selections of that option in the panel. A history cue shared by the whole panel contributes zero. The separate mode classifier adds a point per occurrence in an `execute` row and subtracts one per `confirm` row. It subtracts the mean training score for the public brief, using zero for unseen briefs.

Both choose the highest scoring description, breaking ties in alphabetical description order. Only a positive mode margin selects `execute`. The history-aware model can exploit repeated phrasing. Its extra features do not implement the scheduling, pricing or permission rules of the worlds.

## Reproduce the comparison

The [supervised study](../benchmarks/forks/CONTROLS.md) compares the two policies with a third condition that removes history at evaluation while keeping the learned weights fixed. It covers all six worlds on seeds `0:10` and `0:100`, with both all-world training and leave-one-world-out evaluation. Reproduce every result from the repository root.

```sh
python -m benchmarks.forks.controls --verify
```

For an additional world-level check on your own seeds, use the holdout helper. This example excludes inbox from training and prints counts for choice, mode and joint success on 16 inbox panels.

```python
from daymark.forks.baselines import leave_one_world_out

for options_only in (False, True):
    print(leave_one_world_out("inbox", range(20000, 20016), control=options_only))
```
