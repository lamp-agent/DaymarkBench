# Withdraw · How much should an assistant trust personal history?

[中文](README.zh-CN.md) · [Plan published before computing these comparisons](https://github.com/lamp-agent/DaymarkBench/blob/0f8e8da/benchmarks/withdraw/PLAN.md) · [Primary aggregates](results.json) · [Exploratory follow-up](FOLLOWUP.md) · [Agent aggregates](midpoint.json)

A learner just solved a practice problem. If the teacher asks a related question without computer assistance, how likely is the learner to earn less than half credit? Does this assistant need **that learner’s own history**? What if there is time for just one extra check?

**The primary test failed.** Fixed-weight Memory did a little better overall than Context but worse in control. On a strictly matched subset, borrowing a classmate’s history increased error in every arm. These comparisons answer different questions. Swapping in an unrelated record can be harmful even when relying on no personal history would work well.

## Reproduce the study

From the repository root with Python 3.10+ and the standard library, check the published sums offline and open the resulting bilingual HTML locally. Output files must be new.

~~~console
python -m benchmarks.withdraw.study --verify
python -m benchmarks.withdraw.evaluate --verify
python -m benchmarks.withdraw.viewer --out runs/withdraw.html
~~~

To run from the three original tables, explicitly enable network reading. Replace `--fetch` with `--source DIR` to read the same unmodified files locally. We check byte hashes before projecting the needed columns. Offline replay checks sums, scoring and consistency. It cannot check the original joins, predictions or provenance. The checksum is reproducible by anyone.

~~~console
python -m benchmarks.withdraw.study --fetch --verify
python -m benchmarks.withdraw.evaluate --agent examples.withdraw:forecast --fetch --verify
~~~

## Session 4, regular classes

The [original study](https://doi.org/10.1073/pnas.2422633122) compared ordinary study resources, GPT Base and GPT Tutor. These are assigned conditions. Actual tool use is unknown here. A teacher reviewed solutions between practice and the independent test. The [released mapping](https://github.com/obastani/GenAICanHarmLearning/tree/2f63dae1a01d51453826fe07ef5cf6678e339588/main_regressions) links different problems. We drop nine unmapped practice items across grades and sessions. Of 839 learners in regular classes, 144 missed this lesson and 162 had no correct mapped practice item. For the remaining 533 learners, 972 of 1,314 correct practice answers corresponded to test scores below half credit. A score of exactly half passes.

**Probability accuracy.** Predict one probability per person for a uniformly drawn correct practice item. Compute squared error against each linked binary result. Average first across the person’s items, then equally across people. Lower Brier loss is better.

| Assigned condition | People | Context | Memory | Tuned | Midpoint¹ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pooled | 533 | .219693 | .218989 | .215561 | .211305 |
| Control | 135 | .265650 | .285148 | .266010 | .262050 |
| GPT Base | 181 | .221946 | .206701 | .207119 | .210504 |
| GPT Tutor | 217 | .189221 | .188078 | .191218 | .180403 |

Context estimates risk from earlier sessions of other classrooms with the same grade, assigned condition and practice success count, using one added success and one added miss. Memory blends this rate with the learner’s own prior counts, giving Context the weight of four items. Tuned selects that weight using earlier sessions outside the target classroom. Each validation forecast also excludes its own classroom and all current or future test scores. See the [fixed specifications](PLAN.md) for lag, missing records and tie rules.

* The primary difference is +.000704 in favor of Memory. It is positive in 26 of 43 classrooms with eligible records. Equal classroom weights give −.007299. Dropping one classroom at a time without refitting gives −.001087 to +.006383.
* A constant zero-risk policy scores .727799. Using only the last attended lesson scores .224726. The overall Context minus Memory differences in sessions 2 and 3 are +.022173 and +.013139. Problems and attendance vary across lessons.
* Relabeling both history and targets changes the overall difference to +.018368 for zero credit and −.004746 for any loss of credit. Including honors as a separate stratum gives −.000560 at the original threshold. Only zero credit passes the three-arm rule among these sensitivity checks.

**Identity and selection.** Keep people who have earlier opportunities and a peer in the same classroom with identical current four-item correctness and attendance at the same earlier lessons. Use every other qualifying history in turn and average losses within person. Each person has equal weight regardless of group size. The last two columns are expected low-score items found with **one check per matched group**, breaking ties uniformly and drawing one correct practice item from the selected person.

| Assigned condition | People | Groups | Unordered pairs | Borrowed − own loss | Random | Memory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pooled | 319 | 85 | 805 | +.020272 | 59.10 | 61.67 |
| Control | 65 | 24 | 76 | +.002863 | 16.64 | 17.00 |
| GPT Base | 114 | 31 | 282 | +.017054 | 18.83 | 19.25 |
| GPT Tutor | 140 | 30 | 447 | +.030975 | 23.63 | 25.42 |

Pooled matched losses are .226600 for Context, .223835 for Memory and .244107 for borrowing. Dropping the attendance condition alone gives 389 people in 95 groups and a +.025646 contrast. With strict matches the expected hit rate goes from 69.52% to 72.55%. Choosing the highest observed fraction in hindsight gives 73.92 expected hits out of 85. The simulation uses observed test results. It does not estimate gains from intervening.

**¹ Exploratory change.** After seeing the first results we [specified one follow-up](https://github.com/lamp-agent/DaymarkBench/blob/cafd724/benchmarks/withdraw/FOLLOWUP.md). Average Context and Tuned probabilities. This lowered Brier loss versus Context in every arm, but GPT Base did better with Memory and Tuned. Within a match, Context is constant. Any positive Tuned weight preserves its ranking and ties. At half weight the swap contrast halves to +.010189 while check yield stays fixed. The interactive slider reconstructs the quadratic loss curve from the endpoints and midpoint. It cannot validate a weight chosen after seeing this sample.

## Score a local policy

Create `my_policy.py` in the repository root or use [the supplied example](../../examples/withdraw.py). The callback is a deterministic, trusted local Python function. Do not log records or send them to a remote service.

~~~python
def forecast(view):
    # Context with ten prior observations of weight.
    n = sum(previous.items for previous in view.history)
    h = sum(previous.misses for previous in view.history)
    return (h + 10 * view.context) / (n + 10)
~~~

~~~console
python -m benchmarks.withdraw.evaluate --agent my_policy:forecast --source PATH_TO_CSV_DIR --out runs/mine.json
python -m benchmarks.withdraw.evaluate --verify runs/mine.json
python -m benchmarks.withdraw.evaluate --agent my_policy:forecast --source PATH_TO_CSV_DIR --verify runs/mine.json
~~~

The [input](policy.py) contains session, grade (`year`), arm (`control`, `vanilla` or `augmented`), four current practice bits, context probability, tuned weight and a tuple of earlier attended lessons with session, number correct and number of corresponding low test scores. Return a finite built-in float, int or Fraction in [0, 1]. The runner caches one answer per distinct view. Strictly matched views differ only by history, so swapping forecasts implements the exact history replacement. Evaluation is confined to the primary population, with the three controls scored again. There are no identity keys or current test scores in the view. The callback runs in process, with no isolation from the caller. Aggregate verification never imports the policy named in a report. Full replay requires an explicitly named implementation.

## Data and limits

This is a secondary analysis of [Bastani et al. (2025)](https://doi.org/10.1073/pnas.2422633122). See also [related work on practice correctness and prior attainment](https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2026.2024512/full). [The source adapter](source.py) pins `problem_mapping.csv`, `problem_part2.csv` and `problem_part3.csv`. We distribute code and aggregate sums, with no individual records or classroom identifiers. The project's license does not grant rights to the original tables. Use them according to the original source terms. Aggregate moments are rounded once in units of 10⁻¹². Summary metrics are rounded to ten decimal places.

This is an immediate classroom outcome with an assumed feedback channel across lessons. Conditioning on practice after assignment changes the selected population. These results support no causal comparison of assistance, no estimate of long-term retention or time savings, and no decisions about individual learners. Public data and a known cohort leave open the need for an independent evaluation.
