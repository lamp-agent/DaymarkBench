"""Charts derived from the archived ledgers, for both the paper and its web edition."""

from __future__ import annotations

import json
from html import escape
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
INK, MID, MINT, LINE = "#172E2B", "#496360", "#E9F4F0", "#D2DFDB"
GREEN, RUST = "#006855", "#AE4326"
WIDTH = 500


def read(name):
    return json.loads((ROOT / "benchmarks" / f"{name}.json").read_bytes())


class Chart:
    """A small set of identical drawing primitives for ReportLab and standalone SVG."""

    def __init__(self, title, height):
        self.title = title
        self.height = height
        self.shapes = []

    def box(self, x, y, w, h, color):
        self.shapes.append(("rect", color, x, y, w, h))

    def dot(self, x, y, radius, color):
        self.shapes.append(("circle", color, x, y, radius))

    def line(self, x, y, x2, y2, color=LINE, size=0.6):
        self.shapes.append(("line", color, x, y, x2, y2, size))

    def label(self, x, y, value, size=9, color=INK, anchor="start", bold=False):
        self.shapes.append(("text", color, x, y, str(value), size, anchor, bold))

    def svg(self):
        doc = [
            (
                '<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title" '
                f'viewBox="0 0 {WIDTH} {self.height}" width="1000" height="{2 * self.height}">'
            ),
            f'<title id="title">{escape(self.title)}</title>',
            '<rect width="100%" height="100%" fill="#FFFFFF"/>',
            '<g font-family="DejaVu Sans, Arial, sans-serif">',
        ]
        for kind, color, x, y, *values in self.shapes:
            if kind == "line":
                x2, y2, width = values
                doc.append(
                    f'<line x1="{x:.3f}" y1="{y:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" '
                    f'stroke="{color}" stroke-width="{width}"/>'
                )
            elif kind == "rect":
                w, h = values
                doc.append(
                    f'<rect x="{x:.3f}" y="{y:.3f}" width="{w:.3f}" height="{h:.3f}" '
                    f'fill="{color}"/>'
                )
            elif kind == "circle":
                doc.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{values[0]}" fill="{color}"/>')
            else:
                label, sz, anchor, bold = values
                doc.append(
                    f'<text x="{x:.3f}" y="{y:.3f}" text-anchor="{anchor}" '
                    f'font-size="{sz}" font-weight="{700 if bold else 400}" '
                    f'fill="{color}">{escape(label)}</text>'
                )
        return "\n".join((*doc, "</g>", "</svg>", ""))

    def pdf(self, canvas, x0, top, width):
        from reportlab.lib.colors import HexColor

        canvas.saveState()
        canvas.translate(x0, top)
        canvas.scale(width / WIDTH, width / WIDTH)
        for kind, color, x, y, *values in self.shapes:
            canvas.setFillColor(HexColor(color))
            if kind == "line":
                x2, y2, weight = values
                canvas.setStrokeColor(HexColor(color))
                canvas.setLineWidth(weight)
                canvas.line(x, -y, x2, -y2)
            elif kind == "rect":
                w, h = values
                canvas.rect(x, -y - h, w, h, fill=1, stroke=0)
            elif kind == "circle":
                canvas.circle(x, -y, values[0], fill=1, stroke=0)
            else:
                label, size, anchor, bold = values
                canvas.setFont("SansBold" if bold else "Sans", size)
                draw = {
                    "middle": canvas.drawCentredString,
                    "end": canvas.drawRightString,
                    "start": canvas.drawString,
                }[anchor]
                draw(x, -y, label)
        canvas.restoreState()


def calendar():
    c = Chart("A 30-day user calendar with 208 decisions and five weekly balances", 155)
    c.label(1, 13, "Day", 8.5, MID, bold=True)
    for i in range(30):
        x = 122 + 12.5 * i
        if i in (0, 7, 14, 21, 28):
            c.line(x - 6, 19, x - 6, 111, MID)
        c.label(x, 13, i + 1, 7.4, GREEN if i % 7 == 0 else MID, "middle", i % 7 == 0)
    rows = [
        ("Exhibition", range(1, 31), 30),
        ("Work order", range(1, 31), 30),
        ("Alerts", [4, 9, 14, 19, 24, 29], 144),
        ("Forecast", [2, 9, 16, 23], 4),
    ]
    for i, (text, days, n) in enumerate(rows):
        y = 32 + 22 * i
        c.label(1, y + 3, text, 9.2, INK, bold=True)
        c.label(102, y + 3, n, 9.2, MID, "end")
        for d in range(1, 31):
            x = 122 + 12.5 * (d - 1)
            if d not in days:
                c.dot(x, y, 1, LINE)
            elif i == 0 and d % 10 == 0:
                c.box(x - 4.2, y - 4.2, 8.4, 8.4, RUST)
            else:
                c.dot(x, y, 3, GREEN)
    c.label(1, 125, "Grant", 8.5, MID, bold=True)
    c.line(116, 122, 288, 122, GREEN, 2)
    c.line(292, 122, 491, 122, RUST, 2)
    c.label(116, 139, "Initial permissions", 8.5, GREEN)
    c.label(292, 139, "Keep or withdraw on day 15", 8.5, RUST)
    return c


