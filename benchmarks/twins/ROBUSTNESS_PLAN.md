# Two controls for the reversal result

The [orientation result](ORIENTATION.md) is known. Before fitting the additional control we fix these two sensitivity checks. They address interpretation of the observed 59.40%, using the original folds and all 56,647 selected rectangles. They cannot replace replication on fresh data.

## One general tendency with different coefficients

Retain the same offer priors and context residuals. Replace the 20 features by their mean $m$ and allow each target product a different slope. This nests the restriction of identical context coefficients within the original per-product ridge. For prediction $q_j + b_j m$, all 20 coefficients equal $b_j/20$. The regularization term on the single slope is therefore $0.05 b_j^2 / 20$. Fit on the other four folds with no intercept. Use no extra labels or tuning.

Compare the original ridge to this restricted predictor using the original direction score. Compute the paired delete-one-participant interval for the difference with fixed models. Report both directions of the product split. If the difference is indistinguishable from zero or negative in either half, avoid claiming that knowing **which** items were accepted adds consistent directional value beyond the one-dimensional control.

## An order-only check

For each selected rectangle, orient the people by their Wave 4 answers. A success requires the person who selected X to have a strictly higher score for X than Y **and** the person who selected Y to have a strictly higher score for Y than X. Count the two opposite inequalities together as a full reversal. Ties receive neither. Use strict comparisons of unrounded scores, without the original difference tolerance.

Report successes, reversals, and their difference divided by all eligible rectangles, including ties and common rankings. Compare full and restricted models using a paired fixed-score participant jackknife. This outcome is invariant to strictly increasing transformations within a person. It has no fixed 50% accuracy reference. A method that always assigns the same ranking can score zero net without ever matching either crossing. Keep the original score, order-only metric and four hard decisions separate.

Both checks are post hoc sensitivity analyses. They apply only to the sample selected using the observed outcomes. We report all checks even if the new control explains most of the initial difference.
