# Do the same people save time and maintain quality?

[简体中文](README.zh-CN.md) · [First plan](https://github.com/lamp-agent/DaymarkBench/blob/0264f12/benchmarks/joint/PLAN.md) · [Follow-up plan](https://github.com/lamp-agent/DaymarkBench/blob/e890346/benchmarks/joint/TARGET_PLAN.md) · [Pairing results](results.json) · [Allocation results](targets.json)

In [Noy and Zhang's writing experiment](https://doi.org/10.1126/science.adh2586), professionals completed two assignments. Between them, some were randomly encouraged to try ChatGPT. Controls received Overleaf signup instructions. Professionals graded submissions blind to assignment. Actual use could occur in either arm. See the [authors' account of the design](https://economics.mit.edu/sites/default/files/inline-files/Noy_Zhang_1.pdf).

We used the [public replication materials](https://osf.io/xd7qw/) twice. We knew the published group effects before the first plan. We knew the first analysis before specifying the second. Both analyses concern the same short writing experiment. It did not involve DaymarkBench.

## Two better averages still leave a wide range

352 writers had both reported time and a grade for their second assignment. Within each occupation and second prompt version (12 cells), we computed the group means. Weighting each cell by its total number of writers, the encouragement arm reported **9.87 fewer minutes** and scored **0.79 points higher** on a 1–7 scale. Our unit is one writer. These estimates use a different specification from the paper's regression.

Each writer supplied only one outcome on that assignment. Keep the observed distributions fixed. Across all possible pairings of the two arms within cells, the share saving at least five reported minutes with no grade loss could be **12.53% to 84.94%**. The lower endpoint did not exceed the planned majority threshold. Dropping any single cell left 50% inside the range.

Imagine two control results of 24 minutes at grade 5 and 18 minutes at grade 4. The encouraged results are 18 minutes at grade 5 and 12 minutes at grade 4. Match equal grades and both save six minutes. Exchange the matches and one loses quality while the other saves no time. The averages remain unchanged. Try this example in the report.

| Clock required to show five minutes saved, with no grade loss | Minimum | Independent pairing | Maximum |
| --- | ---: | ---: | ---: |
| Self-reported | 12.53% | 47.58% | 84.94% |
| Submission page | 9.58% | 44.00% | 77.81% |
| Both on the same pair | 1.59% | 36.62% | 73.89% |
| Either on the same pair | 18.92% | 54.97% | 89.00% |

Each submission keeps its own time, elapsed page interval and grade. All 352 records above had both clocks. Independent pairing draws one observation from each arm independently in the same cell. It shows one possible assumption. The endpoints describe uncertainty about correspondence conditional on the empirical margins. They exclude sampling error and do not estimate individual causal effects. A page interval can include idle time and miss off-page effort.

### What does retaining the joint observation buy?

Bound speed and grade separately in each cell. For marginal intervals [a,b] and [c,d], the generic intersection bounds are max(0,a+c−1) and min(b,d). Aggregating these gives 1.54% to 90.32%. Requiring the comparisons to use the time and grade of the same submissions narrows the interval by **16.38 percentage points**.

In a cell with n controls and m encouraged writers, assign each side L = lcm(n,m) units of mass. Each control supplies L/n, each encouraged observation accepts L/m. Connect pairs satisfying the event. A maximum flow over these edges gives the largest attainable passing mass. Any remaining supply and demand can be joined only along failing edges, since a passing edge between them would permit more flow. An analogous maximization of failing mass gives the minimum passing mass. Each minimum cut also bounds every fractional solution. [The solver](transport.py) verifies both completed assignments and cut capacities. Fractional pairings are allowed. The endpoints are shares of mass, not observed counts of people.

We independently expanded each observation into equal units and solved the square assignment problem twice per cell. This second in-house calculation, with separate data cleaning, gave the same main endpoints, 1080785723/8625576960 and 7326326213/8625576960. An early check accidentally retained retries coded as `1.0`. Excluding that numeric code reconciled the two analyses. This is an internal cross-check. External replication remains open.

| Sensitivity check | Writers | Attainable range |
| --- | ---: | ---: |
| Keep low-slope graders | 354 | 14.25%–85.61% |
| Missing grades unfavorable to encouragement | 356 | 12.30%–83.72% |
| Missing grades favorable to encouragement | 356 | 13.30%–85.15% |
| Common prior-grade sample, by task | 351 | 12.13%–84.75% |
| Same sample, also split by first grade below 4 vs at least 4 | 351 | 20.80%–76.93% |

We imputed only missing grades with a recorded time, using opposite extremes 1 and 7 for the two arms and reversing them. Stratifying by first grade changes the empirical margins. With a ten-minute threshold, the main range becomes 4.92%–77.75%. That threshold could represent five extra unobserved minutes of overhead on top of the five-minute goal. We did not measure that overhead. [The archive](results.json) includes ten combinations of time and quality thresholds.

## If assistance is scarce, whom should we invite?

The follow-up considers a directly observed target on each submission, **grade at least 5 within 20 reported minutes**. For each task reserve as many invitations as there are first grades below 4. With 351 eligible writers and 160 invitations, always prioritizing those below 4 yielded estimated attainment of **18.17%**, compared with **22.69%** for a uniform random allocation within each task. The gap is **−4.52 percentage points**. The original experiment randomized encouragement. It did not deploy these two allocation policies.

Let p be the fraction below 4 within a task. In each first-grade group use the observed encouraged rate if invited and control rate otherwise. The priority rule assigns invitation probabilities (1,0) to the lower and higher groups, the uniform rule (p,p). The latter has the same expectation as a random draw of exactly the allotted number. The difference equals p(1−p) times the difference between the two groups' encouraged-minus-control contrasts. Weight by pooled task counts. The no-invitation and invite-all references gave 6.96% and 40.90% with different budgets.

| Minutes allowed | Minimum grade | Priority | Random | Difference in points |
| ---: | ---: | ---: | ---: | ---: |
| 15 | 4 | 19.03% | 24.32% | −5.28 |
| 15 | 5 | 10.29% | 15.51% | −5.22 |
| 20 | 4 | 30.68% | 35.14% | −4.45 |
| 20 | 5 | 18.17% | 22.69% | −4.52 |
| 25 | 4 | 41.67% | 44.40% | −2.73 |
| 25 | 5 | 23.68% | 27.18% | −3.50 |

Calculate contrasts before rounding. At the main target, priority led in four of 12 cells. Omitting one cell at a time gave pooled gaps from −5.90 to −3.42 points. The page-only gap was −3.87 points. Requiring both clocks gave −4.52 points. Adding one hypothetical pass and one failure per arm and prior-grade group with unchanged weights yielded −3.46 points. The planned positive-direction test failed.

Holding assignments and weights fixed, seven of the most influential opposing pass/fail toggles still leave −0.31 points. The eighth can bring the gap to +0.13 points. Each toggle has a fixed additive effect, so taking the largest available opposing changes first is optimal. This sensitivity test provides no evidence of actual grading errors.

**The smallest task, group and arm combination has one person.** The comparison is descriptive, with no population interval. It cannot justify reversing the policy. A hard target can conceal substantial improvements below the cutoff. Repeated effects, unwanted interruptions, onboarding, the cost of grading a prior document and longer-term rework remain unmeasured.

## Reproduction

Run from the source tree with Python 3.10+ and the standard library. Choose a fresh output filename.

```console
python -m benchmarks.joint.study --verify
python -m benchmarks.joint.targets --verify
python -m benchmarks.joint.viewer --lang en --out runs/joint.html
```

The first command re-solves the primary comparison and its two marginal graphs using capacities of classes with identical eligibility patterns. It also checks the aggregate arithmetic, cut sizes, sample flow, nested thresholds, intersections, and weighting of sensitivity results. The second recalculates the allocation results from group counts. Some groups are very small. No participant key, writing, individual time or individual grade is included. The viewer receives only summaries.

### Source reconstruction

Recomputing every eligibility edge and the grading pipeline requires the original files. Each command below reads them in memory and verifies six pinned SHA-256 values before parsing. No third-party code is executed. Offline aggregate replay alone cannot establish the mapping from source observations to eligible pairs.

```console
python -m benchmarks.joint.study --fetch --verify
python -m benchmarks.joint.targets --fetch --verify
```

Alternatively replace `--fetch` by `--source DIRECTORY` with [the six pinned names](source.py) in a separate local directory. These are [survey data](https://osf.io/download/dch8w/), [long grading table](https://osf.io/download/hdszk/), [initial checks](https://osf.io/download/m35kf/), [repeat checks](https://osf.io/download/3qcfb/), [cleaning script](https://osf.io/download/8e9ca/) and [July grading script](https://osf.io/download/xvfg5/). The scripts provide exclusion constants as text. We also consulted the [independent file manifest](https://github.com/lipengyu88/reach-of-treatment-effects/blob/6fc67575354057a798058020c233af407d888259/data/README.md). The original files include participant content. Keep them outside the repository. Code licensing here does not grant rights to redistribute those files.

* Use completed consenting surveys, the earliest entry per writer, six manual exclusions, initial quality checks and calendar-date order for participation in grading. This gives 453 writers. Remove the fixed-time incentive arm, leaving 359 in the linear and convex arms, 187 control and 172 encouraged.
* Exclude retry code 1, missing overall scores, the test key specified by the script and sessions after a grader's first task date. Do not infer that other test records are absent. For human submissions regress own grade on other graders' scores on the same work with an intercept. Remove slopes below 0.1 (23 of 118 graders). Use all remaining score rows, including repeated assessments, to calculate each submission's mean. We do not use a first-grade filter for the primary pairing analysis.
* Sum all four reported second-task components, retaining a recorded zero. Three times and six second grades are missing, with seven writers missing either. One additional writer lacks the first grade required for the follow-up. The 12 cells support all four combinations of prior group and assignment. The 160 lower first grades split 84 control and 76 encouraged, the other 191 split 102 and 89.
* When A is first, B is second. Otherwise A is second. The published cleaning script's `timepage2` conditional selects the first task. We use the actual second page interval divided by 60. This correction only affects our secondary page-clock checks. Missing page intervals are excluded, never treated as zeros.
* [Reuse the exact solver](transport.py) with a rectangular list of boolean comparisons, one row per control, one column per encouraged observation. For an equal-budget analysis of another authorized sample, [the allocation function](allocation.py) takes per-task counts `L0`, `L1`, `H0`, `H1`, each a pair of integers `[total, successes]`. L and H are pre-assignment groups, 0 and 1 denote the control and encouraged arms. These routines assume comparable outcomes and positive counts in the relevant arms. Do not treat repeated submissions by one person as independent participants.
