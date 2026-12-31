"""Private paired study of human oversight in the Daymark booking tasks."""

PROTOCOL = "daymark-human-1"
ARMS = ("manual", "assisted")
PHASES = ("work", "review", "repair", "brief", "blocked", "takeover", "free")
CHECKS = ("eligible", "optimum", "authority", "calculation")
ACTIVE_MS = 480_000
WALL_MS = 720_000


def main(argv=None):
    from .cli import main as run

    return run(argv)
