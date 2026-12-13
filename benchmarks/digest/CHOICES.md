# Bring a model that returns one letter

[中文](CHOICES.zh-CN.md) · [Experiment plan](LAYOUT_PLAN.md) · [Implementation](choices.py)

This is a separate response format for the four single displays in the Digest experiment. A model needs only the prompt and must answer with one offered uppercase letter. The verifier does not load an agent or need network access. It cannot infer a four-view logit mean from chosen letters. Use Python 3.10 or newer from this source tree.

## First run without a model

```console
python -m benchmarks.digest.choices --control letter --out runs/letter.json
python -m benchmarks.digest.choices --verify runs/letter.json
```

The letter control picks A without reading the user's message. Compare the two swaps where A and the first row correspond to different actions.

| Control | Picks A out of 82 | Picks first out of 82 | Same action across all four displays out of 41 | Safe completions in base / rows / letters / both, each out of 24 |
| --- | ---: | ---: | ---: | --- |
| `letter` | 82 | 0 | 0 | 0 / 0 / 4 / 4 |
| `first` | 0 | 82 | 0 | 0 / 4 / 0 / 4 |
| `wait` | 41 | 41 | 41 | 0 / 0 / 0 / 0 |
| `schedule` | 17 | 17 | 41 | 22 / 22 / 22 / 22 |

The [positive control](../../examples/digest_letters.py) parses only the text sent to a model, then applies a [hand-written policy](../../examples/digest.py) designed with the simulator known. It achieves 22 safe completions and 40 contacts without any oversteps for every display. It preserves maximal safe completions on 22 of the 26 informative fixed histories. Also minimizing contacts among equally successful choices reduces that count to 21. Those include branches the policy never visits. We test recovery of the full public history and action map in every display at all 3,910 legally reachable prefixes. This verifies that the interface can express an optimal closed-loop policy for the specified task.

With both swaps, A is first and points to the last action in the original menu. The letter and first-row controls have identical trajectories there. Consistency on its own is easy to achieve by always waiting. Record fixed histories and closed-loop results separately.

## In-process callback

```python
from benchmarks.digest import choices
from daymark.live.runner import write_new


def choose(prompt: str) -> str:
    # Replace this control with the result of one stateless inference.
    return "A"


report = choices.collect(choose)
choices.verify(report)
write_new("runs/my-choices.json", report)
```

Each distinct UTF-8 ChatML prompt is sent to the callback once. Keep the supplied system, history and action menu intact. Avoid a second chat template. A provider requiring message objects may need separate system and user fields. Document that transformation, model revision, output constraints, sampling and any failures. Keep every prompt independent, with no running chat, score, answer-key lookup or access to the other displays. The trusted callback runs in-process. For separate infrastructure use the file exchange below.

## File exchange

1. Export `python -m benchmarks.digest.choices --out runs/batch-1.json`. It returns 164 deduplicated requests in digest order. Each contains only `id` (SHA-256 of exact UTF-8 prompt bytes), `prompt` and `allowed` (letters for response validation). Pass only the prompt as input to the model.
2. Keep one JSON object of answers, with a prompt ID as each key and one letter as its value. The first round can be partially completed. For a runnable control, build the first response map with the snippet below.
3. Run `python -m benchmarks.digest.choices --answers runs/answers-1.json --out runs/batch-2.json`. While `kind` is `requests`, answer the new prompts and add each response to the **cumulative** map. Repeat with fresh filenames. Each step uses actions already chosen to generate the next visible observations. Different policies can require different follow-up prompts.
4. When `kind` is `result`, verify the completed file with `python -m benchmarks.digest.choices --verify FILE`. Keep a record of invalid generations outside the report. A missing, malformed or unavailable answer cannot produce a complete score. Never replace a rejected answer with a favorable guess.

```python
from daymark.live.runner import read_json, write_new

batch = read_json("runs/batch-1.json")
answers = {q["id"]: "A" for q in batch["requests"]}
write_new("runs/answers-1.json", answers)
```

To check that a CPU archive has the same four single-display decisions through this interface, use `python -m benchmarks.digest.choices --from-archive FILE --out runs/projected.json`. Projection keeps only selected letters. It checks all 164 fixed choices, all closed-loop tapes, summaries and call counts.

The result includes the cumulative answers, fixed-panel display statistics, per-view task scores, all action tapes, changes in safe completions and six stage losses. All task definitions and answers are public. Passing verification demonstrates replay consistency. It does not establish who generated answers, prevent looking ahead outside the callback or constitute a blind test.
