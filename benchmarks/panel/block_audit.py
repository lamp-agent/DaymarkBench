"""Provider-free checks for the separate CPU execution receipt."""

from pathlib import Path

from daymark.live.catalog import digest, ensure

from . import identity, recording
from .block_inference import BLOCK, LENGTHS, PROBE_ERRORS, passed, supported
from .decisions import LETTERS

VERSION = "panel-blocks-1"


def header(meta, design):
    ensure(
        meta["provider"] == "llama-cpp-python" and design["panel"] == "layout",
        "expected a GGUF layout recording",
    )
    files = ("blocks.py", "block_inference.py", "block_audit.py", "recording.py")
    return {
        "protocol": VERSION,
        "condition_sha256": digest([recording.VERSION, meta, design]),
        "implementation_sha256": digest(
            {name: identity.source_hash(Path(__file__).with_name(name)) for name in files}
        ),
    }


def _hash(value):
    return type(value) is str and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _count(value):
    return type(value) is int and value >= 0


def _probe(probe):
    ensure(
        type(probe) is dict
        and set(probe) == {"native", "status", "error", "checks", "elapsed_ns"}
        and _count(probe["elapsed_ns"])
        and type(probe["checks"]) is list
        and type(probe["native"]) is dict,
        "bad synthetic check",
    )
    status, checks = probe["status"], probe["checks"]
    if status != "probe-error":
        ensure(probe["error"] is None, "unexpected synthetic error")
    if not supported(probe["native"]):
        ensure(status == "unsupported" and not checks, "unexpected unsupported-model trace")
        return False
    if status == "probe-error":
        ensure(
            not checks and probe["error"] in [t.__name__ for t in PROBE_ERRORS],
            "incomplete synthetic check",
        )
        return False
    ensure(len(checks) == len(LENGTHS), "missing synthetic vector")
    for item, n in zip(checks, LENGTHS, strict=True):
        ensure(
            type(item) is dict
            and set(item)
            == {"tokens", "ids_sha256", "reused", "cold_sha256", "aligned_sha256", "equal"}
            and _count(item["tokens"])
            and item["tokens"] == n
            and _count(item["reused"])
            and item["reused"] < n
            and item["reused"] % BLOCK == 0
            and all(_hash(item[k]) for k in ("ids_sha256", "cold_sha256", "aligned_sha256"))
            and item["equal"] is (item["cold_sha256"] == item["aligned_sha256"]),
            "inconsistent synthetic vector",
        )
    ensure(status == ("passed" if passed(checks) else "mismatch"), "bad synthetic decision")
    return status == "passed"


class Trace:
    """Check every transition, including cold starts after interruptions."""

    def __init__(self):
        self.keys = set()
        self.native = None
        self.previous = []
        self.enabled = False
        self.totals = dict.fromkeys(
            (
                "sessions",
                "checks_passed",
                "check_ns",
                "calls",
                "input_tokens",
                "reused_tokens",
                "evaluated_tokens",
                "prefill_ns",
                "elapsed_ns",
                "trim_failures",
            ),
            0,
        )

    def append(self, row, event):
        ensure(
            type(event) is dict
            and set(event)
            == {"key", "probe", "reused", "fallback", "blocks", "prefill_ns", "elapsed_ns"}
            and _hash(event["key"])
            and event["key"] not in self.keys
            and type(event["blocks"]) is list
            and all(map(_hash, event["blocks"]))
            and type(event["fallback"]) is bool
            and all(_count(event[k]) for k in ("reused", "prefill_ns", "elapsed_ns")),
            "malformed CPU call",
        )
        recording._check(row, event["key"], 1535, 1)
        self.keys.add(event["key"])
        n, blocks, probe = row[2], event["blocks"], event["probe"]
        ensure(
            row[1] in LETTERS
            and len(blocks) == n // BLOCK
            and event["prefill_ns"] <= event["elapsed_ns"]
            and row[4] == event["elapsed_ns"] // 1_000_000,
            "receipt and recording differ",
        )
        totals = self.totals
        if probe is not None:
            self.enabled = _probe(probe)
            if self.native is not None:
                ensure(probe["native"] == self.native, "runtime changed across sessions")
            self.native = probe["native"]
            self.previous = []
            totals["sessions"] += 1
            totals["checks_passed"] += int(self.enabled)
            totals["check_ns"] += probe["elapsed_ns"]
        ensure(self.native is not None, "missing first synthetic check")
        expected = 0
        if self.enabled:
            for old, new in zip(self.previous, blocks[: (n - 1) // BLOCK]):
                if old != new:
                    break
                expected += BLOCK
        if event["fallback"]:
            ensure(expected, "unexpected truncation failure")
            self.enabled, expected = False, 0
            totals["trim_failures"] += 1
        ensure(expected == event["reused"], "incorrect number of reused tokens")
        self.previous = blocks
        totals["calls"] += 1
        totals["input_tokens"] += n
        totals["reused_tokens"] += expected
        totals["evaluated_tokens"] += n - expected
        totals["prefill_ns"] += event["prefill_ns"]
        totals["elapsed_ns"] += event["elapsed_ns"]


def build(archive, calls):
    trace = Trace()
    ensure(type(calls) is list and len(calls) == len(archive["responses"]), "missing CPU calls")
    for row, event in zip(archive["responses"], calls, strict=True):
        trace.append(row, event)
    body = {
        **header(archive["model"], archive["design"]),
        "archive_sha256": archive["sha256"],
        "totals": trace.totals,
        "calls": calls,
    }
    return {**body, "sha256": digest(body)}


def verify(archive, audit):
    """Rebuild the ordinary panel and the execution receipt without importing llama_cpp."""
    report = recording.replay(archive)
    ensure(type(audit) is dict and "calls" in audit, "missing CPU receipt")
    ensure(digest(audit) == digest(build(archive, audit["calls"])), "CPU receipt differs")
    return report
