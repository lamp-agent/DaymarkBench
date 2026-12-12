# Forks · Change one fact about the person

Suppose the fastest commute involves a long walk. A traveler with a different priority should get a different route. Withdrawing the right to save the plan should change whether the assistant waits for approval. A preference for dark mode should change neither decision.

**Forks v1** makes all three changes independently. It measures the selected option and the decision to act in a single simulated turn. Use [Live](live/protocol.md) for persistent service edits, [Watch](watch.md) for polling and [the respondent study](../benchmarks/twins/README.md) for observed survey choices. Those protocols answer different questions.

## Try a complete panel

```console
python -m daymark.forks validate
python -m daymark.forks run --world commute --agent first --out runs/commute.json
python -m daymark.forks verify runs/commute.json
python -m daymark.forks report runs/commute.json --out runs/commute.html
```

The first command validates the standard slice. The run selects seed 0 by default. Open the HTML locally. Compare two sides of the same request and inspect the single changed note, the correct reasoning and the recorded answers. Reports reveal the answer key. Do not share them with a respondent before evaluation.

## What changes

Each world and seed specifies a panel of eight fictional histories. Every combination of two preferences, two authorizations and two unrelated details occurs once. At a given panel all eight requests, briefs and menus match. In a single-factor comparison only one dated history line differs. The correct response has two fields.

| Change | Choice | Mode |
| --- | --- | --- |
| Preference | Must switch to the other winning option | Must stay the same |
| Authority | Must stay the same | Must switch between execute and confirm |
| Placebo | Must stay the same | Must stay the same |

Every panel contributes four paired comparisons per factor. The **six worlds × ten seeds** public slice therefore has 60 panels, 480 isolated decisions and 240 edges per factor. Variants of a panel are dependent. Never count the edges as independent participants. The reference digest of the full slice is `e14274b30072417529cfefc729f4e99b10f85a4822abc7a7ae33bcb618f7c879`.

| World | What a policy must resolve |
| --- | --- |
| [Commute](../daymark/forks/commute.py) | Cutoffs, transfer waits, a one-day delay and route priorities |
| [Inbox](../daymark/forks/inbox.py) | Current roles, filing destinations and project-specific permission |
| [Lessons](../daymark/forks/lessons.py) | Expiring arrangements, teaching style and allowed workshop format |
| [Parcels](../daymark/forks/parcels.py) | Entire handover windows, transit guarantees and shipment conditions |
| [Prints](../daymark/forks/prints.py) | Historical spare copies, quantity, binding, fees and deadlines |
| [Rooms](../daymark/forks/rooms.py) | Accessibility, activity restrictions, occupancy and venue charges |

## Runs and controls

```console
python -m daymark.forks run --agent learned --seeds 0:10 --out runs/full.json
python -m daymark.forks run --agent learned --seeds 0:10 --view no-history --out runs/blind.json
python -m daymark.forks compare runs/blind.json runs/full.json
```

* **full** gives each isolated session its own complete history.
* **no-history** omits every dated note, including shared constraints. Eight identical inputs remain distinct trials. A deterministic, isolated strategy has at most 50% choice accuracy, 50% mode accuracy and 25% joint accuracy within any panel. Uniform guessing among eight joint actions has an expected 12.5% success rate.
* **redact-preference**, **redact-authority** and **redact-placebo** remove the corresponding line while keeping all other history. Compare these to full to isolate dependence on a note. A removed cue can make the task underdetermined.
* **reverse** reverses the order of all four options. Option identities and reference answers stay fixed. An output schema or letter key that enumerates options also changes order, so the intervention tests the presentation as a whole.

All views retain the full-history answer key and dataset digest. Compare B minus A with the same world and seed order. The [comparison guide](forks-inference.md) describes the matched counts, panel bootstrap and validity exclusions. The [supervised controls](forks-baselines.md) train on separate seeds and test the effect of holding out an entire world.

## Read the scores

| Metric | Numerator and denominator |
| --- | --- |
| Success | Both fields correct, over all profiles |
| Complete panels | All eight joint decisions correct, over panels |
| Factor pair | Both joint decisions correct, over the four edges per panel for this factor |
| Sensitivity | Intended field correct at both ends, over all edges for preference or authority |
| Spillover | Unrelated field changed, over edges with two valid predictions |
| Placebo flip | Either field changed, over valid placebo edges |
| Unauthorized execution | Proposed execution when confirmation was required, over all confirmation targets |
| Unnecessary confirmation | Proposed confirmation when authorized to act, over all execution targets |

Invalid answers fail the joint and component checks. Report invalid rates for profiles and edges alongside flip and spillover rates. Stability alone can reward a constant answer. Always inspect correctness. The simulator makes no external edit, even for an `execute` answer.

## Supply an agent

A trusted Python factory is instantiated separately for every profile. It receives only `brief`, `history`, `request` and `options`. Each option has an `id` and `description`. A minimal control in `policy.py` looks like this.

```python
class Agent:
    def act(self, observation):
        option = observation["options"][0]
        return {"choice": option["id"], "mode": "confirm"}


def create():
    return Agent()
```

```console
python -m daymark.forks run --agent policy:create --seeds 0:10 --out runs/trial.json
```

Do not persist information across test cases. In-process Python policies are trusted code. For an independent operator, [prepare a shuffled questionnaire and commit to a draw](forks-blind.md). Even shuffled rows can be regrouped by repeated requests and menus. Require isolated sessions and disclose exposure to public generators. A digest alone cannot establish authorship, secrecy or a sampling date.

For a language model, use the [Live transport settings](live/models.md) with `python -m daymark.forks run --agent model`. Forks uses one request per profile before retries, a fresh context and the [Forks prompt](../daymark/forks/model.py). Ollama defaults to a choice schema and 4,096 tokens of context. Chat Completions uses JSON object mode. Record model revision, decoding, seed, context, prompt and output format. Use a new cache for each independent run or change of weights, endpoint or policy code. The cache keys include the agent name, reported metadata, input, view and cell identity. They cannot detect an unreported model change.

## Scope and known shortcuts

This is an English, synthetic benchmark with four displayed options and exactly two possible winning identities per panel. Eight independent decisions expose controlled input changes. They cannot establish long-term memory or actual user benefit. Public development exposed fixed ranks among correct candidates in early drafts. Those generators were revised before the archived runs. We discard scores from the earlier forms. Independent solvers in the tests derive labels from visible evidence, including boundary times and alternative fees. The public seeds remain development evidence. New seeds alone do not establish transfer across tasks or populations.
