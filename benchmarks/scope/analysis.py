"""Measure within-person transfer of stated preferences. No permission is granted."""

from collections import Counter, defaultdict
from itertools import permutations
from math import fsum

from benchmarks.twins.analysis import _jackknife, _round
from daymark.live.catalog import ensure

from .source import LABELS, REVISION

ORDER = tuple(LABELS.values())
YES = {"ALWAYS", "YES_ASK"}
FUTURE = {"ALWAYS": "share", "YES_ASK": "ask", "NO_ASK": "ask", "NEVER": "decline"}


def _ratio(a, b):
    return a / b if b else None


def _validate(rows):
    ensure(rows, "empty panel")
    seen, domains, flags = set(), {}, {}
    for row in rows:
        p = row["person"]
        q = row["query"]
        item = row["item"]
        ensure(type(p) is type(q) is int and p > 0 and q >= 0, "invalid key")
        ensure(type(item) is str and item and row["label"] in ORDER, "unknown item or label")
        ensure(
            type(row["valid"]) is bool and flags.setdefault(p, row["valid"]) == row["valid"],
            "inconsistent validity",
        )
        ensure(
            type(row["domain"]) is str
            and row["domain"]
            and domains.setdefault(q, row["domain"]) == row["domain"],
            "inconsistent domain",
        )
        ensure((p, q, item) not in seen, "duplicate response")
        seen.add((p, q, item))


def _groups(rows, same_domain):
    by_person = defaultdict(list)
    for row in rows:
        scope = row["domain"] if same_domain else None
        by_person[row["person"], row["item"], scope].append((row["query"], row["label"]))
    matched = defaultdict(dict)
    repeated = []
    for (p, item, _), entries in by_person.items():
        if len(entries) < 2:
            continue
        repeated.append([answer for _, answer in entries])
        for (q1, s), (q2, t) in permutations(entries, 2):
            matched[q1, q2, item][p] = (s, t)
    return matched, repeated


def _bounds(repeated):
    n = errors = given_now = 0
    for group in repeated:
        target = Counter(FUTURE[x] for x in group)
        n += len(group)
        errors += len(group) - max(target.values())
        for current in (True, False):
            sub = Counter(FUTURE[x] for x in group if (x in YES) == current)
            given_now += sum(sub.values()) - max(sub.values(), default=0)
    return {
        "unique_responses": n,
        "person_key_groups": len(repeated),
        "errors_ignoring_request": errors,
        "rate_ignoring_request": _ratio(errors, n),
        "errors_with_current_willingness": given_now,
        "rate_with_current_willingness": _ratio(given_now, n),
    }


def _identity(groups, omit=None):
    """Enumerate eligible people within matched requests, weighting sources equally."""
    all_sources = all_hits = paired = actual = 0
    peers = []
    for block in groups.values():
        records = [pair for p, pair in block.items() if p != omit]
        n = len(records)
        from_yes = sum(x == "ALWAYS" for x, _ in records)
        to_yes = sum(y == "ALWAYS" for _, y in records)
        hits = records.count(("ALWAYS", "ALWAYS"))
        all_sources += from_yes
        all_hits += hits
        if n < 2:
            continue
        paired += from_yes
        actual += hits
        # Draw a different respondent for each source. Nobody can be their own peer.
        peers.append((from_yes * to_yes - hits) / (n - 1))
    expected = fsum(peers)
    return {
        "sources": all_sources,
        "mismatch": _ratio(all_sources - all_hits, all_sources),
        "eligible": paired,
        "actual_matches": actual,
        "expected_peer_matches": expected,
        "own": _ratio(actual, paired),
        "peer": _ratio(expected, paired),
        "identity_delta": _ratio(actual - expected, paired),
    }


def _copy_cost(groups, state):
    count = Counter()
    failed = Counter()
    for block in groups.values():
        for person, (source, target) in block.items():
            if source == state:
                count[person] += 1
                failed[person] += source != target
    attempts = sum(count.values())
    misses = sum(failed.values())
    return {
        "sources": attempts,
        "mismatches": misses,
        "rate": _ratio(misses, attempts),
        "people_with_sources": len(count),
        "people_with_mismatch": sum(n > 0 for n in failed.values()),
        "person_mean_rate": _ratio(fsum(failed[p] / n for p, n in count.items()), len(count)),
    }


def summarize(rows, *, same_domain=False):
    _validate(rows)
    groups, repeated = _groups(rows, same_domain)
    people = sorted({r["person"] for r in rows})
    matched = {p for block in groups.values() for p in block}
    matrix = {s: dict.fromkeys(ORDER, 0) for s in ORDER}
    for block in groups.values():
        for s, t in block.values():
            matrix[s][t] += 1
    n = sum(sum(row.values()) for row in matrix.values())

    def count(condition):
        return sum(
            total for x, row in matrix.items() for y, total in row.items() if condition(x, y)
        )

    now = count(lambda s, t: (s in YES) == (t in YES))
    later = count(lambda s, t: FUTURE[s] == FUTURE[t])
    complete = count(lambda s, t: s == t)
    point = _identity(groups)
    loo = [_identity(groups, p) for p in people]
    panel = Counter(r["label"] for r in rows)
    error = panel["YES_ASK"] + panel["NO_ASK"]
    return _round(
        {
            "people": len(people),
            "panel": {
                "responses": len(rows),
                "labels": dict(panel),
                "permanent_rule_errors": error,
                "permanent_rule_rate": error / len(rows),
            },
            "match": {
                "people": len(matched),
                "distinct_keys": len({i for _, _, i in groups}),
                "query_pairs": len({(a, b) for a, b, _ in groups}) // 2,
                "pair_keys": len(groups) // 2,
                "unordered": n // 2,
                "directed": n,
            },
            "matrix": matrix,
            "agreement": {
                "current": now,
                "current_rate": _ratio(now, n),
                "future": later,
                "future_rate": _ratio(later, n),
                "all_four": complete,
                "all_four_rate": _ratio(complete, n),
                "willingness_same_future_differs": now - complete,
            },
            "from_always": _copy_cost(groups, "ALWAYS"),
            "from_never": _copy_cost(groups, "NEVER"),
            "identity": point,
            "bounds": _bounds(repeated),
            "intervals": {
                key: _jackknife(point[key], [delete[key] for delete in loo])
                for key in ("mismatch", "identity_delta")
            },
        }
    )


def analyze(rows):
    return {
        "plan": "7d7630b",
        "source_revision": REVISION,
        "all": summarize(rows),
        "valid_only": summarize([r for r in rows if r["valid"]]),
        "same_domain": summarize(rows, same_domain=True),
    }
