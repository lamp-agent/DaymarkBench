"""Exploratory, conservative use of the past. See benchmarks/withdraw/FOLLOWUP.md."""

from benchmarks.withdraw.policy import blend


def forecast(view):
    tuned = blend(view.context, view.history, view.weight)
    return (view.context + tuned) / 2
