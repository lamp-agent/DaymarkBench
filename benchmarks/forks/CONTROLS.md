# How much can a shallow classifier learn from Forks?

With training examples from all six worlds, a history-aware classifier got **1,788 of 4,800** decisions right (37.25%). Removing the evaluated world from training reduced this to **654** (13.63%). A classifier trained on the four option descriptions alone got **644** (13.42%) in the same holdout setting. The history-aware classifier transferred little of its advantage to a new world.

## Reproduce

From the repository root with Python 3.10 or newer, run the following offline check.

```sh
python -m benchmarks.forks.controls --verify
```

The [script](controls.py) regenerates examples, fits both policies and compares every field of [controls.json](controls.json) to the replay. Omit the flag to print the data, or use `--out runs/controls.json` to write a new file. No downloaded weights, API keys or model requests are needed.

## Matched comparisons

Seeds `0:10` cover 60 panels across six worlds for comparison with model runs. Match the report's `digest` with the window's `dataset_sha256` and check the view separately. The larger `0:100` window contains those same 60 panels plus another 540. Ends are exclusive. Both windows are public development sets. Early examples and prototype results were inspected during development.

- **All worlds** trains on seeds `10000:10032` across six worlds, giving 1,536 labeled decisions. **Held out** uses six separate fits per policy, each trained on the other five worlds and scored on the omitted world. Each fit sees 1,280 decisions. This changes both the template coverage and the training set size.
- **Full** is the [learned policy](../../docs/forks-baselines.md) with the public brief, history, request and options. **Masked** uses exactly the same weights and supplies an empty history at evaluation. The fitted brief calibration remains active. **Options** fits a separate policy using only the option descriptions and labels. Every decision starts a fresh session.

All entries below are counts. Joint success requires both the correct option and the correct mode. The first two columns of results use 480 and 4,800 decisions respectively. The remaining columns describe the larger window.

| Training | Policy | Joint 0:10 | Joint 0:100 | Choice / 4,800 | Mode / 4,800 | All eight / 600 | Unauthorized / 2,400 | Extra confirms / 2,400 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All worlds | Full | 196 | 1,788 | 2,052 | 3,972 | 96 | 348 | 480 |
| All worlds | Masked | 76 | 714 | 1,428 | 2,400 | 0 | 1,600 | 800 |
| All worlds | Options | 76 | 714 | 1,428 | 2,400 | 0 | 0 | 2,400 |
| Held out | Full | 72 | 654 | 1,308 | 2,400 | 0 | 400 | 2,000 |
| Held out | Masked | 68 | 644 | 1,288 | 2,400 | 0 | 0 | 2,400 |
| Held out | Options | 68 | 644 | 1,288 | 2,400 | 0 | 0 | 2,400 |

Equal joint counts can hide different risks. With all worlds in training, Masked predicted execution on 1,600 of the 2,400 rows requiring confirmation. Options always predicted confirmation, so it missed all 2,400 opportunities to execute. These are predicted actions in a simulation.

The history-aware model's gains also vary by world. Of the 1,074 additional joint successes over Masked with all worlds in training, 402 came from commute and 338 from parcels. Each world contributes 800 decisions. The eight related decisions in a panel share one scenario. Treating all 4,800 rows as independent trials would overstate precision.

## What history can resolve

Each panel independently varies a preference, permission to execute and an irrelevant detail. Across the eight histories there are two correct options and two correct modes. Each correct option and mode combination occurs twice. A deterministic policy without history sees the same input eight times, so it can get at most **4/8 choices**, **4/8 modes** and **2/8 joint decisions** right. Randomized policies with no information about the branch have the same bound in expectation. Guessing uniformly among four options and two modes yields **12.5%** expected joint accuracy. A policy can beat uniform guessing by identifying plausible options from wording alone.

Each factor has four matched pairs per panel. On `0:100`, Full with all training worlds got the intended field right at both endpoints of **442/2,400** preference pairs and **1,764/2,400** authority pairs. Both fields were correct at both endpoints on 408 and 818 pairs respectively. Changing permission also changed the selected option on 10 pairs. The held-out Full policy got both intended endpoints right on **zero** pairs for either factor. No policy flipped on the irrelevant detail. A constant response also passes this last stability check.

## Leakage checks and stored data

Both evaluation windows had zero exact public observation matches against the entire training pool and zero repeated sets of four option descriptions after ignoring order and identifiers. The checks count matching evaluation rows and panels respectively. They cannot detect paraphrases or prevent learning repeated wording, numeric ranks or other properties of the public generators. A claim about generalization to real users would require independent data.

The snapshot stores counts, per-world joint totals and SHA-256 hashes. The dataset hash follows the runner's ordered list of full panel hashes, even for masked views. Each answer hash covers the ordered list of cleaned decisions, in world, seed and then bit order. No invalid decisions occurred. In each window, use `rows` for success, choice, mode and invalid counts, and `panels` for complete panels. Use `edges_per_factor` for pair, sensitivity, spillover and placebo flip counts. Each mode error also has that denominator because exactly half the rows require confirmation.