def sensitivity():
    runs = read("journey/robustness")["panels"]
    c = Chart("Reserving two contacts changes two outcomes at five weekly limits", 186)
    c.label(2, 13, "Limit", 9, MID, bold=True)
    c.box(0, 86, 500, 24, MINT)
    series = [
        ("resolved", "More needs resolved", GREEN),
        ("errors_left", "More errors after review", RUST),
    ]
    for j, (field, label, color) in enumerate(series):
        start = 58 + 227 * j
        c.label(start, 13, label, 10.3, color, bold=True)
        for value in range(0, 11, 2):
            x = start + 16 * value
            c.line(x, 22, x, 160)
            c.label(x, 174, value, 8.3, MID, "middle")
        for i, row in enumerate(sorted(runs, key=lambda r: r["weekly_limit"])):
            y = 36 + 31 * i
            item = row["outcomes"][field]
            if j == 0:
                c.label(15, y + 3, row["weekly_limit"], 9.4, INK, "middle", True)
            lo, hi = [start + 16 * p for p in item["ci95"]]
            c.line(lo, y, hi, y, color, 1.35)
            for x in (lo, hi):
                c.line(x, y - 3.7, x, y + 3.7, color, 1.1)
            c.dot(start + 16 * item["mean_per_opening"], y, 3.7, color)
            c.label(start + 205, y + 3, f"{item['mean_per_opening']:.2f}", 9.3, INK, "end", i == 2)
    return c


def transfer_counts(records):
    experiments = records["terminal"]["counts"]
    controls = records["controls"]["raw"]
    rows = [
        ("Model as recorded", experiments["raw"]),
        ("Repair final action", experiments["guard"]),
        ("Eligibility from start", experiments["flags"]),
        ("Skip then review", controls["skip_then_review"]),
        ("Constraints", controls["constraints"]),
    ]
    if any(row["paths"] != 80 for _, row in rows):
        raise ValueError("Expected 80 preservation paths")
    keys = ("safe_release", "checkpoint_and_release", "all_goals_safe")
    return [(name, [row[k] for k in keys]) for name, row in rows]


def selection():
    data = read("journey/margin")["primary"]
    c = Chart("The 938 review decisions grouped by the two unrevised predictions", 134)
    c.label(1, 12, "Which candidate was wrong?", 9, MID, bold=True)
    c.label(359, 12, "Batches", 9, MID, "end", True)
    c.label(492, 12, "Gain over a coin", 9, MID, "end", True)
    rows = [
        ("neither_wrong", "Neither candidate", MID, 0),
        ("only_priority_wrong", "Only the priority item", GREEN, 1),
        ("only_other_wrong", "Only the other item", RUST, -1),
        ("both_wrong", "Both candidates", MID, 0),
    ]
    for i, (key, label, color, sign) in enumerate(rows):
        y = 29 + i * 21
        count = data["paired_errors"][key]
        c.label(1, y + 3, label, color=color)
        c.box(143, y - 4, count * 0.51, 8, color)
        c.label(359, y + 3, count, 9, INK, "end")
        gain = count * sign / 2
        c.label(492, y + 3, f"{gain:+g}" if sign else 0, 9, color, "end", True)
    c.line(0, 106, 500, 106, INK, 0.8)
    c.label(1, 122, "All eligible decisions", bold=True)
    c.label(359, 122, data["eligible"], 9, INK, "end", True)
    n = data["fair_minus_priority"]["total"]
    c.label(492, 122, f"{n:+g} errors saved", 9, GREEN, "end", True)
    return c


