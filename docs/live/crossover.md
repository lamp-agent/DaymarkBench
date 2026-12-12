# Fixed-action crossover

Do the actions saved for a profile fit its goals better than its partner's?
Use a complete Live trace. The command verifies the trace and prints JSON.
An optional `--out` saves the same analysis to a new file.

```sh
python -m daymark.live run --world household --seeds 17 --agent quiet --out quiet.json
python -m daymark.live crossover quiet.json --out crossover.json
```

The Python entry point expects a verified report.

```python
from daymark.live.crossover import crossover
from daymark.live.runner import read_json, verify

result = crossover(verify(read_json("quiet.json")))
```

## What stays fixed

For each world and seed, replay profile 0's entire 16-window action sequence
against profile 1's goals, then replay profile 1's against profile 0's. Each
direction starts from the shared initial store. Messages, external events, write
permissions and call budgets match. Earlier writes and mistakes persist across
windows. The simulator processes every recorded command, including reads,
invalid calls and `done`. Tool responses cannot change the next command.

**No model runs during crossover.** A separate `run --view swapped` gives
the agent the partner's history and lets it choose new actions. Crossover
cannot predict those choices or prove that the agent used history. For a
source trace collected under `swapped`, “own” still refers to the original
scoring profile. The `source` block preserves that view and identifies the
dataset and report by SHA-256.

## Reading the result

One observation is one saved window scored twice. Each matched pair contributes
32 observations. Both grades use the [local pass rule](metrics.md), including
authorization and valid completion.

| Field | Meaning |
| --- | --- |
| `own`, `other` | Pass counts against the original and partner goals |
| `own_only`, `other_only`, `both`, `neither` | Four mutually exclusive outcomes summing to `total` |
| `net` | `own_only - other_only` |
| `own_rate`, `other_rate` | Each pass count divided by `total` |
| `delta` | `net / total`. Positive favors the original profile. Empty groups have null rates and delta. |

Start with `contrast`, where the required writes, alert or forecast differ.
On `control` windows the required outcome matches. The same actions from
the same actual state must receive the same local grade, even when earlier
goals have left the ideal stores different. A control disagreement aborts
the analysis. `overall` pools both groups. Each breakdown repeats all three
tables by axis, world or **source** profile.

In the quiet example, 20 observations are contrasts. Two pass only for the
original profile and two only for the partner. Both directions cancel, giving
zero net advantage. A zero delta can also arise from failing every window.
Read the four outcome counts alongside the gap. Windows share histories and
state, so these are descriptive counts with no independence assumption.
