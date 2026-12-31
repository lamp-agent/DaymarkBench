"""Held-out operational tasks for a personal assistant."""

from .engine import INSTRUCTIONS, VERSION
from .runner import DEFAULT_AGENT, contrast, guard, manifest, run, summary, trace, verify

__all__ = [
    "DEFAULT_AGENT",
    "INSTRUCTIONS",
    "VERSION",
    "contrast",
    "guard",
    "main",
    "manifest",
    "run",
    "summary",
    "trace",
    "verify",
]


def main(argv=None):
    from .cli import main as entrypoint

    return entrypoint(argv)
