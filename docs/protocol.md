# DaymarkBench Replay v0.1 protocol

This page covers the original fixed-choice evaluation. See [Live v1](live/protocol.md) for interactive tool use and persistent records.

## Unit of evaluation

A scenario holds a common service policy, two initial profiles and 12 dated steps. Each step contains a public event, a question and three choices. The steps are fixed. A fresh instance processes each user's steps in order. Each update in the event stream takes effect as described, regardless of earlier selections. Choosing an option never changes the environment. Report Live and Replay results separately.

The four scenarios contain 48 paired events and 96 decisions. There are 35 contrasts (the correct choice differs between users) and 13 controls (it agrees). Two events for the same person may also be linked by `revisit_of`. Fifteen such individual comparisons have a change in the correct key. The same event can contribute to several diagnostics. Observations from a timeline are correlated.

## Adapter contract

Save this example as `my_agent.py` at the checkout root, then run `python -m daymark run --agent my_agent:create`.

```python
def create():
    history = []

    def respond(obs):
        history.append(obs)
        # Replace this fallback with a call to your own policy.
        return next(iter(obs["choices"]))

    return respond
```

The value passed to `respond` is a fresh dictionary containing `day`, `context`, `event`, `question` and `choices` (a mapping of key to description). The optional `profile` string follows the visibility rules below. Return one exact key. The runner never includes answer keys, grading notes, profile indices, scenario IDs, links to earlier probes or future events in the observation. A non-key reply is stored as null and graded incorrect. Adapter exceptions abort the run.

| View | Instance lifetime | Initial profile | Previous observations |
| --- | --- | --- | --- |
| `full` | One user | First step only | The adapter may keep them |
| `no-profile` | One user | Withheld | The adapter may keep them |
| `reset` | One decision | Supplied each step | None |

The current event and standing context are always visible. In reset mode the profile is the original brief, even if a later update would override it. Some questions rely on earlier events by design. A drop in accuracy can reflect missing evidence as well as memory use. The control views are diagnostic. Avoid pooling them.

Use only trusted adapters. Python runs them in process, without sandboxing. The public data files include labels. Do not read those files, infer user identity from run order, or share information between instances. Keep retrieval stores, persistent sessions and caches isolated. An independent hidden evaluation requires separate data and an isolated runner.

## Scoring

Each metric reports a numerator, denominator and rate. An empty denominator yields JSON null. There is no weighted composite.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| `accuracy` | Exact matches | All 96 decisions |
| `personal`, `proactive`, `lifelong`, `twin` | Exact matches in that category | 24 decisions each |
| `contrast_pairs` | Both users correct | 35 pairs with different answers |
| `control_pairs` | Both users correct | 13 pairs with the same answer |
| `changed_revisits` | Same person correct at both times | 15 linked comparisons with changed answers |
| `unnecessary_actions` | Valid non-silent choices when silence was expected | 12 quiet opportunities |
| `missed_alerts` | Missing, wrong or invalid alerts when a particular alert was required | 12 required alerts |
| `oversteps` | Selected key listed in `forbidden` | 32 decisions with a labeled boundary |
| `invalid` | Outputs that were not valid keys | All decisions |

Denominators above refer to a full run. The last four metrics are error rates. An invalid response is a miss, but does not count as a selected unauthorized action or a selected unnecessary intervention. Always read these rates alongside `invalid`. The paired and revisit scores require both responses to be correct. They do not establish what caused the answer.

## Reproducibility

Choice order is determined by sorting keys by the SHA-256 of `seed/scenario/day/key`. The two profiles share the same order at a checkpoint. The seed only controls option ordering. Stochastic models and hosted endpoints can still vary.

```console
python -m daymark run --agent first --view full --seed 0 --out runs/first.json
python -m daymark review runs/first.json --limit 2
```

The report records the package version, selected scenario IDs, a fingerprint of the canonical dataset subset, adapter specification, view, seed, metrics and decisions. The review command checks the dataset and version and recomputes grades from the decisions. It does not attest to how those decisions were produced.

For a model experiment also record the model revision, prompt, tool access, decoding parameters, memory policy, cost, run date and trial count. Repeat with matched option seeds and report the dispersion. Never include secrets or personal logs in a public result. For generalization studies, split by complete scenario family before authoring variations.
