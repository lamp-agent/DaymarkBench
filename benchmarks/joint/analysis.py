"""Evaluate simultaneous time and quality gains under uniform within-task arm margins."""

from collections import Counter, defaultdict
from fractions import Fraction as F
from math import lcm

from daymark.live.catalog import ensure

from .transport import solve

MINUTES = (1, 5, 7, 10, 15)
GRID = {f"{m}:{g}": (m, F(str(g)), "report") for m in MINUTES for g in (0, 0.5)}
PRIMARY = "5:0"
CLOCKS = {k: (5, F(0), k) for k in ("report", "page", "both", "either")}
SENSITIVITY = ("all_graders", "worst", "best", "baseline", "matched")
DESIGNS = {"main": GRID, "clocks": CLOCKS, **{key: {PRIMARY: GRID[PRIMARY]} for key in SENSITIVITY}}
METRICS = (
    "lo",
    "hi",
    "independent",
    "separateLo",
    "separateHi",
    "timeLo",
    "timeHi",
    "gradeLo",
    "gradeHi",
)
FIELDS = ("task", "treated", "minutes", "grade", "baseline", "page", "pay")


def validate(records):
    """No IDs, texts or additional source fields may enter analysis."""
    ensure(type(records) is list and records, "empty sample")
    for row in records:
        ensure(type(row) is dict and set(row) == set(FIELDS), "invalid outcome fields")
        ensure(type(row["treated"]) is bool and row["pay"] in ("linear", "convex"), "invalid arm")
        task = row["task"]
        ensure(type(task) is str and task.isprintable() and 0 < len(task) <= 80, "invalid task")
        for k in ("minutes", "page", "grade", "baseline"):
            x = row[k]
            if x is not None:
                ensure(type(x) in (int, F), "use exact measures")
                ensure((1 <= x <= 7) if k in ("grade", "baseline") else x >= 0, "bad measure")


def support(rows, baseline=False):
    """Retain groups with observations from both assigned arms."""
    groups = defaultdict(lambda: ([], []))
    for r in rows:
        name = r["task"]
        if baseline:
            if r["baseline"] is None:
                continue
            name += " / <4" if r["baseline"] < 4 else " / >=4"
        groups[name][int(r["treated"])].append(r)
    return {k: groups[k] for k in sorted(groups) if all(groups[k])}


def _mask(left, right, test):
    return [[test(c, t) for t in right] for c in left]


def compress(matrix):
    """Retain multiplicities and connectivity of equivalent outcome comparisons only."""
    rows = Counter(map(tuple, matrix))
    columns = Counter(zip(*rows, strict=True))
    order = sorted(columns, key=lambda x: (columns[x], sum(x), x))
    patterns = [
        ("".join("1" if col[i] else "0" for col in order), count)
        for i, count in enumerate(rows.values())
    ]
    return {"capacities": [columns[col] for col in order], "patterns": dict(sorted(patterns))}


def expand(graph, n, m):
    caps = graph["capacities"]
    patterns = graph["patterns"]
    ensure(
        0 < n <= 1000
        and 0 < m <= 1000
        and type(caps) is list
        and all(type(x) is int and x > 0 for x in caps)
        and sum(caps) == m,
        "bad column masses",
    )
    ensure(
        type(patterns) is dict
        and all(
            type(k) is str
            and len(k) == len(caps)
            and set(k) <= {"0", "1"}
            and type(x) is int
            and x > 0
            for k, x in patterns.items()
        )
        and sum(patterns.values()) == n,
        "bad row masses",
    )
    return [
        [bit == "1" for bit, cap in zip(k, caps, strict=True) for _ in range(cap)]
        for k, count in patterns.items()
        for _ in range(count)
    ]


def _event(c, t, m, clock):
    reported = c["minutes"] - t["minutes"] >= m
    if clock == "report":
        return reported
    elapsed = c["page"] - t["page"] >= m
    if clock == "page":
        return elapsed
    return (reported and elapsed) if clock == "both" else (reported or elapsed)


