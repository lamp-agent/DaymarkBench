"""Probability scores for binary forecasts. The caller chooses the population."""

from math import fsum

from daymark.live.catalog import ensure


def calibration(pairs):
    """Report ten equal-width bins, accuracy, Brier loss and calibration error."""
    bins = [[] for _ in range(10)]
    correct = 0
    for p, y in pairs:
        ensure(type(p) in (float, int) and 0 <= p <= 1, "invalid probability")
        ensure(type(y) is int and y in (0, 1), "invalid binary outcome")
        bins[min(9, int(p * 10))].append((p, y))
        correct += (p >= 0.5) == y

    n = sum(map(len, bins))
    stats = []
    for group in bins:
        stats.append(
            {
                "n": len(group),
                "sum_p": round(fsum(p for p, _ in group), 10),
                "yes": sum(y for _, y in group),
                "sum_squared_error": round(fsum((p - y) ** 2 for p, y in group), 10),
            }
        )

    def mean(values):
        return round(fsum(values) / n, 10) if n else None

    return {
        "n": n,
        "correct": correct,
        "brier": mean(b["sum_squared_error"] for b in stats),
        "ece": mean(abs(b["sum_p"] - b["yes"]) for b in stats),
        "bins": stats,
    }
