# Auditing CPU prefix reuse

For a new [GGUF layout condition](EXTENSIONS.md), the optional `blocks` entry point can
reuse complete 128-token batches from the preceding model call. It keeps the [panel
plan](PLAN.md), model identity, prompt renderer, A–M continuation checks, response order
and original token counts. It writes a normal panel archive and a separate execution
receipt. Use the original runner to finish any conditions already started with it.

## Collect and verify

Start from a checkout with the pinned local weights and CPU build of
`llama-cpp-python==0.3.19`. Give each checkpoint and layout its own new cache directory.
For example, a new forward condition can use the following paths.

```sh
python -m benchmarks.panel.blocks run --backend gguf --tag tiny11 --root weights --layout forward --cache runs/cache/tiny11-forward --out runs/panel/tiny11-forward.json --audit runs/audits/tiny11-forward.json --crosscheck
python -m benchmarks.panel.blocks replay runs/panel/tiny11-forward.json --audit runs/audits/tiny11-forward.json --crosscheck
```

Use `--layout reverse` with separate paths for the other condition. The fixed options
are `--panel layout` and `--arm ledger`. Omitting `--audit` places the receipt in a
`block-audits` subdirectory beside the archive, with the same filename. Replay can
also write the reconstructed delegation report to a fresh `--out` path.

The second command needs neither model weights nor an inference runtime. It replays
the panel and checks the execution receipt against the archive. `--crosscheck` also
runs the independent transition checker. Ordinary `python -m benchmarks.panel replay`
checks the panel archive alone. To check both files in Python, use
`benchmarks.panel.blocks.verify(archive, audit)` with the two parsed JSON objects.

## When reuse is allowed

The native context has 1,536 positions, four threads for both single-token and batch
operations, 128-token logical and physical batches, and zero GPU layers. A different
registered weight digest, runtime version or thread setting stops the run. Hybrid,
recurrent, diffusion, sliding-window and unrecognized architectures use the original
full-input path.

Before scoring the first new prompt in each eligible process, the runner generates
five fixed synthetic token sequences about painted clay. It evaluates all five with
a reset before each input, then repeats the sequence with aligned prefix reuse.
It compares **all finite float32 logits byte for byte**, including values outside
the letter menu. The receipt stores hashes of the token sequences and full vectors.
These checks have no panel prompts or decisions.

| Synthetic input length | 392 | 375 | 256 | 337 | 194 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Required reused tokens | 0 | 256 | 128 | 128 | 0 |

Both the full-vector comparison and the reuse lengths must pass. A mismatch or
synthetic evaluation error discards the test context and starts a fresh model in
full-input mode. The first real prompt always starts at position zero.

For a shared prefix of `L` identical token IDs and a new input of length `N`, the
runner keeps `128 * (min(L, N - 1) // 128)` tokens. This leaves a complete or partial
last batch to compute fresh logits at the original positions. Only the immediately
preceding evaluated input is eligible. The runner checks the position range and
removes the old suffix before decoding any new tokens. A failed trim disables reuse
for the rest of that process. Errors during real decoding stop the run. The runner
never tries a different answer after seeing a score.

## Recover an interrupted condition

Repeat the same command using the same cache. A dedicated SQLite journal commits each
first answer, original timing and receipt together. A hash chain and a separately
stored tail detect missing or changed entries. The journal rejects other conditions,
changed implementation files and concurrent writers. Keep the source revision fixed.
If an interruption left an output file, supply fresh output paths while retaining
the cache.

Recovery checks the committed prompt order before scoring any further inputs.
Only a call interrupted before its transaction committed can need evaluation again.
The runner never restores KV state from disk. Each resumed process with new work
starts its own synthetic check and begins with zero reused tokens.

## Read the receipt

Each entry in `calls` matches the corresponding unique `responses` row by prompt
fingerprint. A non-null `probe` starts a session and records the native configuration,
check outcome and duration. `blocks` contains a digest for each full 128-token block.
The verifier derives the permissible reuse from adjacent block digests and session
boundaries. It checks the trim fallback, token totals and per-call time arithmetic.

| Field | Interpretation |
| --- | --- |
| `totals.input_tokens` | Original input tokens across distinct model calls |
| `totals.reused_tokens` | Tokens skipped by reusing existing KV |
| `totals.evaluated_tokens` | Input tokens minus reused tokens |
| `totals.prefill_ns` | Time spent matching, trimming or resetting, and evaluating the input |
| `totals.elapsed_ns` | First-call time including tokenization and choice selection |
| `totals.check_ns` | Separate time spent on runtime and synthetic checks |
| `totals.trim_failures` | Number of transitions that disabled reuse after a failed trim |

The ordinary archive retains first-call times rounded down to milliseconds per
response. The temporary collector also times journal access and prints progress.
Use the final files for measurements. Neither scoring timer includes model loading,
synthetic checks or journal writes. Keep timing comparisons separate across execution
methods and account for machine load.

The synthetic check establishes equality on five inputs for that model and runtime.
It cannot establish equality on every future prompt. Offline verification checks
the consistency of recorded evidence. It cannot independently observe the original
hardware, regenerate model logits or attest to wall-clock times.
