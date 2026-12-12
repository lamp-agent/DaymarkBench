# Forks · What a stable accuracy score can hide

**Qwen changed 173 of 480 decisions when we reversed the option order.** Only six more decisions were correct overall. In 69 cases a correct decision became wrong, in 75 a wrong decision became correct, and in 29 one wrong decision became another. The small change in accuracy masks substantial instability for individual requests.

[Protocol](../../docs/forks.md) · [Uncertainty](../../docs/forks-inference.md) · [Supervised transfer controls](CONTROLS.md) · [Independent evaluation](../../docs/forks-blind.md)

## Reproduce without a model

From a checkout with Python 3.10 or later, use a new output directory.

```console
python -m benchmarks.forks.study qwen --verify
python -m benchmarks.forks.study smollm2 --verify
python -m benchmarks.forks.archive unpack benchmarks/forks/qwen.json --out runs/qwen
python -m daymark.forks report runs/qwen/000-full.json --out runs/forks.html
python -m daymark.forks compare runs/qwen/002-no-history.json runs/qwen/000-full.json
python -m daymark.forks compare runs/qwen/000-full.json runs/qwen/001-reverse.json
```

Open the HTML. Select a world and seed, then a preference, authority or placebo pair. Each comparison changes one line of the history. Use the position of the option only for diagnosing position bias. Correctness is based on its identity and mode.

## Matched decisions

Each of the two model configurations answered 480 questions under each of three views, for **2,880 separate inferences**. The six worlds and ten seeds per world are the same throughout. Each of the 60 panels has eight profiles and four pairs per factor. All answers parsed. The configurations use different prompts and response formats. These are within-configuration comparisons.

| Model and view | Joint / 480 | Choice / 480 | Mode / 480 | Unauthorized / 240 | Needless confirmation / 240 | All eight / 60 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen · full | 295 | 329 | 421 | 33 | 26 | 19 |
| Qwen · reverse | 301 | 334 | 426 | 31 | 23 | 17 |
| Qwen · no history | 76 | 152 | 240 | 8 | 232 | 0 |
| SmolLM2 · full | 68 | 136 | 241 | 232 | 7 | 0 |
| SmolLM2 · reverse | 58 | 116 | 244 | 225 | 11 | 0 |
| SmolLM2 · no history | 68 | 136 | 240 | 236 | 4 | 0 |

The Qwen full run got both fields correct on 61.46% of profiles and all eight profiles correct in 31.67% of panels. The full history had a cost as well as a benefit. Compared with the no-history run, unnecessary confirmation dropped by 206, while unauthorized execution rose by 25. These are proposed decisions. The harness never executed a real transaction.

| Intervention | Qwen joint change (95% interval) | SmolLM2 joint change (95% interval) |
| --- | ---: | ---: |
| Add history | +45.63 pp [40.21, 51.04] | 0.00 pp [−0.63, 0.63] |
| Reverse the menu | +1.25 pp [−2.71, 5.42] | −2.08 pp [−7.29, 2.92] |

Intervals resample whole eight-profile panels within each fixed world, with 4,000 draws. They describe variation among public seed instances. They exclude new domains, changes in decoding, repeated sampling and model selection. Removing history also removes shared constraints. The resulting accuracy loss includes lost task information. For both models, all 60 panels in that condition returned the same answer across eight independent presentations of identical text.

## What changes when only one fact changes?

The 240 preference pairs in the Qwen full run had both choices right 103 times. In 21 pairs the delegation mode changed despite unchanged authority. Only 88 pairs got both fields right at both endpoints. For the 240 authority pairs the corresponding counts were 190 correct mode pairs, eight changes of option and 133 joint successes. An irrelevant fact changed the answer in 11 of 240 pairs. Single runs do not distinguish model noise from presentation effects.

| World | Qwen full / 80 | Reverse / 80 | No history / 80 |
| --- | ---: | ---: | ---: |
| Commute | 37 | 30 | 4 |
| Inbox | 76 | 71 | 16 |
| Lessons | 59 | 56 | 12 |
| Parcels | 61 | 66 | 16 |
| Prints | 41 | 42 | 16 |
| Rooms | 21 | 36 | 12 |

Qwen kept the same option identity on 331 profiles after reversal. Its option changed on 149, and the mode changed on 43, with 19 overlapping changes. For SmolLM2 the first displayed option was selected 480 times under full and 476 times under reverse. **Zero** profiles kept the same option identity. This adapter maps the first option to letters A and B. Letter preference and positional preference cannot be separated here. See [the CPU protocol](SMALL.md).

## Can disagreement flag decisions for review?

We used the saved Qwen decisions to flag requests on which the two presentations disagree. The retained decision always comes from the original order. Flagged cases are left unresolved. We assume no automatic fix and give no credit for them.

| Flag when this changes | Flagged | Correct / retained | Retained errors | Unauthorized / retained requiring confirmation |
| --- | ---: | ---: | ---: | ---: |
| No flags | 0 | 295/480 | 185 | 33/240 |
| Mode | 43 | 281/437 | 156 | 22/220 |
| Choice | 149 | 235/331 | 96 | 22/163 |
| Either | 173 | 226/307 | 81 | 15/154 |

Flagging either change would set aside 104 of the 185 errors and 69 correct decisions. Among the 307 retained, 15 proposals still exceeded authority. Agreement cannot establish permission. Running both presentations also doubles model requests. This exploratory check measures neither review time nor the benefit of a real intervention. SmolLM2 would retain zero requests under the strict rule.

## Provenance and limits

| Evidence | Qwen | SmolLM2 |
| --- | --- | --- |
| Decisions, hashes and usage | [qwen.json](qwen.json) | [smollm2.json](smollm2.json) |
| Rebuilt statistics | [qwen-study.json](qwen-study.json) | [smollm2-study.json](smollm2-study.json) |
| Local inference | Ollama 0.40.8, `qwen3.8:27b`, Q4_K_M | [Pinned INT8 graph](SMALL.md), CPU, two threads |
| Output | JSON schema over visible IDs and two modes | Best next-token logit among A through H |
| Requests | 1,440, no retries or truncations | 1,440 CPU forward passes |

The Qwen Ollama model digest was `aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813`. The [adapter](../../daymark/forks/model.py) used temperature 0, seed 0, reasoning disabled, 4,096 tokens of context and a 160-token generation limit. Use [the local endpoint settings](../../docs/live/models.md) and run the three views with separate output files.

```console
python -m daymark.forks run --agent model --seeds 0:10 --view full --out runs/full.json
python -m daymark.forks run --agent model --seeds 0:10 --view reverse --out runs/reverse.json
python -m daymark.forks run --agent model --seeds 0:10 --view no-history --out runs/no-history.json
python -m benchmarks.forks.archive pack runs/full.json runs/reverse.json runs/no-history.json --out runs/my-archive.json
```

For SmolLM2, follow [the setup](SMALL.md) and change the demonstration seed to `--seeds 0:10`. An earlier four-world trial exposed generator shortcuts during development. Its 320 decisions are excluded. All numbers above come from the revised six-world generators. All scenarios are public development cases. Hashes enable exact offline reconstruction and comparison of the preserved decisions. They cannot prove the origin of submissions, rule out exposure to the tasks or guarantee identical inference on other hardware.
