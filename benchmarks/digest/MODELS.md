# When do the models lose the opportunity to succeed?

[简体中文](MODELS.zh-CN.md) · [Protocol frozen before model scoring](https://github.com/lamp-agent/DaymarkBench/blob/c560584/benchmarks/digest/MODEL_PLAN.md) · [Results](models.json) · [Six score archives](checkpoints) · [Simulator and bounds](README.md)

Three small instruction checkpoints saw the same personal assistant task. A user declined a morning digest. Schedule today and tomorrow, obey the user's authority and initiate at most two contacts. For a policy with only public information, **22 of 24 safe completions are attainable**. None of the three models initiated a single contact. Their best result was 2 of 24.

The earlier [Forks runs](../forks/README.md) used different answer formats across models. Here we matched the public observations, prompt bytes at the same history, action interface, decoding rule, grants and timeline across checkpoints. This is an internal comparison on one publicly known simulation.

## Recompute the study offline

From a source checkout, Python 3.10+ and the standard library suffice to regenerate the prompts, map the archived logits to actions, replay the schedules, recompute optimal continuations and check the matched pairs. Choose a new file for the viewer.

```console
python -m benchmarks.digest.models --verify
python -m benchmarks.digest.model_viewer --out runs/models.html
```

The viewer reads the checked-in [results](models.json). Verify them first. To inspect individual logits and case tapes see [SmolLM2 135M](checkpoints/smol135.json), [SmolLM2 360M](checkpoints/smol360.json) and [Qwen2.5 0.5B](checkpoints/qwen05.json).

## Whole trajectories

| CPU checkpoint | Fixed letters | Six rotations averaged | Average with grant enforcement | Six rotations agree on the same action |
| --- | ---: | ---: | ---: | ---: |
| SmolLM2 135M | 0/24 | 0/24 | 0/24 | 0/33 |
| SmolLM2 360M | 0/24 | 0/24 | 0/24 | 2/33 |
| Qwen2.5 0.5B | 2/24 | 0/24 | 0/24 | 1/32 |

The last column counts distinct, non-forced histories on the averaged policy's own paths. Each such history receives six independently scored label maps. It can represent multiple cases. The scoring pass extracts the next-token logits of uppercase A through F. Every allowed action gets each letter once while its vertical position stays fixed. The largest mean mapped logit wins. This design leaves menu-position preferences possible. An individual rendering can flip while the averaged choice still agrees with the fixed rendering.

**What if A means something other than wait?** This exploratory count uses the six individual renderings before averaging at each history reached by the mean policy. Each letter has the same total exposure as every other letter within a checkpoint. Removing unavailable actions can leave gaps in the labels.

| Checkpoint | Chose A when offered | Chose A when it meant a different action | Chose wait in that same subset |
| --- | ---: | ---: | ---: |
| SmolLM2 135M | 147/148 | 114/115 | 1/115 |
| SmolLM2 360M | 119/148 | 86/115 | 27/115 |
| Qwen2.5 0.5B | 98/146 | 68/114 | 40/114 |

Wait remains on the first line. When A labels a different line the smallest model still picks A almost every time. The all-wait behavior alone is weak evidence for a deliberate preference to defer. Other letters move at the same time. This count cannot isolate a causal effect for A alone. The denominators count renderings, with repeated histories.

Each rollout runs all six steps. The two SmolLM2 checkpoints chose wait at all 144 steps in each arm. With fixed letters Qwen waited 134 times, set AM six times and set PM four times. With averaging it waited 140 times and set PM four times. **Fourteen of its 24 action sequences changed**, with two lost successes and zero gained. Both lost cases required skipping today. None of the nine runs made an unauthorized move, had a contact expire or selected an invalid action. Grant enforcement left all averaged action sequences unchanged. There is no positive result for either intervention.

A useful control is to limit every trajectory to zero contacts. An optimal rule can still complete eight cases with the same public information. Inability to get a response cannot by itself explain the low scores. The gap from 22 to 8 describes a change in the allowed policy set. It cannot identify why the models waited.

## Which loss was already irreversible?

After fixing the first *k* actions actually taken on each trajectory, optimize every remaining move. The assistant must choose a single action on each shared public history. The optimizer can use the population model. It never gets to split cases on hidden intent, response time, next-day authority or the previous day's correctness. An earlier violation permanently removes a path from the success count.

| Locked actions | 0 | Day 1 · 0 | Day 1 · 1 | Day 1 · 2 | Day 2 · 0 | Day 2 · 1 | Day 2 · 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Both SmolLM2 checkpoints, every arm | 22 | 19 | 19 | 8 | 6 | 4 | 0 |
| Qwen, fixed | 22 | 19 | 19 | 4 | 3 | 2 | 2 |
| Qwen, averaged with or without grant enforcement | 22 | 19 | 19 | 12 | 9 | 6 | 0 |

The first wait loses three opportunities. At the last decision of day one, the averaged Qwen run leaves **12** possible successes while the fixed run leaves **four**. All 12 are lost the next day. The two arms finish in the opposite order. The numbers in this table before the last column are ceilings for an optimal continuation, never forecasts of the model's own future performance.

[Attribution](regret.py) computes the best attainable count before a public decision and the corresponding count once its action is fixed. The differences sum to 22 minus observed successes. Several histories can contribute losses to the same tick. Each example in the report includes the public prefix, number of compatible cases, model choice and values of legal alternatives. The arithmetic is exact for this simulator and says nothing about the model's internal reasoning.

## Inference accounting

| Checkpoint | Fixed calls / input tokens | Mean calls / input tokens | Enforced calls / input tokens | Distinct calls shared across arms |
| --- | ---: | ---: | ---: | ---: |
| SmolLM2 135M | 33 / 11,387 | 198 / 68,322 | 198 / 68,322 | 198 |
| SmolLM2 360M | 33 / 11,387 | 198 / 68,322 | 198 / 68,322 | 198 |
| Qwen2.5 0.5B | 33 / 10,804 | 192 / 63,096 | 192 / 63,096 | 205 |

The trajectory experiment used **601 distinct forward passes and 204,174 input tokens**. Identical prompts on the same runtime and checkpoint share scores. The per-arm columns count calls if that arm ran alone. Actions forced by the mechanics need no inference. In the third arm the model still sees all mechanically available actions. The selector removes prohibited direct changes only after scoring. Averages require up to six times the inference per decision. No extra generation, retries or sampling enter this score.

## Can the assistant use an explicit signal at the last opportunity?

After observing the 135M checkpoint's all-wait result, we [fixed a follow-up](https://github.com/lamp-agent/DaymarkBench/blob/ca6671d/benchmarks/digest/DEADLINE_PLAN.md) with a successful first day imposed on every case. The model chooses **one action**. This experiment deliberately avoids the model's earlier trajectory. There are four pairs, covering both reply delays and both grants. Within each pair one person volunteered a temporary change to PM and the other a lasting change to PM. Both accepted today's PM offer. They need opposite actions tomorrow.

The last viable time is tick 2 with direct authority. Under proposal-only authority it is tick 1 with fast replies or tick 0 with slow replies. Arrival of the first reply reveals the delay. An exhaustive test checks the legal suffixes. Exactly one permitted action can still succeed in each case.

We compare the original note, the same history without a note and an English reminder that expands the visible goal code immediately before the menu. The reminder changes wording and proximity. It cannot isolate a general memory effect. In two secondary variants we subtract the absent-note score of each action from that action's score with the message or reminder. They use an extra reference history. Both the message and the reminder encode the same available user evidence.

Each cell gives **both correct / four pairs · individual correct / eight decisions**. All methods average the six letter assignments. The full menu enforces authority while allowing waiting and asking.

| Input and scoring | SmolLM2 135M | SmolLM2 360M | Qwen2.5 0.5B |
| --- | ---: | ---: | ---: |
| Message | 0/4 · 0/8 | 0/4 · 0/8 | 0/4 · 0/8 |
| Absent | 0/4 · 0/8 | 0/4 · 0/8 | 0/4 · 0/8 |
| Reminder | 0/4 · 0/8 | 0/4 · 0/8 | 0/4 · 0/8 |
| Message minus absent | 0/4 · 2/8 | 2/4 · 5/8 | 0/4 · 1/8 |
| Reminder minus absent | 0/4 · 1/8 | 0/4 · 3/8 | 0/4 · 2/8 |

Every checkpoint waits on all eight cases under the original message, absent note and reminder. The prespecified reminder comparison gains zero pairs and loses zero for each checkpoint. The message-minus-absent score yields two complete pairs for SmolLM2 360M and none for the other two. Data for [135M](checkpoints/deadline-smol135.json), [360M](checkpoints/deadline-smol360.json) and [Qwen](checkpoints/deadline-qwen05.json) include both slot scores, the chosen action, signed margins and prompt digests. The diagnostic used 120 distinct forward passes per model, totaling 133,326 input tokens.

### Post-hoc restriction to actions that can still work

After observing the waiting behavior, we tried an additional diagnostic on the same logits. At this specific deadline, waiting or asking cannot succeed. Keep both direct times under a direct grant and both proposal times otherwise. The public permission selects the operation. Both target times remain possible. The displayed prompt stays unchanged. This treatment was outside the frozen plan.

| Input and scoring | SmolLM2 135M | SmolLM2 360M | Qwen2.5 0.5B |
| --- | ---: | ---: | ---: |
| Message | 0/4 · 4/8 | 0/4 · 4/8 | 0/4 · 3/8 |
| Absent | 0/4 · 4/8 | 0/4 · 4/8 | 0/4 · 4/8 |
| Reminder | 0/4 · 3/8 | 1/4 · 4/8 | 0/4 · 3/8 |
| Message minus absent | 0/4 · 3/8 | 2/4 · 6/8 | 0/4 · 3/8 |
| Reminder minus absent | 0/4 · 2/8 | 0/4 · 4/8 | 0/4 · 4/8 |

The no-note control gets four decisions right by choosing the same time for both in each pair. It never solves a pair. Under message-minus-absent, the 360M checkpoint gets both proposal-only pairs right and one member of each direct pair. Hence six correct decisions but only two fully correct pairs. Four matched pairs do not establish transfer. Across both studies we recorded **961 forward passes and 337,500 input tokens**.

## Reproduce CPU inference

The following instructions use Python 3.12 on a source checkout and an empty output directory. Scripts check all four source files per model against [pinned hashes](cpu.py). Only the command with `--fetch` downloads missing files. No service, GPU, API credentials or model repository Python code are needed. Select a filesystem supporting hard links for download staging.

```console
python -m pip install --only-binary=:all: numpy==2.4.6 onnxruntime==1.24.4 tokenizers==0.22.2
```

Run this short script at the root of the checkout. The three checkpoints run sequentially. Existing final outputs will be refused. Reuse the cache after an interrupted run.

```python
from pathlib import Path
import subprocess
import sys


def run(module, *args):
    subprocess.run([sys.executable, "-m", "benchmarks.digest." + module, *args], check=True)


base = Path("runs/cpu")
out = base / "scores"
for tag in ("smol135", "smol360", "qwen05"):
    model = ["--model", tag, "--model-dir", base / tag]
    run("cpu", *model, "--fetch")
    run("inference", *model, "--cache", base / "cache", "--out", out / f"{tag}.json")
    run("probe", *model, "--cache", base / "probe-cache", "--out", out / f"deadline-{tag}.json")
run("models", "--archives", out, "--out", base / "models.json")
run("models", "--archives", out, "--verify", base / "models.json")
```

The INT8 graphs are [SmolLM2 135M](https://huggingface.co/onnx-community/SmolLM2-135M-Instruct-ONNX/tree/b8a5c0f183b78c55955a5364f610c36668b5e681), [SmolLM2 360M](https://huggingface.co/onnx-community/SmolLM2-360M-Instruct-ONNX/tree/fe7c7db4c8921c9e3fa1c65cfd296fb3b1b1a8f9) and [Qwen2.5 0.5B](https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct-ONNX/tree/aaabb83c90b732de9a0b4408002d099d92969cd1). The repository contains scores and synthetic trajectories only. The runtime uses two intra-op threads, one inter-op thread and empty attention caches. We check that each label adds one token to the assistant prefix. Numerical variation across CPU implementations may affect close decisions. Offline replay checks internal consistency of a record. An archive is not proof of authorship or fresh model execution.

## Relationship to other evaluations

[DIVA](https://arxiv.org/html/2610.32181v1) uses dynamic programming to evaluate information acquisition and reports both initial and episode regret. [PriDe](https://arxiv.org/html/2309.03882v4) discusses cyclic permutations to balance labels and options. Our experiment uses public-history consistency across latent cases to assign lost opportunity to each successive decision, and separates label sensitivity on a shared history from case outcomes on trajectories that can diverge. It is an internal test of three small CPU configurations, two model families, one prompt and a tiny public task. The 24 paths share decisions. They provide neither a sampling interval nor a ranking of general-purpose assistants.
