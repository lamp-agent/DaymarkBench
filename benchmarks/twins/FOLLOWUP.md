# Which records matter, and which should an assistant retrieve?

The [20-item experiment](ORIENTATION.md) found that relative score differences predict some of the observed reversals. Two later checks use the same cohort. Their analysis plans were committed after seeing the first result and before computing their respective scores. These are sensitivity analyses on previously studied data.

## Is buying more often enough?

A single fixed offset is a weak alternative. We gave the control **a different coefficient for each product**. It still only knows the mean of a person's 20 historical residuals, so it loses the information about which product received which response. This restriction preserves the original ridge penalty on the underlying 20 coefficients. See the [specification](https://github.com/lamp-agent/DaymarkBench/blob/0399497/benchmarks/twins/ROBUSTNESS_PLAN.md), [code](robustness.py) and [results](robustness.json).

| Check on the same 56,647 reversals | Mean only | Full vector | Difference in percentage points (95% interval) |
| --- | ---: | ---: | ---: |
| Direction of the difference in scores | 54.09% | 59.40% | +5.30 [4.14, 6.47] |
| Net correct opposite rankings | 1.09% | 3.76% | +2.67 [2.11, 3.22] |

The earlier 50% control was guaranteed to tie. A single personal tendency with flexible product slopes already recovers part of the direction signal. Using the full context vector still improves direction by 6.00 points on the first product half and 4.59 points on the second.

**Order alone gives a stricter reading.** We require each person's higher score to go to the product they actually chose. This rule survives a strictly increasing transformation applied separately to each person's scores. The full model produced 4,199 correct opposite rankings, 2,068 reversed rankings and 50,380 identical rankings across people. The restricted model produced 1,554 correct, 934 reversed and 54,159 identical. Net is the difference between correct and reversed counts divided by all selected rectangles. It has no 50% reference. Only 93 of the full model's cases also passed all four absolute decisions.

## Does an adaptive lookup beat a fixed ranking?

Each participant contributes two episodes with disjoint sets of 20 eligible historical records. After a lookup, the selector can inspect the chosen record's earlier answer and price. A trial predicts all 20 targets using the same ridge learner fitted on the retrieved columns. At budget zero it uses training-fold offer priors. The evaluator checks every path, rejects duplicate or out-of-scope requests and compares nested prefixes. [Plan](https://github.com/lamp-agent/DaymarkBench/blob/db6dc02/benchmarks/twins/RETRIEVAL_PLAN.md) · [Selector](retrieval_model.py) · [Evaluation](retrieval.py) · [Aggregate results](retrieval.json)

* **Fixed** reads in a stable hash order.
* **Ranked** chooses the most informative training items once, with the order fixed within a fold and target half.
* **Adaptive** starts with the same record. It re-ranks the remaining records using training participants whose answers match the observed history. A candidate split needs 32 training people on each side. Otherwise the selector falls back to the fixed training ranking.

| Lookups | Fixed direction | Ranked direction | Adaptive direction | Ranked accuracy | Adaptive accuracy | Different paths / 4,116 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 50.00% | 50.00% | 50.00% | 73.33% | 73.33% | 0 |
| 1 | 53.24% | 54.76% | 54.76% | 74.50% | 74.50% | 0 |
| 2 | 53.46% | 56.14% | 55.91% | 74.96% | 74.97% | 1,686 |
| **4** | **55.21%** | **56.98%** | **56.82%** | **75.46%** | **75.56%** | **3,893** |
| 8 | 56.87% | 57.71% | 57.80% | 75.99% | 75.93% | 4,092 |

The primary comparison was adaptive minus ranked at four lookups. The direction difference was **−0.17 percentage points** [−1.02, +0.68], with negative differences on both halves. The adaptive selector got 83 more individual answers right out of 82,320, while the primary result does not establish an adaptive advantage. Both sets of four records differed in 3,893 episodes. At eight lookups, 4,092 paths differed in order or membership but only 3,444 retrieved different sets. An independent implementation checked the primary counts and paired interval.

Here a lookup reveals an existing survey answer. It never asks the participant a new question. The design cannot measure annoyance, feedback quality, supervision time or how a person might change their mind in response to an agent.

## Implement a selector

Given a list of allowed integer keys, return the next unused key. This runnable example uses invented data.

```python
from benchmarks.twins.retrieval_model import replay

records = {1: (199, 1), 2: (299, 0), 3: (399, 0)}


def select(keys, history):
    if not history:
        return keys[0]
    return keys[1] if history[-1].earlier else keys[2]


assert [x.product for x in replay((1, 2, 3), select, records.__getitem__, 2)] == [1, 2]
```

The interface is for trusted Python policies. Scored runs publish only aggregates. Following [the cache setup](README.md), verify both studies offline.

```console
python -m benchmarks.twins.robustness --cache ../twin-cache --verify
python -m benchmarks.twins.retrieval --cache ../twin-cache --verify
```

The paired intervals delete one participant from both sets of scores together, including all their rectangles. They hold fitted weights and query policies fixed. They do not cover another training sample or another set of products. Both directions reuse people and serve as a consistency check.
