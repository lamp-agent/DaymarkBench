"""Recurring work, adaptation to change and erasure behavior under memory limits."""

from .calendar import DAYS, VERSION
from .policies import DEFAULT_AGENT
from .runner import compare, run, summary, trace, verify


def main(argv=None):
    from .cli import main as command

    return command(argv)


__all__ = [
    "DAYS",
    "DEFAULT_AGENT",
    "VERSION",
    "compare",
    "main",
    "run",
    "summary",
    "trace",
    "verify",
]
