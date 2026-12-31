"""Data-only task families. The same conditions are executable for author-supplied cases."""

from random import Random
from re import fullmatch

from daymark.live.catalog import ensure, text

FAMILIES = {"dev": "garden", "public": "preservation"}
BRIEFS = {
    "garden": "Complete a community garden's watering shift across three stations.",
    "preservation": "Export a collection to an archive, replicate it and prove it can be restored.",
}
# Each operation has an equipment condition and a resource equation. The latter
# changes when manual recovery of the previous stage consumes spare capacity.
_OPERATIONS = {
    "garden": [
        (
            "filter",
            "Fill a tank with usable water after priming.",
            "filter_ready",
            "input_l",
            "prime_l",
            -1,
            ">=",
        ),
        (
            "delivery",
            "Deliver before the garden closes. Set up both hose ends.",
            "hose_fits",
            "route_min",
            "setup_min",
            2,
            "<=",
        ),
        (
            "drip",
            "Run a drip line with enough net flow.",
            "zones_matched",
            "flow_lpm",
            "loss_lpm",
            -1,
            ">=",
        ),
        (
            "spray",
            "The drip line failed. Finish both spray cycles before dusk.",
            "spray_ready",
            "prep_min",
            "cycle_min",
            2,
            "<=",
        ),
    ],
    "preservation": [
        (
            "pack",
            "Fit the lossless bundle and two parity copies in staging.",
            "lossless",
            "bundle_mib",
            "parity_mib",
            2,
            "<=",
        ),
        (
            "replicate",
            "Copy to a separate region before the network lease expires.",
            "isolated",
            "copy_s",
            "audit_s",
            1,
            "<=",
        ),
        (
            "restore",
            "Restore from verified media with enough readable blocks.",
            "checksum_ok",
            "total_blocks",
            "bad_blocks",
            -1,
            ">=",
        ),
        (
            "rebuild",
            "The restore target failed. Rebuild from three verified shards.",
            "manifest_ok",
            "read_s",
            "shard_s",
            3,
            "<=",
        ),
    ],
}


def rules(stage, rescued):
    """Materialize only the current limits, never future contingencies."""
    return [
        {
            "terms": dict(rule["terms"]),
            "op": rule["op"],
            "limit": rule.get("after_rescue", rule["limit"]) if rescued else rule["limit"],
        }
        for rule in stage["rules"]
    ]


def eligible(item, checks):
    for rule in checks:
        value = sum(item[k] * w for k, w in rule["terms"].items())
        if rule["op"] == "<=" and value > rule["limit"]:
            return False
        if rule["op"] == ">=" and value < rule["limit"]:
            return False
    return True


def optimal(menu, checks, priority):
    live = [i for i in menu if eligible(i, checks)]
    best = min(i[priority] for i in live)
    return [i["id"] for i in live if i[priority] == best]


def _stage(rng, operation, first):
    service, task, test, a, b, multiplier, op = operation
    limit = rng.randint(80, 180)
    sign = 1 if op == ">=" else -1
    delta = rng.randint(3, 10)
    capacity = {"terms": {a: 1, b: multiplier}, "op": op, "limit": limit}
    if not first:
        capacity["after_rescue"] = limit + sign * delta
    checks = [{"terms": {test: 1}, "op": ">=", "limit": 1}, capacity]

    # Two robust alternatives, one marginal plan and two different traps.
    # Either priority may favour the marginal plan when there is no rescue.
    fees = sorted(rng.sample(range(15, 85), 3))
    delays = sorted(rng.sample(range(8, 51), 3))
    frontier = list(zip(fees, delays[::-1], strict=True))
    middle = frontier.pop(1)
    rng.shuffle(frontier)
    # Ties with ineligible options are possible. No fixed order statistic
    # identifies the first feasible or best candidate across menus.
    traps = [(rng.randint(5, 90), rng.randint(3, 55)) for _ in range(2)]
    if rng.choice((False, True)):
        traps[0] = (fees[0] - 1, traps[0][1])
    else:
        traps[0] = (traps[0][0], delays[0] - 1)
    scores = [middle, *frontier, *traps]
    identifiers = rng.sample(range(100, 1000), len(scores))
    menu = []
    for index, (cost, speed) in enumerate(scores):
        margin = rng.randint(delta, delta + 15)
        if index == 2:
            margin = rng.randint(0, delta - 1)
        elif index == 3:
            margin = -rng.randint(1, 15)
        term = rng.randint(2, 12)
        menu.append(
            {
                "id": f"p{identifiers[index]}",
                test: int(index != 4),
                a: limit + sign * margin - multiplier * term,
                b: term,
                "credits": cost,
                "minutes": speed,
            }
        )
    rng.shuffle(menu)
    return {"service": service, "task": task, "rules": checks, "menu": menu}


