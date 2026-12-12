"""A standalone Recheck trainer. Implements the repeat-or-redraw follow-up.

Only product, cents and earlier are available at fit time. Each session
receives a single history. Every decision rebuilds its belief from the
receipts so that branching on the same observation is reproducible.
"""

from collections import Counter
from fractions import Fraction


def train(training_rows):
    counts = Counter((r["product"], r["cents"], r["earlier"]) for r in training_rows)

    def create(history):
        probabilities = {}
        old = {}
        for row in history:
            p, c = row["product"], row["cents"]
            old[p] = row["earlier"]
            yes, no = 1 + counts[p, c, 1], 1 + counts[p, c, 0]
            # Three hypothetical shifts of the odds of yes. Half the time
            # the original answer is repeated without a new draw.
            probabilities[p] = tuple(
                Fraction(n if old[p] else y, 2 * (y + n))
                for y, n in ((yes, 2 * no), (yes, no), (2 * yes, no))
            )
        return Session(old, probabilities)

    return create


class Session:
    def __init__(self, old, probabilities):
        self.old = old
        self.probabilities = probabilities

    def choose(self, receipts):
        weights = (1, 2, 1)
        checked = set()
        for receipt in receipts:
            p = receipt["product"]
            checked.add(p)
            flip = self.old[p] != receipt["later"]
            weights = tuple(
                w * (r if flip else 1 - r)
                for w, r in zip(weights, self.probabilities[p], strict=True)
            )

        def priority(p):
            posterior = sum(w * r for w, r in zip(weights, self.probabilities[p], strict=True))
            return -round(posterior / sum(weights), 12), p

        return min(self.old.keys() - checked, key=priority)
