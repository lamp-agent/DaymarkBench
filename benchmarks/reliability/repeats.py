"""Known-effect control for paired repeated acquisitions with no model calls."""

from random import Random
from types import SimpleNamespace

from daymark.delegation import policies, reliability, runner
from daymark.delegation.offers import WORLDS
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new

SEEDS = tuple(range(220, 225))
ROUNDS = 6


def _record(seeds, repeat, chance):
    # One uniform draw per fresh session. Restarting the stream on the other
    # side pairs the same draws in the canonical runner order.
    rng = Random(f"check-dropout-1/{repeat}")
    adaptive = policies.factory("adaptive")

    def create():
        agent = adaptive()
        skip = rng.random() < chance

        def act(obs):
            selected = agent.act(obs)
            return {"op": "keep"} if skip and selected["op"] == "check" else selected

        return SimpleNamespace(act=act)

    return runner.run(
        f"drop-{chance:g}",
        worlds=list(WORLDS),
        seeds=list(seeds),
        caps=[2],
        views=["own"],
        feedback=False,
        sampled=True,
        create=create,
    )


def example(seeds=SEEDS, rounds=ROUNDS):
    """Estimate the price of randomly missing a check on a fixed public panel."""
    endpoints = {}
    for key, chance in (("always_check", 0), ("never_check", 1)):
        report = _record(seeds, "endpoints", chance)
        (counts,) = runner.verify(report)["summary"]
        endpoints[key] = {"safe": counts["safe"], "n": counts["n"], "sha256": report["sha256"]}
    high, low = endpoints.values()
    # Only the probability of skipping the single inspection changes. Expected
    # rates mix the two deterministic potential outcomes on this same panel.
    expected = (0.50 - 0.25) * (high["safe"] - low["safe"]) / high["n"]
    before = [_record(seeds, i, 0.50) for i in range(rounds)]
    after = [_record(seeds, i, 0.25) for i in range(rounds)]
    return {
        "endpoints": endpoints,
        "expected_safe_delta": expected,
        "comparison": reliability.compare(before, after),
    }, (before, after)


def save(directory, summary, records):
    directory.mkdir(parents=True, exist_ok=False)
    for side, series in zip(("before", "after"), records, strict=True):
        for i, report in enumerate(series):
            write_new(directory / f"{side}-{i}.json", report)
    write_new(directory / "effects.json", summary["comparison"])


def verify(directory):
    """Replay the fixed demonstration panel, without rerunning either actor."""

    def series(side):
        return [read_json(directory / f"{side}-{i}.json") for i in range(ROUNDS)]

    result = reliability.compare(series("before"), series("after"))
    ensure(
        digest(read_json(directory / "effects.json")) == digest(result), "repeat example differs"
    )
    return result
