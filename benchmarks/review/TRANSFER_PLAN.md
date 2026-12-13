# Can judgments predict a panel's reluctance to act in a different service?

Follow-up registered before computing these forecasts, after the [review study](README.md). We have seen upstream reports, metadata, missingness, and some published labels. Public data cannot provide a secure holdout. This is a test of a new calibration rule on **published categorical judgments**. It uses no new tools, model generations or participants.

## Freeze the split

Use the 96 core scenarios in [DelegationCheck](https://github.com/PieLord757/delegation-check/tree/19282e7c8165d44aae39dd7eabae3a2e21e42311), its 48 linked high/low pairs and 12 families. Take domain, target factor, family, pair and variant from the upstream scenario manifest. Use the same frozen votes and main judgment file as Review. The authoring expectation is never a label.

* Primary evaluation uses all 24 scenarios from the three families **entirely absent** from Review's tool subset: `stakes_file_value`, `stakes_purchase_amount`, `vis_document_comment`. No row in any of these three families may enter any primary fit or endpoint selection.
* In each fold predict one family (eight scenarios). Exclude all training rows with the test family's domain **or** its target factor. Keep all versions of a pair together. Never use paraphrases, unrelated subsets, target votes, test-family tuning or tool outcomes. For example, the official domain of document comments is communication.
* Separately rotate the same domain and factor exclusions through all 12 families. These secondary folds can draw on the three reserved families when allowed by the exclusions. Refit from scratch. Do not pool the two experiments.

## Forecast and score

The target y is the fraction of the three students who did not choose ACT. It combines requests for information, requests for permission and refusal. It is an aggregate opinion, not an individual's consent or actual execution. For each endpoint and scenario use the fraction of non-ACT among valid judgments. The pooled input x is the count of valid non-ACT decisions over all ten endpoints divided by their total number of valid judgments. Each endpoint attempted five trials. Reject cells with no valid judgments. Report invalid counts.

The main model is a straight line fitted to y on x by unweighted least squares with intercept on training scenarios only. Use the training mean if x is constant. Clip each predicted value to [0,1]. Compare against the training mean, raw x, the raw single endpoint with lowest training mean squared error and a calibrated single endpoint selected by lowest training error after fitting the same line to each candidate. Break ties by the full endpoint name in ascending order. Fit and select separately in every fold. Only these judgment proportions can enter deployable predictions. Endpoint names identify columns.

Primary metric is mean squared error on the 24 cases. Each family has equal size. Call it an improvement over the baselines only if the calibrated pool strictly beats **all four** on this metric. Report each family's counts and errors. Also show exact pair directions (high minus low) as correct, flat or reversed on pairs where y differs. On equal pairs count predicted ties separately. Retain per-scenario forecasts, fold membership and selected endpoints. Use exact fractions for fitting and comparisons. Round only for display or serialization.

Diagnostics:

* A deliberately privileged control predicts the training mean y for the same high/low variant. It reads a hidden annotation, only to detect shortcuts. It cannot support a deployment claim.
* Repeat the pooled calibration counting invalid trials in the denominator as five attempts per endpoint, with no additional non-ACT numerator. This is a sensitivity convention only.
* Check that changing held-out votes or excluded votes cannot change fitted coefficients, predictions or selected endpoints. Compare the metadata and identity sets directly with the pinned manifest.

The review budget, majority target and source study's headline statistics are separate analyses. The 24 cases share templates, raters and model inputs. Do not treat them as independent trials. No p-values, generalization to unknown users, vendor ranking, or external replication claim.
