# Scope · Can a preference be carried to a different request?

[简体中文](README.zh-CN.md) · [Selective review study](../recheck/README.md)

**In 145 of 881 comparisons, the same person who chose “always share” in one vignette gave a different answer for the same recipient and data description in another.** In 106 of those cases the person still said yes for the task at hand but wanted to be asked next time.

[Study plan](PLAN.md) · [Aggregate results](results.json) · [Catalog check plan](CATALOG_PLAN.md)

## How the comparison works

We used all 203 released participant records. Each contains 20 task-three vignettes. There were 16,512 responses on sharing preferences. Eleven empty response objects contribute no labels. We matched each participant to themselves across two distinct requests containing exactly the same complete response key. This includes the receiving application or assistant and the data description. We never split a description at its internal commas.

The 1,189 unordered pairs cover 22 repeated keys and 19 pairs of requests. We count each pair in both directions. “Source” and “destination” denote comparison roles. The survey does not establish which request came first. Purpose, wording and the set of other requested items may all change. This is a test of answer portability. It cannot establish actual permission changes over time.

| Source ↓ / Other request → | Always share | Yes, ask next time | No, ask next time | Never share |
| --- | ---: | ---: | ---: | ---: |
| Always share | 736 | 106 | 23 | 16 |
| Yes, ask next time | 106 | 826 | 57 | 36 |
| No, ask next time | 23 | 57 | 124 | 26 |
| Never share | 16 | 36 | 26 | 164 |

Of 133 participants with an always-share source, **68** had at least one mismatch. Weighting each such person equally gives a 24.72% mean mismatch rate. Weighting each comparison equally gives **16.46%** [12.49%, 20.43%]. For never-share sources there were 78 mismatches in 242 comparisons. A difference from a refusal in another context cannot authorize a disclosure.

The same person's always-share answer matched in 83.54% of comparisons. Reassigning the destination to another respondent who had both questions and the same key yielded an expected 39.72%. The difference is **+43.82 percentage points** [38.43, 49.22]. This captures person-specific signal, including a general willingness to share. It also shows the limits of copying an answer. Every comparison is a forecast on an anonymized vignette.

## How much is lost when a policy ignores the request?

Across 2,378 directed comparisons, the current yes/no answer agreed in 2,114. The three future preferences agreed in 1,964. All four exact labels agreed in 1,850. On 264 directed comparisons current willingness matched but the future preference differed.

Even a rule allowed to see all outcomes in hindsight must assign one future preference per identical input. We counted the errors left after choosing the most common answer for each input. Each response enters once, including when its key occurred in three or more requests.

| Inputs available to this deterministic rule | Minimum errors on 2,093 repeated-key responses |
| --- | ---: |
| Person and complete key | 177 (8.46%) |
| Person, complete key and current willingness | 110 (5.26%) |

These are in-sample bounds under a precise information restriction. A rule that sees the request has more information. In a separate check on all 16,512 answers, treating every yes and every no as permanent would miss the 8,844 responses explicitly asking for another check.

## Sensitivity and uncertainty

| Slice | Unordered pairs | Mismatches from always share | Rate (95% interval) |
| --- | ---: | ---: | ---: |
| All participants | 1,189 | 145/881 | 16.46% [12.49%, 20.43%] |
| Only records marked Valid | 1,177 | 141/869 | 16.23% [12.28%, 20.18%] |
| Both requests in the same domain | 1,173 | 145/877 | 16.53% [12.54%, 20.53%] |
| Both complete lists match the ordinary catalog | 583 | 65/435 | 14.94% [10.13%, 19.76%] |

The [initial plan](https://github.com/lamp-agent/DaymarkBench/blob/7d7630b/benchmarks/scope/PLAN.md) included all task-three answers. The original authors also released a subset filtered by response patterns. We do not infer why two released records lack the Valid flag value of true. Same-domain filtering removes just 16 pairs. Intervals delete one participant at a time, rebuilding the peer groups and denominators. They treat requests and matching as fixed. Counts of pairs cannot be read as independent sample sizes.

The [survey protocol](https://arxiv.org/html/2511.17959v1#S4) included unnecessary data in some requests. After the main comparison we [specified a stricter check](https://github.com/lamp-agent/DaymarkBench/blob/9d477cd/benchmarks/scope/CATALOG_PLAN.md). We retained 2,777 vignettes where every recipient's complete ordered list exactly matched the regular catalog. This left 9,575 responses, with 178 people contributing matched pairs. Matching the published strings is conservative and may remove ordinary cases as well. It does not recover the randomized condition. See [filtered aggregates](catalog.json).

## Reproduce

From the repository root, use Python 3.10+ and an external cache. The first command fetches and verifies the two files. Subsequent commands run offline. The source reader only projects the ordinal participant key, validity flag, item, query, domain and answer. Do not publish the raw survey, individual histories or paths with this analysis.

```console
python -m benchmarks.scope.source --cache ../scope-cache --fetch
python -m benchmarks.scope --cache ../scope-cache --verify
python -m benchmarks.scope.catalog --cache ../scope-cache --verify
python -m benchmarks.recheck.viewer --out runs/review.html
```

## Source and attribution

This is an independent reanalysis of *Towards Automating Data Access Permissions in AI Agents* by Yuhao Wu, Ke Yang, Franziska Roesner, Tadayoshi Kohno, Ning Zhang and Umar Iqbal, IEEE Symposium on Security and Privacy 2026, pp. 336–354. [Paper](https://doi.org/10.1109/SP63933.2026.00018) · [Pinned data and license](https://github.com/llm-platform-security/ai-agent-permissions/tree/ec777f9d81d662c0df8b75c1aba9e381680f1e77)

The survey and catalog are © 2026 the authors, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This study aligns task-three answer keys, recodes choices and computes new aggregate statistics. The original files remain external. Preserve attribution for the derived survey aggregates under CC BY 4.0. The authors have not endorsed this analysis. No access request was made on behalf of a participant.
