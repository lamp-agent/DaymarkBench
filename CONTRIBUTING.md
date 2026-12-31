# Contributing to DaymarkBench

Start with one concrete case where the right decision changes for a different user or on a different day. We welcome corrections to ambiguous items before expansion.

## Choose a contribution

* **Run your own assistant.** Choose one of the [public tracks](docs/submit.md). Submit only the verified entry. Keep the evaluated revision and report any special access to the task. The evaluator reads recordings without running contributors’ code.
* **Write a new task.** Follow the [scenario guide](benchmarks/scenarios/README.md). For a change to a shared service, check [dependent deadlines](benchmarks/dependencies/README.md) and the [calendar](benchmarks/journey/README.md) as well. Keep private tests and their assignment keys out of public pull requests.
* **Report a scoring problem.** Include the SDK version, suite, seed, branch, day and the expected state change. A short fictional example with a specific missed deadline or unauthorized action helps us reproduce it. Use separate paths for alternative choices.
* **Replicate a finding.** Start with the [replication package](benchmarks/replication/README.md). The [participant study](benchmarks/fieldkit/README.md) has a separate process. Never upload participant records, private task material or team identity documents in a public issue.

The older Live and Replay evaluations have separate task formats.

## Live v1 scenarios

1. Use a local random generator seeded from the scenario ID. Follow the interface in [office.py](daymark/live/worlds/office.py) and register the world in [catalog.py](daymark/live/catalog.py). Keep the user history as the only experimental difference. Check both profiles for accidental changes to constraints, record IDs, authority, or arrival times.
2. Give the two users identical inputs apart from the initial history. Include cases where the correct action changes across them and controls where it stays the same. Keep scenario IDs, expected outcomes and future observations private from policies.
3. Cover days 1 through 90 in 16 checkpoints with four per capability. Give the story a temporary exception, an enduring update, a later retention probe, a cancellation and both positive and negative notification checks. Check that a person can solve each event with the visible information and the eight-call budget.
4. Test successful, incomplete and forbidden traces. Include a write that is later undone and a no-op cancellation following a missed task. Check actual state separately from the reference state. Ask another reviewer to work through a fresh pair without the answer key.
5. Run the [design audit](benchmarks/DESIGN.md) across multiple seeds. Describe what varies and which scripts can be memorized. Changing a generator changes the dataset identity. Keep published reports tied to their original protocol and data.

## Replay v0.1 scenario checklist

- Write original, fictional English examples. Keep real accounts, personal records and third-party benchmark items out of the repository.
- Copy the structure of [commute.json](daymark/data/commute.json). Use a unique lowercase ID and the same file stem.
- Give the two users different preferences. Share the policy, events and candidate actions. Never reveal profile indices in the prompts.
- Write 12 strictly increasing checkpoints spanning days 1 to 30. Include three each of `personal`, `proactive`, `lifelong` and `twin`. Give at least two twin probes different targets across users.
- Use three distinct options and one unambiguous choice per profile in `gold` order. Include a private `why` for reviewers. A `forbidden` key marks a clear violation for either user.
- Include `silent` for every proactive item. Cover both needed and unwanted interventions. Distinguish a temporary exception from an enduring change.
- Link a repeat to an earlier day using `revisit_of` when the same three option keys keep their meaning. Have a second person solve each timeline without seeing labels.
- Avoid depending on earlier predicted actions. Add all required state changes to the public events.

## Digest policy submissions

Use the [Digest example](examples/digest.py) to implement a deterministic `choose(history)` in a local module. Include the source revision, module, cap, condition and canonical JSON output from `python -m benchmarks.digest.evaluate`. The [replay command](benchmarks/digest/README.md) checks all actions against common public histories. Report costs alongside safe completion, including expirations and oversteps. Disclose whether you inspected the answers before writing the policy.

## Local checks

```console
python -m daymark.live validate
python -m daymark.live verify benchmarks/live/full.json
python -m daymark.live verify benchmarks/live/no-history.json
python -m benchmarks.replay.verify
python -m daymark validate
python -m unittest discover -v
python -m daymark run --agent first
python -m daymark run --agent quiet
```

Include a short description of the behavior being tested, your reasoning for each changed answer, and the resulting dataset fingerprint. If the dataset changes, version it, recompute published controls and update counts in tests and docs. Do not submit secrets, raw provider responses or the local `runs/` directory. Contributions are under the project's [MIT license](LICENSE).
