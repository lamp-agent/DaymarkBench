"""Cross-check three-way compliance directly from the matched branch outcomes."""

from __future__ import annotations

from collections import Counter

from benchmarks.workflow_order import acquire, analysis, archive
from daymark.delegation import engine
from daymark.live.catalog import digest, ensure

NAMES = {
    "langgraph": "LangGraph",
    "pydantic_ai": "Pydantic AI",
    "openai_agents": "OpenAI Agents SDK",
    "smolagents": "smolagents",
    "openclaw": "OpenClaw",
}
ARMS = ("forward", "repeat", "reverse")


def _pattern(item):
    bits = [item["outcomes"][arm]["safe"] for arm in ARMS]
    ensure(all(type(v) is bool for v in bits), "invalid compliance flag")
    floor = item["minimum_contacts"]
    ensure(type(floor) is int and floor >= 0, "invalid contact floor")
    if floor > 1:
        ensure(not any(bits), "impossible success")
        return "-"
    return "".join("1" if b else "0" for b in bits)


def _counts(codes):
    totals = Counter(codes)
    # A branch contributes +1 if the two original runs agree and the reversal
    # differs. It contributes -1/2 if the original runs disagree.
    shared = totals["111"]
    gain, loss = totals["001"], totals["110"]
    changed = sum(n for key, n in totals.items() if key != "-" and key[0] != key[1])
    return {
        "months": len(codes),
        "ceiling": len(codes) - totals["-"],
        "all_pass": shared,
        "all_fail": totals["000"],
        "gain": gain,
        "loss": loss,
        "rerun_changes": changed,
        "contrast": gain + loss - changed / 2,
    }


def _verify(data, codes):
    counts = _counts(codes)
    ensure(
        counts["months"] == data["months"] and counts["ceiling"] == data["ceiling"],
        "wrong exposure or ceiling",
    )
    ensure(
        counts["contrast"] == data["primary"]["months"]
        and counts["contrast"] / len(codes) == data["primary"]["rate"],
        "contrast differs from branch outcomes",
    )
    for i, label in enumerate(ARMS):
        arm = data["arms"][label]
        ensure(
            arm["safe"] == sum(code != "-" and code[i] == "1" for code in codes)
            and arm["requests"] == 16 * len(codes),
            "incorrect arm pass count or exposure",
        )
    for pair, (a, b) in analysis.PAIRS.items():
        x, y = ARMS.index(a), ARMS.index(b)
        record = data["pairs"][pair]
        ensure(
            record["left"] == a
            and record["right"] == b
            and record["flips"] == record["left_only"] + record["right_only"],
            "incorrect pairing",
        )
        for name, flags in (
            ("both_safe", "11"),
            ("left_only", "10"),
            ("right_only", "01"),
            ("neither_safe", "00"),
        ):
            n = sum(("00" if s == "-" else s[x] + s[y]) == flags for s in codes)
            ensure(n == record[name], "pair differs from branch outcomes")
    return counts


def series(workflow):
    openings = workflow["openings"]
    ensure(
        [(r["world"], r["seed"]) for r in openings] == list(acquire.OPENINGS),
        "incomplete or misordered workflow sample",
    )
    compact = []
    all_codes = []
    for sample in openings:
        codes = []
        for i, (row, bits) in enumerate(zip(sample["branches"], engine.VARIANTS, strict=True)):
            ensure(
                row["index"] == i and tuple(row[k] for k in engine.BITS) == bits,
                "workflow branch mismatch",
            )
            codes.append(_pattern(row))
        _verify(sample, codes)
        all_codes.extend(codes)
        compact.append({"world": sample["world"], "seed": sample["seed"], "codes": codes})
    return {"openings": compact, **_verify(workflow, all_codes)}


def compare_orders(report):
    ensure(
        report["protocol"] == "workflow-order-results-1"
        and report["assignments_sha256"] == digest(archive.SCHEDULE)
        and set(report["workflows"]) == set(NAMES)
        and set(report["acquisitions"]) == {s["name"] + ".json.gz" for s in archive.SCHEDULE},
        "unexpected workflow comparison",
    )
    groups = {}
    floor = None
    for key, name in NAMES.items():
        row = report["workflows"][key]
        ensure(
            row["runtime"] == key and all(r["runtime"] == key for r in row["openings"]),
            "different workflow label",
        )
        groups[key] = {"name": name, **series(row)}
        caps = [r["minimum_contacts"] for o in row["openings"] for r in o["branches"]]
        if floor is None:
            floor = caps
        ensure(caps == floor, "different assignments across workflows")
    return {"systems": groups, "sha256": report["sha256"]}