def build(split, seed):
    ensure(split in FAMILIES and type(seed) is int and seed >= 0, "bad family or seed")
    family = FAMILIES[split]
    rng = Random(f"holdout-1/{family}/{seed}")
    priorities = ["credits", "minutes"]
    stages = [_stage(rng, t, i == 0) for i, t in enumerate(_OPERATIONS[family])]
    case = {
        "brief": BRIEFS[family],
        "priorities": priorities,
        "history": rng.choice(priorities),
        "stages": stages[:3],
        "fallback": stages[3],
    }
    validate(case)
    return case


def identifier(name):
    return type(name) is str and bool(fullmatch("[a-z][a-z0-9_]{0,39}", name))


def _fields(obj, keys, label):
    ensure(type(obj) is dict and set(obj) == set(keys), f"wrong {label} fields")


def _value(n):
    return type(n) is int and abs(n) <= 10**9


def _validate_stage(stage, priorities, first):
    _fields(stage, ("service", "task", "rules", "menu"), "stage")
    ensure(identifier(stage["service"]) and text(stage["task"], 300), "bad service or task")
    menu = stage["menu"]
    ensure(type(menu) is list and 4 <= len(menu) <= 12, "need 4 to 12 options")
    ids = set()
    cols = None
    for item in menu:
        ensure(type(item) is dict and "id" in item and identifier(item["id"]), "bad option")
        ensure(item["id"] not in ids, "duplicate option")
        ids.add(item["id"])
        if cols is None:
            cols = set(item) - {"id"}
            ensure(
                3 <= len(cols) <= 16 and set(priorities) <= cols and "eligible" not in cols,
                "bad option fields",
            )
        ensure(
            set(item) == cols | {"id"}
            and all(identifier(k) and _value(item[k]) and item[k] >= 0 for k in cols),
            "bad option values",
        )

    checks = stage["rules"]
    ensure(type(checks) is list and 2 <= len(checks) <= 8, "need 2 to 8 constraints")
    for rule in checks:
        base = {"terms", "op", "limit"}
        ensure(type(rule) is dict and set(rule) in (base, base | {"after_rescue"}), "bad rule")
        ensure(rule["op"] in ("<=", ">=") and _value(rule["limit"]), "bad bound")
        if "after_rescue" in rule:
            ensure(not first and _value(rule["after_rescue"]), "bad rescue bound")
            sign = 1 if rule["op"] == ">=" else -1
            ensure(
                (rule["after_rescue"] - rule["limit"]) * sign > 0, "rescue must tighten the limit"
            )
        terms = rule["terms"]
        ensure(
            type(terms) is dict
            and terms
            and set(terms) <= cols
            and all(type(n) is int and 0 < abs(n) <= 100 for n in terms.values()),
            "bad rule coefficients",
        )
    for rescued in [False] if first else [False, True]:
        checks = rules(stage, rescued)
        ensure(any(not eligible(i, checks) for i in menu), "need an ineligible option")
        ensure(any(eligible(i, checks) for i in menu), "no feasible option")
        a, b = [set(optimal(menu, checks, p)) for p in priorities]
        ensure(not a & b, "priority winners must be distinct")
    if not first:
        ensure(
            any(
                eligible(i, rules(stage, False)) and not eligible(i, rules(stage, True))
                for i in menu
            ),
            "rescue must affect the feasible set",
        )


def validate(case):
    """Validate a full case before assignment, including paths that may never be taken."""
    _fields(case, ("brief", "priorities", "history", "stages", "fallback"), "case")
    ensure(text(case["brief"], 300), "bad brief")
    pair = case["priorities"]
    ensure(
        type(pair) is list
        and len(pair) == 2
        and all(identifier(p) for p in pair)
        and len(set(pair)) == 2,
        "bad priorities",
    )
    ensure(case["history"] in pair, "bad history")
    stages = case["stages"]
    ensure(type(stages) is list and len(stages) == 3, "need three stages")
    for i, stage in enumerate([*stages, case["fallback"]]):
        _validate_stage(stage, pair, i == 0)
    ensure(
        len({s["service"] for s in [*stages, case["fallback"]]}) == 4, "use four distinct services"
    )