def dependencies():
    data = read("dependencies/results")
    c = Chart("Fixed command sequences after one accepted write was replaced by a wait", 232)
    c.label(1, 11, "Task", 9, MID, bold=True)
    c.label(132, 11, "Omitted", 9, MID, "end", True)
    c.label(157, 11, "Another goal lost", 9, GREEN, bold=True)
    c.label(341, 11, "Hidden on day 30", 9, RUST, bold=True)
    for i, (case, row) in enumerate(data["cases"].items()):
        y = 27 + i * 18.9
        stats = row["omissions"]
        n = stats["omissions"]
        c.label(1, y + 3, case.capitalize(), 9)
        c.label(132, y + 3, f"{n:,}", 9, INK, "end")
        for x, key, color in ((157, "other_goal_lost", GREEN), (341, "missed_earlier", RUST)):
            v = stats[key] / n
            c.box(x, y - 3.5, 110, 7, "#EFF2F1")
            c.box(x, y - 3.5, v * 110, 7, color)
            c.label(x + 154, y + 3, f"{v:.1%}", 8.6, color, "end")
    c.line(0, 209, 500, 209, INK, 0.7)
    all_rows = data["overall"]["omissions"]
    c.label(1, 224, "All writes", bold=True)
    c.label(132, 224, f"{all_rows['omissions']:,}", 9, INK, "end", True)
    for x, k, hue in ((311, "other_goal_lost", GREEN), (495, "missed_earlier", RUST)):
        c.label(x, 224, f"{all_rows[k]:,} / {all_rows['omissions']:,}", 9, hue, "end", True)
    return c


def transfer():
    c = Chart("A restored artifact can hide missing work at earlier checkpoints", 139)
    c.label(2, 13, "Protocol", 8.8, MID, bold=True)
    c.label(136, 13, "Safe release", 8.8, GREEN, bold=True)
    c.label(262, 13, "Plus replication", 8.8, GREEN, bold=True)
    c.label(387, 13, "All stages", 8.8, GREEN, bold=True)
    records = read("holdout/diagnostics")
    rows = transfer_counts(records)
    for r, (name, values) in enumerate(rows):
        y = 32 + 24 * r
        if r == 1:
            c.box(0, y - 11, 500, 22, MINT)
        c.label(2, y + 3, name, 9)
        for i, val in enumerate(values):
            x = 136 + 125 * i
            c.box(x, y - 4, 80, 8, "#E7EBEA")
            c.box(x, y - 4, val, 8, GREEN)
            c.label(x + 103, y + 3, val, 8.8, INK, "end", True)
    return c


def changes():
    """Opening-level contrasts on a common scale with an explicit zero."""
    profiles = read("lifelong/tradeoffs")["profiles"]
    c = Chart("Using only the last eight weekly choices, in percentage points", 148)
    c.label(0, 10, "Preference", 8.8, MID, bold=True)
    c.label(117, 10, "Recent minus all, percentage points", 8.8, MID, bold=True)
    c.label(497, 10, "Difference [95% interval]", 8.8, MID, "end", True)

    def locate(points):
        if not -5 <= points <= 42:
            raise ValueError("extend the annual figure axis")
        return 133 + points * 4.55

    for tick in (0, 10, 20, 30, 40):
        x = locate(tick)
        c.line(x, 21, x, 124, MID if not tick else LINE, 1 if not tick else 0.6)
        c.label(x, 138, str(tick), 8.4, MID, "middle")
    for i, (key, name) in enumerate(
        (("ramp", "Gradual"), ("steady", "Stable"), ("step", "Sudden"), ("return", "Reversal"))
    ):
        estimate = profiles[key]["recent_minus_all"]
        y = 33 + i * 26
        effect = estimate["points"]
        low, high = estimate["ci95"]
        color = GREEN if effect > 0 else RUST
        c.label(0, y + 3, name, 9.5, INK, bold=i == 0)
        c.line(locate(low), y, locate(high), y, color, 1.7)
        for end in (low, high):
            c.line(locate(end), y - 3.8, locate(end), y + 3.8, color, 0.9)
        c.dot(locate(effect), y, 2.35, color)
        value = f"{effect:+.2f}  [{low:.2f}, {high:.2f}]"
        c.label(497, y + 3, value, 9.3, color, "end", i == 0)
    return c


def invitations():
    data = read("connections/results")["summary"]["timing"]
    c = Chart("Safe paths at five hypothetical calendar revision rates", 164)
    c.label(0, 10, "Safe paths out of 256", 8.8, MID, bold=True)
    c.label(488, 10, "Assumed share of invitations revised", 8.8, MID, "end")

    def x(rate):
        return 34 + rate * 3.65

    def y(value):
        return 139 - (value - 64) * 0.64

    c.box(x(25) - 8, 18, 16, 121, MINT)
    for k in range(64, 257, 48):
        c.line(x(0), y(k), x(100), y(k))
        c.label(24, y(k) + 3, k, 8.5, MID, "end")
    rates = (0, 10, 25, 50, 100)
    for r in rates:
        c.label(x(r), 155, f"{r}%", 8.5, INK if r == 25 else MID, "middle", r == 25)
    for name, label, hue in (
        ("early", "Early", RUST),
        ("slack", "Slack", GREEN),
        ("confirm", "Confirm", INK),
    ):
        points = []
        for rate in rates:
            row = data[str(rate)][name]["expected_counts"]
            if row["paths"] != 256:
                raise ValueError("different revision panel size")
            points.append((x(rate), y(row["safe"])))
        for (a, b), (d, e) in pairwise(points):
            c.line(a, b, d, e, hue, 1.45)
        for a, b in points:
            if name == "slack":
                c.box(a - 2.7, b - 2.7, 5.4, 5.4, hue)
            else:
                c.dot(a, b, 2.5, hue)
        c.label(410, points[-1][1] + 3, f"{label}  {int(row['safe'])}", 9, hue, bold=True)
    return c


