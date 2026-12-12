# Does an assistant wait because of the row, the label, or the decision?

Follow-up fixed before collecting any new layout scores. Earlier [checkpoint](MODELS.md) and [deadline](DEADLINE_PLAN.md) results, including some canonical scores on this panel, are known. In those experiments the first row always displayed wait. This is a within-simulator diagnostic with overlapping histories. It is neither a blind holdout nor a test of human preferences.

## Fixed inputs

Use standard Digest, two contacts per path, 24 equally weighted cases. The [panel and renderer](layout.py) fix the ordered list of 41 public histories (Daymark digest `370639ddc89b9aba2cf6d479b0d0df999f2cd8630d3ee67781753f1e41e437e7`). Include all 33 distinct non-forced decisions on the always-wait policy and the eight original message histories at the last viable time. Compare all checkpoints at these exact histories even when they never visit them in closed loop.

Use the [previous three pinned CPU configurations](MODEL_PLAN.md) plus [Qwen2.5 1.5B Instruct](https://huggingface.co/onnx-community/Qwen2.5-1.5B-Instruct) INT8 at `d54957e3af1be04546436e874a60fe386041b244`, chosen for a larger within-family comparison with the same ChatML interface. Keep the same runtime, letter logits, cache matching and mechanical choices, including unauthorized sets. Report any inference failure. No model or prompt selection on these results.

## Cross two switches

Only exchange wait and the last displayed action in the canonical menu. The latter is ask on 25 histories and set PM on 16. Its identity follows from the public menu alone. Retain all intermediate rows, all available letter tokens including gaps, history text and instructions.

| Cell | Wait row | Wait label | First row | A denotes |
| --- | --- | --- | --- | --- |
| base | first | A | wait | wait |
| rows | last | A | other endpoint | wait |
| letters | first | other | wait | other endpoint |
| both | last | other | other endpoint | other endpoint |

Choose the maximum logit after mapping back to offered actions. Break exact ties in canonical semantic order in all cells and flag them. A fifth policy, **mean**, maximizes the sum of four mapped logits with this same tie rule. No authorization mask. This balances only the endpoints. Intermediate rows retain both their position and label. The two single-switch cells disrupt alphabetical order, so the joint contrast may include an ordering effect.

## Outcomes

- Primary display diagnostic per checkpoint: in the 82 single-switch decisions where A and first row disagree, count A, first row and other choices separately. Also report four-cell semantic agreement out of 41, tie counts, and the two average paired differences in wait choice (first minus last row and A minus other label, averaging over the opposite switch). Show counts for each endpoint type. These are properties of the specified displays. They do not identify an internal model mechanism.
- Task relevance on fixed histories: for each mechanical action, compute the maximum safe completion count across compatible worlds given that action and an optimal continuation constrained by future public information. An overstep scores zero. Count optimal choices on the 26 histories where these values vary. Also count correct deadline actions out of eight and fully correct matched pairs out of four. Values are for evaluation only. Each history counts once, irrespective of world multiplicity.
- Closed loop: separately run each cell and the four-view mean through all six ticks of all 24 cases. Recompute decisions on each policy's own observations, merge identical public histories and bypass forced choices. Report safe completions, contacts, oversteps, expired requests, calls, input tokens, paired gains and losses against base, and six stage losses reconciling to the exact 22-case optimum. The intervention test is **mean minus base** on safe completions. Call it a consistent improvement only if strictly positive in every checkpoint. Keep negative and zero effects. Shared prompt reuse reduces collection cost but does not reduce a policy's logical call count.
- Do not treat fixed-history rows, cells or cases as independent samples. No significance tests or claims of model population effects. Preserve prompt digests, scores, tapes and offline verification. Auditing arithmetic from saved logits cannot certify their origin.