def contrasts(left, right, design):
    """Keep the two clocks and grade together throughout each hypothetical pairing."""
    result = {}
    graphs = {}
    times = {}
    grades = {}
    for key, (m, g, clock) in design.items():
        if (m, clock) not in times:
            times[m, clock] = _mask(left, right, lambda c, t, m=m, clk=clock: _event(c, t, m, clk))
        if g not in grades:
            grades[g] = _mask(left, right, lambda c, t, g=g: t["grade"] - c["grade"] >= g)
        time = times[m, clock]
        quality = grades[g]
        joint = [
            [a and b for a, b in zip(x, y, strict=True)] for x, y in zip(time, quality, strict=True)
        ]
        result[key] = solve(joint)
        if design is GRID and key == PRIMARY:
            graphs = {
                "time": compress(time),
                "quality": compress(quality),
                "joint": compress(joint),
            }
    return {
        **({"graphs": graphs} if graphs else {}),
        "time": {f"{m}:{clock}": solve(matrix) for (m, clock), matrix in times.items()},
        "quality": {str(g): solve(matrix) for g, matrix in grades.items()},
        "joint": result,
    }


def _difference(left, right):
    def avg(rows, k):
        return sum((F(r[k]) for r in rows), F(0)) / len(rows)

    return {
        "minutes": avg(left, "minutes") - avg(right, "minutes"),
        "grade": avg(right, "grade") - avg(left, "grade"),
    }


def _sample(rows):
    return {
        k: [
            sum(int(r["treated"]) == a and (k == "total" or r[k] is None) for r in rows)
            for a in (0, 1)
        ]
        for k in ("total", "minutes", "page", "grade", "baseline")
    }


def _flow(rows, alternate, groups):
    """Count exclusions before and after requiring support in both arms."""
    counts = {}
    for name in DESIGNS:
        population = alternate if name == "all_graders" else rows
        needed = ["minutes"]
        if name not in ("worst", "best"):
            needed.append("grade")
        if name == "clocks":
            needed.append("page")
        if name in ("baseline", "matched"):
            needed.append("baseline")
        counts[name] = []
        for arm in (0, 1):
            offered = [r for r in population if r["treated"] == arm]
            available = sum(all(r[k] is not None for k in needed) for r in offered)
            retained = sum(len(group[arm]) for group in groups[name].values())
            counts[name].append(
                {
                    "missing": len(offered) - available,
                    "unsupported": available - retained,
                    "retained": retained,
                }
            )
    return counts


def _inputs(rows, alternate):
    complete = [r for r in rows if r["minutes"] is not None and r["grade"] is not None]
    baseline = support(complete, True)
    subsets = {
        "main": support(complete),
        "clocks": support([r for r in complete if r["page"] is not None]),
        "all_graders": support(
            [r for r in alternate if r["minutes"] is not None and r["grade"] is not None]
        ),
        "baseline": baseline,
        "matched": support([r for arms in baseline.values() for arm in arms for r in arm]),
    }
    for k in ("worst", "best"):
        completed = [
            r
            if r["grade"] is not None
            else r | {"grade": 7 if r["treated"] == (k == "best") else 1}
            for r in rows
            if r["minutes"] is not None
        ]
        subsets[k] = support(completed)
    return subsets


def collect(rows, alternate):
    """Keep task aggregates and primary comparisons grouped by identical patterns."""
    validate(rows)
    validate(alternate)

    def frozen(r):
        return tuple(r[k] for k in ("task", "pay", "treated", "minutes", "page"))

    ensure(
        list(map(frozen, rows)) == list(map(frozen, alternate)),
        "grader check changed sample or time",
    )
    groups = _inputs(rows, alternate)
    blocks = {}
    for name, design in DESIGNS.items():
        ensure(groups[name], "no joint support")
        cells = {}
        for task, (left, right) in groups[name].items():
            cell = {"n": [len(left), len(right)], **contrasts(left, right, design)}
            # No grade or time differences for small subgroups in the public arithmetic.
            if name == "main":
                cell["delta"] = {k: str(v) for k, v in _difference(left, right).items()}
            cells[task] = cell
        blocks[name] = cells

    # Aggregate means outside the transport solver, with task weights fixed before rounding.
    def weighted(cells):
        size = sum(len(a) + len(b) for a, b in cells.values())
        total = {"minutes": F(0), "grade": F(0)}
        for a, b in cells.values():
            for k, v in _difference(a, b).items():
                total[k] += F(len(a) + len(b), size) * v
        return {k: str(v) for k, v in total.items()}

    return {
        "sample": _sample(rows),
        "alternate": _sample(alternate),
        "flow": _flow(rows, alternate, groups),
        "blocks": blocks,
        "means": {name: weighted(groups[name]) for name in DESIGNS},
    }


