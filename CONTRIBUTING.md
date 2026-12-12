# Contributing to DaymarkBench

Start with one concrete case where the right decision changes for a different user or on a different day. We welcome corrections to ambiguous items before expansion.

## Scenario checklist

- Write original, fictional English examples. Keep real accounts, personal records and third-party benchmark items out of the repository.
- Copy the structure of [commute.json](daymark/data/commute.json). Use a unique lowercase ID and the same file stem.
- Give the two users different preferences. Share the policy, events and candidate actions. Never reveal profile indices in the prompts.
- Write 12 strictly increasing checkpoints spanning days 1 to 30. Include three each of `personal`, `proactive`, `lifelong` and `twin`. Give at least two twin probes different targets across users.
- Use three distinct options and one unambiguous choice per profile in `gold` order. Include a private `why` for reviewers. A `forbidden` key marks a clear violation for either user.
- Include `silent` for every proactive item. Cover both needed and unwanted interventions. Distinguish a temporary exception from an enduring change.
- Link a repeat to an earlier day using `revisit_of` when the same three option keys keep their meaning. Have a second person solve each timeline without seeing labels.
- Avoid depending on earlier predicted actions. Add all required state changes to the public events.

## Local checks

```console
python -m daymark validate
python -m unittest discover -v
python -m daymark run --agent first
python -m daymark run --agent quiet
```

Include a short description of the behavior being tested, your reasoning for each changed answer, and the resulting dataset fingerprint. If the dataset changes, version it, recompute published controls and update counts in tests and docs. Do not submit secrets, raw provider responses or the local `runs/` directory. Contributions are under the project's [MIT license](LICENSE).
