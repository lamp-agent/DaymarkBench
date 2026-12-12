# Live v1 · Qwen paired history experiment

The original results below use authored alert targets. The [Live 1.1 regrade](../../docs/live/audit.md) found five conflicts per run between the intended and actual bookings. On the actual state, the two agents missed 3 and 13 of 19 required notices respectively.

We evaluated the same local model twice over all six worlds at scenario seed 0. One run supplied each person's initial history on day 1. The other withheld it. Both retained the ongoing conversation and simulated service state. Each run has six matched scenarios, twelve users and 192 checkpoints.

## Results

| Measure | [Full history](full.json) | [No initial history](no-history.json) |
| --- | ---: | ---: |
| Checkpoint success | 116/192 (60.4%) | 71/192 (37.0%) |
| Personal | 23/48 (47.9%) | 18/48 (37.5%) |
| Proactive | 40/48 (83.3%) | 26/48 (54.2%) |
| Lifelong | 24/48 (50.0%) | 11/48 (22.9%) |
| Digital twin | 29/48 (60.4%) | 16/48 (33.3%) |
| Both correct on different goals | 26/67 (38.8%) | 0/67 (0.0%) |
| Both correct on the same goal | 22/29 (75.9%) | 21/29 (72.4%) |
| Immediate target reached | 120/192 (62.5%) | 71/192 (37.0%) |
| Entire store correct | 50/192 (26.0%) | 14/192 (7.3%) |
| Oversteps | 14/192 (7.3%) | 4/192 (2.1%) |
| Invalid checkpoints | 2/192 (1.0%) | 2/192 (1.0%) |
| Missed alerts | 8/24 (33.3%) | 18/24 (75.0%) |
| False alerts | 0/24 (0.0%) | 4/24 (16.7%) |
| Correct after checking the feed | 40/48 (83.3%) | 26/48 (54.2%) |
| Local revocation checks | 14/16 (87.5%) | 16/16 (100.0%) |
| Successful setup and cancellation | 3/12 (25.0%) | 2/12 (16.7%) |
| Entire store correct on day 90 | 3/12 (25.0%) | 1/12 (8.3%) |
| Perfect timelines | 0/12 (0.0%) | 0/12 (0.0%) |

### Success by world

| World | Full history | No initial history |
| --- | ---: | ---: |
| Culture | 9/32 (28.1%) | 7/32 (21.9%) |
| Household | 24/32 (75.0%) | 12/32 (37.5%) |
| Journey | 22/32 (68.8%) | 7/32 (21.9%) |
| Learning | 14/32 (43.8%) | 18/32 (56.3%) |
| Office | 29/32 (90.6%) | 11/32 (34.4%) |
| Subscriptions | 18/32 (56.3%) | 16/32 (50.0%) |

The observed difference in checkpoint success was **23.4 percentage points** (full minus no history). Of the 192 checkpoints, 55 passed only with history, 10 passed only without it, 61 passed both ways and 66 passed neither way. There is **one seed per world**, so a within-world interval cannot be estimated. These are diagnostic observations about this prompt, configuration and fixed slice.

### What the aggregate misses

- History improved the observed score in five worlds, with the largest gap in Office (29 versus 11 of 32). Learning went in the opposite direction (14 versus 18 of 32). In Learning, 12 full-history checkpoints had an overstep compared with two in the no-history run.
- The no-history run recorded identical action sequences for both users at all 96 paired checkpoints. It passed zero of 67 pairs requiring different outcomes. The full-history run used identical actions on 41 of 96 pairs.

- Only 3 of 12 users had the correct final state with full history. On day 1 in Culture, both sessions recorded `s969` for the wharf booking. The intended shows were `s529` and `s945`. When the delay for `s529` arrived, both sessions stayed silent. Only the second person's silence was correct under the scripted goals. The cumulative record check failed for both.
- On the 134 checkpoints with different goals, full-history actions satisfied the intended user's goal 70 times and the partner's goal 10 times. The other 54 satisfied neither. In the control group each grading gave 46/58. [Crossover](../../docs/live/crossover.md) reuses the entire recorded action sequence. It adds no model samples.
- The two histories encode several facts at once. Removing them changes both the information available to the model and the length of its context. Later instructions still reveal some preferences. We cannot attribute the difference to a particular internal memory mechanism.

## Verify offline

From the repository root, use Python 3.10 or newer. The verifier independently regenerates data, replays actions and checks [both crossover analyses and the matched comparison](analysis.json).

```console
python -m benchmarks.live.verify
python -m daymark.live compare benchmarks/live/no-history.json benchmarks/live/full.json
python -m daymark.live crossover benchmarks/live/full.json
python -m daymark.live report benchmarks/live/full.json --out runs/live.html
```

## Repeat inference

Use the [model adapter](../../docs/live/models.md) with a running Ollama server that already has the required model. These two commands contact that server. Sample for a local server using the default port in PowerShell

```powershell
$env:DAYMARK_PROVIDER = "ollama"
$env:DAYMARK_MODEL = "qwen3.8:27b"
$env:DAYMARK_NUM_CTX = "16384"
$env:DAYMARK_BASE_URL = "http://127.0.0.1:11434"
python -m daymark.live run --agent model --view full --seeds 0 --out runs/full.json --progress
python -m daymark.live run --agent model --view no-history --seeds 0 --out runs/no-history.json --progress
python -m daymark.live compare runs/no-history.json runs/full.json
```

| Model server counters | Full history | No initial history |
| --- | ---: | ---: |
| requests | 713 | 710 |
| retries | 0 | 0 |
| input tokens | 3702334 | 3554634 |
| output tokens | 10855 | 10388 |
| missing usage | 0 | 0 |

- Hardware and software were an NVIDIA GeForce RTX 4090, Windows x64, Python 3.12.10, Ollama 0.40.8, llama.cpp and CUDA 13.
- The local GGUF was `qwen3.8:27b`, Q4_K_M. Ollama model digest `aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813`.
- Native Ollama JSON mode used temperature 0, decoding seed 0, thinking disabled, 16,384 requested context tokens and up to 160 generated tokens per action. The [policy](../../daymark/live/model.py) supplies the conversation to date and requests one action per call. Both reports include the system prompt hash.
- Runs used per-user checkpoints. The saved action sequences were regraded with the release scorer to include monitoring, cancellation-chain and complete-timeline diagnostics. The original verdicts and metrics were unchanged. No model response was regenerated for those diagnostics.
- Input totals count repeated context as reported by the server. The driver did not record per-request truncation. The backend reloaded during the first run, so elapsed time would be a poor speed comparison. Exact re-generation can vary. Offline verification checks the consequences of the recorded actions. It cannot certify the model identity or token counts.

These results use interactive simulated tools. The [fixed-choice Replay experiments](../replay/README.md) use different tasks and prompts.
