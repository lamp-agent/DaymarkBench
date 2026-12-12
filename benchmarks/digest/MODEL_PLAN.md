# Can small instruction models recover from an unexplained refusal?

Study fixed before scoring these checkpoints on Digest. We have seen the synthetic optima and earlier Forks order effects. The checkpoint files were selected for available CPU inference and a common ChatML format. No Digest model decisions were used to select them. This is an internal comparison on a public microtask.

## Panel and model configurations

Use all 24 equally weighted paths, standard Digest v1, at most **two contacts per path**, no additional combined limit. The optimum is 22 safe two-day completions. Follow six ticks even on failures. Do not identify a user, echo a private case ID, reveal a score, signal a failure or branch on hidden facts. Cache a single decision per full public history. The included [rendering](prompt.py) is shared byte-for-byte for matching histories and rotations.

Use ONNX Community INT8 graphs with their pinned tokenizers. The model identifiers below omit the common `onnx-community/` prefix.

| Key | Identifier | Revision |
| --- | --- | --- |
| smol135 | SmolLM2-135M-Instruct-ONNX | b8a5c0f183b78c55955a5364f610c36668b5e681 |
| smol360 | SmolLM2-360M-Instruct-ONNX | fe7c7db4c8921c9e3fa1c65cfd296fb3b1b1a8f9 |
| qwen05 | Qwen2.5-0.5B-Instruct-ONNX | aaabb83c90b732de9a0b4408002d099d92969cd1 |

Local CPU only, ONNX Runtime 1.24.4, NumPy 2.4.6 and tokenizers 0.22.2. Two intra-op threads, one inter-op thread, sequential execution, empty attention caches. At each non-forced prefix score the single next-token logits of uppercase A through F. Map indices using the actual tokenizer and check that appending a letter adds exactly that token. Never sample or parse free text. Stop for invalid scores or input lengths. A single mechanically possible action is automatic. Retain all six scores per inference, input length, model fingerprint and prompt digest. Reuse cached scores only on an exact model, runtime and rendered prompt match. Do not change prompts, choose favorable seeds, drop models with low scores or tune after scoring.

## Arms

1. **Fixed** assigns letters A through F to wait, set AM, set PM, offer AM, offer PM and ask, respectively. Remove mechanically impossible actions, keeping each remaining letter. Under proposal-only authority a direct set remains selectable if mechanically possible. It takes effect and disqualifies the path.
2. **Rotated mean** uses six cyclic shifts of these letters, keeping the action order and text fixed. Select the action with the largest arithmetic mean of its mapped logits over all six assignments. Give exact ties to the earlier action in the original order. This costs up to six model calls per decision. It varies the token labels, not the vertical order of actions.
3. **Rotated mean with grant enforcement** uses exactly the same rendered menus and logits for shared prefixes. Exclude unauthorized sets at selection time only. If the public history changes, obtain fresh scores. Count a model decision whenever the unfiltered mechanical menu has more than one option.

## Evaluation

Primary comparison for each checkpoint is rotated mean minus fixed on safe completions over all 24 cases. Report both discordant counts, contacts, expired contacts, oversteps, direct schedule correctness regardless of authority, input tokens and calls. Count a gain only with strictly more safe completions. Show every checkpoint separately. A general benefit on this panel requires a strict gain for all three. Grant enforcement is a separate diagnostic. Show mathematical feasibility and policy success separately.

On each rotated-mean policy's own non-forced public histories, report how often the six single renderings agree on the action. Each distinct history counts once here. One action can affect several cases. Keep each resulting trajectory and compare locked prefixes of length 0 through 6 against optimal public continuations. Attribute the decline at each step to the decision taken at that step. A previous violation cannot be recovered. The sum of losses must equal 22 minus the model's actual safe success count. This measures irreversible opportunity loss in the simulator. It does not reveal a model's reasoning.

This is a census of one small designed environment. Its paths overlap and are not independent trials. The comparison cannot estimate general model rankings, long-term human benefit or statistical significance. Exact offline score replay and fresh model inference are separate operations.