def _integer(x):
    return type(x) is int and x >= 0


def _audit(n, m, record):
    ensure(
        set(record) == {"lower", "upper", "edges", "units", "max_cut", "complement_cut"},
        "bad fields",
    )
    unit = lcm(n, m)
    lo, hi, edges = (record[k] for k in ("lower", "upper", "edges"))
    ensure(
        all(map(_integer, (lo, hi, edges, record["units"]))) and unit == record["units"],
        "bad count",
    )
    for key, required, hits in (
        ("max_cut", hi, edges),
        ("complement_cut", unit - lo, n * m - edges),
    ):
        cut = record[key]
        ensure(type(cut) is list and len(cut) == 2 and all(map(_integer, cut)), "bad cut")
        a, b = cut
        ensure(
            a <= n and b <= m and required == (n - a) * (unit // n) + b * (unit // m),
            "cut capacity",
        )
        ensure(0 <= hits <= n * m - a * (m - b), "too many edges across cut")
    lower, upper, rate = F(lo, unit), F(hi, unit), F(edges, n * m)
    ensure(0 <= lower <= rate <= upper <= 1, "infeasible independent assignment")
    return lower, upper, rate


def _cell(cell, design):
    n, m = cell["n"]
    ensure(all(_integer(x) and x > 0 for x in (n, m)), "empty cell")
    if design is GRID:
        ensure(set(cell["graphs"]) == {"joint", "time", "quality"}, "incomplete primary graphs")
        for field, key in (("joint", PRIMARY), ("time", "5:report"), ("quality", "0")):
            ensure(
                solve(expand(cell["graphs"][field], n, m)) == cell[field][key],
                "primary graph differs",
            )
    ensure(
        set(cell["joint"]) == set(design)
        and set(cell["time"]) == {f"{v[0]}:{v[2]}" for v in design.values()}
        and set(cell["quality"]) == {str(v[1]) for v in design.values()},
        "incomplete design",
    )
    values = {}
    for k, (minutes, quality, clock) in design.items():
        lt, ut, pt = _audit(n, m, cell["time"][f"{minutes}:{clock}"])
        lq, uq, pq = _audit(n, m, cell["quality"][str(quality)])
        lo, hi, p = _audit(n, m, cell["joint"][k])
        L, U = max(F(0), lt + lq - 1), min(ut, uq)
        ensure(
            L <= lo <= min(lt, lq) and hi <= U and hi >= ut + lq - 1 and hi >= uq + lt - 1,
            "marginal bounds",
        )
        ensure(max(0, pt + pq - 1) <= p <= min(pt, pq), "joint density")
        values[k] = dict(zip(METRICS, (lo, hi, p, L, U, lt, ut, lq, uq), strict=True))
    for field, levels in (
        ("quality", {k: (F(k), "grade") for k in cell["quality"]}),
        ("time", {k: (int(k.split(":")[0]), k.split(":")[1]) for k in cell["time"]}),
    ):
        records = cell[field]
        for a, (ag, ac) in levels.items():
            for b, (bg, bc) in levels.items():
                if ag >= bg and (ac == bc or ac == "both" or bc == "either"):
                    ensure(
                        all(records[a][k] <= records[b][k] for k in ("lower", "upper", "edges")),
                        "inconsistent marginal nesting",
                    )
    # Threshold and joint-clock checks follow from inclusion of eligible edges.
    for a, (am, ag, ac) in design.items():
        for b, (bm, bg, bc) in design.items():
            if am >= bm and ag >= bg and (ac == bc or ac == "both" or bc == "either"):
                ensure(
                    all(values[a][k] <= values[b][k] for k in ("lo", "hi", "independent")),
                    "inconsistent nesting",
                )
    if "both" in design:
        p = {k: v["independent"] for k, v in values.items()}
        ensure(p["both"] + p["either"] == p["page"] + p["report"], "clock intersection")
        q = {k: cell["time"][f"5:{k}"]["edges"] for k in values}
        ensure(q["both"] + q["either"] == q["page"] + q["report"], "clock time intersection")
    return values


def _aggregate(cells, design, delta=None, checked=None):
    n = sum(c["n"][0] for c in cells.values())
    m = sum(c["n"][1] for c in cells.values())
    ensure(n and m, "empty analysis")
    weighted = [(F(sum(c["n"]), n + m), c) for c in cells.values()]
    measures = [
        (F(sum(c["n"]), n + m), checked[k] if checked is not None else _cell(c, design))
        for k, c in cells.items()
    ]
    if delta is None:
        delta = {k: sum(w * F(c["delta"][k]) for w, c in weighted) for k in ("minutes", "grade")}
    out = {}
    for key in design:
        mean = {k: sum(w * row[key][k] for w, row in measures) for k in METRICS}
        out[key] = {
            "control": n,
            "treated": m,
            "n": n + m,
            **{k: round(float(F(x)), 10) for k, x in (delta | mean).items()},
            "majority": mean["lo"] > F(1, 2),
        }
    return out


def summarize(data):
    """Audit aggregate arithmetic. Reproducing the edge sets requires the original source files."""
    blocks = data["blocks"]
    ensure(set(blocks) == set(data["means"]) == set(data["flow"]) == set(DESIGNS), "wrong studies")
    for key in ("sample", "alternate"):
        count = data[key]
        ensure(set(count) == {"total", "minutes", "grade", "page", "baseline"}, "bad flow")
        for v in count.values():
            ensure(
                len(v) == 2
                and all(_integer(x) and x <= s for x, s in zip(v, count["total"], strict=True)),
                "bad missing counts",
            )
    for field in ("total", "minutes", "page"):
        ensure(data["sample"][field] == data["alternate"][field], "unexpected grader difference")
    main = blocks["main"]
    checked = {k: _cell(c, GRID) for k, c in main.items()}
    all_rows = {
        k: _aggregate(blocks[k], design, data["means"][k], checked if k == "main" else None)
        for k, design in DESIGNS.items()
    }
    for name, cell_set in blocks.items():
        delta = data["means"][name]
        ensure(
            set(delta) == {"minutes", "grade"} and abs(F(delta["grade"])) <= 6, "bad differences"
        )
        for field in ("minutes", "grade"):
            if name == "main":
                total = sum(sum(c["n"]) for c in main.values())
                exact = sum(sum(c["n"]) * F(c["delta"][field]) for c in main.values()) / total
                ensure(exact == F(delta[field]), "main means")
        if name in ("matched", "clocks"):
            for task, c in cell_set.items():
                ensure(
                    task in main
                    and all(x <= y for x, y in zip(c["n"], main[task]["n"], strict=True)),
                    "new comparison observations",
                )
                if c["n"] == main[task]["n"]:
                    for key, a, b in (
                        ("joint", PRIMARY if name == "matched" else "report", PRIMARY),
                        ("time", "5:report", "5:report"),
                        ("quality", "0", "0"),
                    ):
                        ensure(c[key][a] == main[task][key][b], "changed common observations")
            if sum(sum(c["n"]) for c in cell_set.values()) == all_rows["main"][PRIMARY]["n"]:
                ensure(delta == data["means"]["main"], "changed common means")
    ensure(
        main.keys() <= blocks["worst"].keys() == blocks["best"].keys(),
        "different missing grade supports",
    )
    low, high = data["means"]["worst"], data["means"]["best"]
    ensure(
        low["minutes"] == high["minutes"] and F(low["grade"]) <= F(high["grade"]), "missing means"
    )
    if not any(data["sample"]["page"]):
        ensure(main.keys() == blocks["clocks"].keys(), "lost fully timed tasks")
    for task, c in blocks["worst"].items():
        b = blocks["best"][task]
        ensure(c["n"] == b["n"] and c["time"] == b["time"], "different missing sets")
        for field in ("edges", "lower", "upper"):
            ensure(c["joint"][PRIMARY][field] <= b["joint"][PRIMARY][field], "missing direction")
            ensure(
                c["quality"]["0"][field] <= b["quality"]["0"][field], "missing quality direction"
            )
        if task in main:
            ref = main[task]
            ensure(all(i <= j for i, j in zip(ref["n"], c["n"], strict=True)), "lost timed cases")
            if ref["n"] == c["n"]:
                for key, test in (("quality", "0"), ("time", "5:report"), ("joint", PRIMARY)):
                    ensure(
                        c[key][test] == b[key][test] == ref[key][test], "changed complete grades"
                    )
    ensure(
        {task: cell["n"] for task, cell in blocks["matched"].items()}
        == {
            task: [
                sum(
                    v["n"][i]
                    for k, v in blocks["baseline"].items()
                    if k.rsplit(" / ", 1)[0] == task
                )
                for i in range(2)
            ]
            for task in {k.rsplit(" / ", 1)[0] for k in blocks["baseline"]}
        },
        "changed baseline support",
    )
    for k, rows in all_rows.items():
        ensure(type(data["flow"][k]) is list and len(data["flow"][k]) == 2, "wrong arm count")
        one = next(iter(rows.values()))
        c = data["alternate" if k == "all_graders" else "sample"]
        for i, arm in enumerate(("control", "treated")):
            minimum = max(
                c["minutes"][i],
                c["page"][i] if k == "clocks" else 0,
                c["baseline"][i] if k in ("matched", "baseline") else 0,
                c["grade"][i] if k not in ("worst", "best") else 0,
            )
            flow = data["flow"][k][i]
            maximum = (
                c["minutes"][i]
                + (c["page"][i] if k == "clocks" else 0)
                + (c["baseline"][i] if k in ("matched", "baseline") else 0)
                + (c["grade"][i] if k not in ("worst", "best") else 0)
            )
            ensure(
                set(flow) == {"missing", "unsupported", "retained"}
                and all(map(_integer, flow.values()))
                and flow["retained"] == one[arm]
                and minimum <= flow["missing"] <= maximum
                and sum(flow.values()) == c["total"][i],
                "impossible flow",
            )
    ensure(
        data["flow"]["baseline"] == data["flow"]["matched"]
        and data["flow"]["worst"] == data["flow"]["best"],
        "different eligibility",
    )
    primary = data["flow"]["main"]
    for key, field in (("clocks", "page"), ("baseline", "baseline"), ("worst", "grade")):
        extra = data["flow"][key]
        for i in range(2):
            change = extra[i]["missing"] - primary[i]["missing"]
            ensure(
                0 <= (-change if key == "worst" else change) <= data["sample"][field][i],
                "inconsistent missing cases",
            )
        if key != "baseline" and all(
            a["missing"] == b["missing"] for a, b in zip(primary, extra, strict=True)
        ):
            ensure(
                extra == primary and data["means"][key] == data["means"]["main"],
                "changed complete sample",
            )
            if key == "worst":
                ensure(data["means"]["best"] == data["means"]["main"], "changed complete sample")
    tasks = [
        {"name": k, **_aggregate({k: c}, GRID, checked=checked)[PRIMARY]}
        for k, c in sorted(main.items())
    ]
    deleted = [
        {
            "omitted": task,
            **_aggregate({k: v for k, v in main.items() if k != task}, GRID, checked=checked)[
                PRIMARY
            ],
        }
        for task in sorted(main)
        if len(main) > 1
    ]
    return {
        "grid": all_rows["main"],
        "clocks": all_rows["clocks"],
        "tasks": tasks,
        "sensitivity": {k: all_rows[k][PRIMARY] for k in SENSITIVITY},
        "drop_one": deleted,
    }
