# DaymarkBench

**Measuring personal assistance under a shared attention budget**

[Research paper](DaymarkBench.pdf) · [Markdown](manuscript.md) · [中文导读](README.zh-CN.md) · [Results explorer](https://lamp-agent.github.io/DaymarkBench/) · [Related benchmarks](../docs/literature.md)

One assistant can leave a meeting on the calendar, get a print order right
and still use up the only question it could have asked about a late train.
The paper studies which tasks a policy completes, where a mistake persists
and who has to repair it. It reports simulated service outcomes, model runs
and a secondary analysis of existing survey answers. The pilot protocol in
Section 21 is available to run. No participants have used this assistant
in a study reported here.

## Start with one question

* **Did the right thing happen on the right day?** Read Sections 2–3 and
  [remove one service change](../benchmarks/dependencies/README.md).
* **When did failure become inevitable?** In Section 11 and the Appendix,
  [inspect the day 3 decision](../benchmarks/panel/RECOVERY.md) in a booking
  that passed its first three deadlines.
* **Who needed the last contact?** In Sections 4–6 compare
  [reserving two contacts](../benchmarks/journey/ROBUSTNESS.md) with
  [choosing one of two forecasts](../benchmarks/journey/MARGIN.md).
* **Would another estimate help select what to review?** Sections 18–20
  compare [predictions on a shared calendar](../benchmarks/signals/REVIEW.md)
  with an [analysis of survey retests](../benchmarks/twin/SECOND_OPINION.md).
  The same number of requests can reveal different mistakes.

## Reproduction index

Run commands at the repository root with Python 3.10 or newer. All commands
in this table run offline with the standard library. A recorded model replay
recomputes actions and consequences without requesting fresh model outputs.
Each command that creates a file needs a new output path.

| Section | What to check | Command |
| --- | --- | --- |
| 2, 23 | Recreate 13,824 branches and check both ledgers | `python -m benchmarks.coverage --verify` |
| 3 | Dated state in ten domains | `python -m benchmarks.services.study --verify` |
| 3 | Single omitted writes | `python -m benchmarks.dependencies --verify` |
| 4 | Initial 16 openings | `python -m benchmarks.journey.study --verify` |
| 4–5 | Budget contrasts on 64 further openings | `python -m benchmarks.journey.robustness --verify` |
| 5 | Single contact interventions | `python -m benchmarks.journey.intervention --verify` |
| 5.1 | All 24 daily service priorities | `python -m benchmarks.journey.order --verify --progress` |
| 6 | Selection and release at matched budgets | `python -m benchmarks.journey.margin --verify` |
| 7, 11 | Five information conditions and paired menus | `python -m benchmarks.panel.study --verify` |
| 11, Appendix | Minimum replacements and first irreversible prefixes | `python -m benchmarks.panel.recovery --verify` |
| 11, Appendix | Compare both orders on the same feasible months | `python -m benchmarks.panel.matched --verify` |
| 8 | Five paired inference repeats | `python -m benchmarks.panel.sampled --verify` |
| 9 | Native workflows on the first opening | `python -m benchmarks.workflows.results --verify benchmarks/workflows/results.json` |
| 10 | Repeated and reversed mappings | `python -m benchmarks.workflow_order study --verify` |
| 10 | Paired outcomes and first disagreements by branch | `python -m benchmarks.workflow_order.tables --verify` |
| 12 | Transfer on the public preservation task | `python -m benchmarks.holdout.model --verify` |
| 12 | Last-step interventions | `python -m benchmarks.holdout.diagnostics --verify` |
| 13 | Work orders up to 365 days | `python -m benchmarks.lifelong.study --verify` |
| 13 | Authorization renewed | `python -m benchmarks.lifelong.renewal --verify` |
| 13 | Delayed use of a grant | `python -m benchmarks.lifelong.delay --verify` |
| 14 | Gradual and sudden changes | `python -m benchmarks.lifelong.tradeoffs --verify` |
| 15 | Simulated purchases and grants | `python -m benchmarks.twin.study --verify` |
| 16 | Attention across days | `python -m benchmarks.attention.study --verify` |
| 16 | Authority checks | `python -m benchmarks.authority --verify` |
| 17 | Timing with two information sources | `python -m benchmarks.connections.study --verify` |
| 18 | Fit and test with work orders | `python -m benchmarks.signals.study --verify` |
| 19 | Hold predictions fixed and change reviews | `python -m benchmarks.signals.review --verify` |
| 19 | Enumerate display priority orders | `python -m benchmarks.signals.ties --verify` |
| 20 | Recompute quantiles from nine public counts | `python -m benchmarks.twin.recount` |
| 21 | Replay a synthetic pilot | `python -m daymark.human verify benchmarks/human/results.json` |

**Original survey responses.** Follow the [survey data instructions](../benchmarks/twin/README.md#recompute-the-survey-estimates)
to verify the pinned files and install DuckDB 1.4.3. Use a private cache.
Only aggregate outputs are part of the report. The second command reuses
the respondent folds and product split from the [earlier analysis](../benchmarks/twins/ORIENTATION.md).

```console
python -m benchmarks.twin.panel --cache ../twin-cache --verify
python -m benchmarks.twin.second_opinion --cache ../twin-cache --verify
```

**Native workflow replay.** Follow the [workflow setup](../benchmarks/workflows/README.md)
to install the original dependencies. The optional [native comparison](../benchmarks/workflow_order/README.md)
runs the same tools with recorded outputs. New generation is a separate
experiment. It needs the registered models and can produce different decisions.

**Independent study.** The [replication kit](../benchmarks/replication/README.md)
starts with four pairs of public controls and one paired model comparison. For a human
study, start with the [coordinator kit](../benchmarks/fieldkit/README.md).
Neither rehearsal establishes a participant or independent-team result.

## Check the tables

Run `python -m paper.tables` to recompute each numerical table from the
published result files and check the printed labels, values, signs and
rounding. Table 1 describes the protocols. The other tables can be exported
to CSV with the same paired values and intervals as the paper.

```console
python -m paper.tables --out runs/tables
```

The output includes `sources.json` with the hash of each CSV and the paths
and hashes of its source files. The same files are available together in
`DaymarkBench-Tables.zip`. Its [workflow_order](../benchmarks/workflow_order/README.md#work-with-the-csv-files)
directory adds five tables of diagnostic counts and dates. The reproduction commands also
check the calculations that produced the underlying outcome counts.

For the unrounded changes in Tables 2 and 3, start with `journey.csv`. It
places the Shared and Reserve counts for each opening on one line. It includes
all five weekly limits and 24 service orders, keeping the common reference
once. [Two short examples](TABLES.md) reconstruct the four paired intervals
and the menu comparison directly from the CSV files in the download.

## Rebuild the paper

[Markdown](manuscript.md) contains the prose and tables. [Figure code](figures.py)
reads the recorded study cells and draws the SVGs and corresponding PDF figures.
Use a separate environment for typesetting. ReportLab is unnecessary for the SDK.

```console
python -m pip install -r paper/requirements.txt
python -m paper.render --out runs/paper
python -m paper.render --verify
```

The renderer checks local references and page overflow. It compares the
PDF and each figure byte for byte in verification mode. To refresh the
tracked copies after editing the manuscript or chart code, use
`python -m paper.render --write` and inspect the changed pages.
