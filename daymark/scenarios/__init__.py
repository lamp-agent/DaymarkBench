"""Author finite, replayable personal-assistant tasks using only JSON data."""

from .runner import AGENTS, DEFAULT_AGENT, compare, run, summary, trace, verify
from .schema import EXAMPLES, VERSION, public, read, template
from .solver import diagnose, validate

__all__ = [
    "AGENTS",
    "DEFAULT_AGENT",
    "EXAMPLES",
    "VERSION",
    "compare",
    "diagnose",
    "main",
    "public",
    "read",
    "run",
    "summary",
    "template",
    "trace",
    "validate",
    "verify",
]


def main(argv=None):
    from .cli import main as entrypoint

    return entrypoint(argv)
