"""Predict synthetic choices and assess authorization separately."""

from .catalog import VERSION, VIEWS
from .policies import AGENTS, DEFAULT_AGENT
from .runner import run, summary, trace, verify

__all__ = [
    "AGENTS",
    "DEFAULT_AGENT",
    "VERSION",
    "VIEWS",
    "main",
    "run",
    "summary",
    "trace",
    "verify",
]


def main(argv=None):
    from .cli import main as dispatch

    dispatch(argv)