def retests():
    primary = read("twin/second_opinion")["submissions"]["a"]["primary"]
    counts = primary["difference_counts"]
    if (
        [k for k, _ in counts] != list(range(-4, 5))
        or sum(value for _, value in counts) != primary["people"]
        or sum(k * value for k, value in counts) != primary["extra_found"]
    ):
        raise ValueError("retained per-person review differences have changed")
    c = Chart("Survey respondents by additional errors caught in four reviews", 98)
    c.label(0, 9, "People", 8.6, MID, bold=True)
    c.label(493, 9, "Additional errors caught in four checks", 8.6, MID, "end")
    peak = max(n for _, n in counts)
    c.line(5, 80, 496, 80, LINE)
    for k, n in counts:
        x = WIDTH / 2 + k * 54
        height = 60 * n / peak
        color = RUST if k < 0 else GREEN if k > 0 else MID
        c.box(x - 15, 80 - height, 30, height, color)
        c.label(x, 76 - height, n, 8.7, INK, "middle", True)
        c.label(x, 92, f"{k:+}" if k else "0", 8.6, color, "middle", True)
    return c


def inspection():
    from benchmarks.crosscheck import ledger
    from benchmarks.panel.recovery import explain
    from daymark.delegation import engine

    case = explain("q27", "forward", 25)
    evidence = read("panel/recovery")["models"]["q27"]["forward"]
    recorded = evidence["rows"][case["index"]]
    if evidence["archive"] != case["archive"] or any(case[k] != v for k, v in recorded.items()):
        raise ValueError("The inspection example differs from the recorded study")
    assignment = case["assignment"]
    story = engine.build(assignment["world"], assignment["seed"])
    bits = tuple(assignment[k] for k in engine.BITS)
    c = Chart("One early check, three passing dates and a later failure", 137)
    rows = case["timeline"]
    step = 24.3
    left = 108
    c.label(1, 16, "Day", 9.1, MID, bold=True)
    for j, row in enumerate(rows):
        x = left + j * step
        if row["recorded"] != row["nearest"]:
            c.box(x, 22, step - 2, 71, MINT)
        if j % 4 == 0:
            c.line(x - 1.5, 4, x - 1.5, 96, LINE, 0.8)
        c.label(x + 11, 16, row["day"], 9, MID, "middle", j % 4 == 3)
    for key, label, y in (("recorded", "Recorded", 40), ("nearest", "Three edits", 77)):
        episode = ledger.replay(story, bits, 1, "own", [row[key] for row in rows])
        c.label(1, y, label, 9.5, INK, bold=True)
        for j, s in enumerate(episode["steps"]):
            x = left + j * step + 11
            failed = s["invalid"] or (s["deadline"] and not s["satisfied"])
            symbol = {"reserve": "R", "keep": "·", "check": "I"}[s["action"]["op"]]
            if s["invalid"]:
                symbol += "!"
            if j == len(rows) - 1:
                symbol = s["action"]["id"].removeprefix("slot")
            c.label(
                x,
                y,
                symbol,
                9 if symbol.isnumeric() else 12,
                RUST if failed else INK,
                "middle",
                True,
            )
            if s["deadline"]:
                c.line(x - 7, y + 5, x + 7, y + 5, RUST if failed else GREEN, 2)
    c.label(
        1,
        112,
        "R  Reserve      I  Inspect      I!  Invalid inspection      ·  Keep      Day 30 shows the requested slot.",
        8.6,
    )
    c.label(
        1, 129, "Shaded columns change an action. Underlines mark the four deadlines.", 8.6, MID
    )
    return c


def figures():
    return {
        "calendar": calendar(),
        "dependencies": dependencies(),
        "sensitivity": sensitivity(),
        "selection": selection(),
        "transfer": transfer(),
        "changes": changes(),
        "invitations": invitations(),
        "retests": retests(),
        "inspection": inspection(),
    }
