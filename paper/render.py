"""Typeset the research paper directly from its Markdown text and verified result files."""

from __future__ import annotations

import argparse
import re
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from . import tables
from .figures import GREEN, HERE, INK, LINE, MID, MINT, ROOT, WIDTH, figures

W, H = A4
LEFT = 55
SPAN = W - 2 * LEFT
BOTTOM = 55
REPO = "https://github.com/lamp-agent/DaymarkBench/"
REVISION = "v2.0.0rc1"
WEB = "https://lamp-agent.github.io/DaymarkBench/"
PAPER = HERE / "DaymarkBench.pdf"
SOURCE = HERE / "manuscript.md"
LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
TT = re.compile(r"(\*\*[^*]+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")


def register():
    root = Path(reportlab.__file__).parent / "fonts"
    for key, name in [("Sans", "Vera.ttf"), ("SansBold", "VeraBd.ttf")]:
        pdfmetrics.registerFont(TTFont(key, str(root / name)))
    pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="SansBold")


def resolve(location):
    target = urlsplit(location)
    if target.scheme == "https":
        return location
    path = (HERE / target.path).resolve()
    if not path.is_file() or ROOT not in path.parents:
        raise ValueError(f"Missing local reference {location}")
    url = f"{REPO}blob/{REVISION}/{path.relative_to(ROOT).as_posix()}"
    return url + ("#" + target.fragment if target.fragment else "")


def styled(text):
    def prose(value):
        # The built-in Times fonts delegate U+2212 to an unembedded Symbol face.
        # Some viewers show a blank there, changing the meaning of an interval.
        return escape(value).replace("−", '<font name="Sans">−</font>')

    parts = []
    for piece in TT.split(text):
        link = LINK.fullmatch(piece)
        if link:
            url = escape(resolve(link[2]), quote=True)
            parts.append(f'<a href="{url}" color="{GREEN}"><u>{prose(link[1])}</u></a>')
        elif piece.startswith("**") and piece.endswith("**"):
            parts.append("<b>" + prose(piece[2:-2]) + "</b>")
        elif piece.startswith("`") and piece.endswith("`"):
            parts.append('<font name="Courier" size="9">' + escape(piece[1:-1]) + "</font>")
        else:
            parts.append(prose(piece))
    return "".join(parts)


def label(c, x, y, text, font="Sans", size=9, color=INK, end=False):
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    draw = c.drawRightString if end else c.drawString
    draw(x, y, text)


def rule(c, y, color=LINE, weight=0.6):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(weight)
    c.line(LEFT, y, W - LEFT, y)


def header(c, number, total, title):
    c.bookmarkPage(f"p{number}")
    c.addOutlineEntry(title, f"p{number}", 0)
    c.setFillColor(HexColor(GREEN))
    c.circle(LEFT + 5, H - 30, 5, fill=1, stroke=0)
    c.setLineWidth(1)
    c.setStrokeColor(HexColor("#FFFFFF"))
    c.line(LEFT, H - 31, LEFT + 10, H - 31)
    c.line(LEFT + 2, H - 33, LEFT + 8, H - 33)
    label(c, LEFT + 16, H - 33, "DaymarkBench", "SansBold", 9.7, GREEN)
    label(c, W - LEFT, H - 33, "PERSONAL AGENT EVALUATION", "Sans", 7.6, MID, True)
    rule(c, H - 44)
    rule(c, 43)
    label(c, LEFT, 27, "DaymarkBench contributors", size=8.1, color=MID)
    label(c, LEFT + 142, 27, "Study materials and results", "Sans", 8.1, GREEN)
    c.linkURL(WEB, (LEFT + 140, 23, LEFT + 264, 38), relative=0)
    label(c, W - LEFT, 27, f"{number:02d}  /  {total:02d}", "SansBold", 8.1, MID, True)


def para(c, y, text, size=11.7, font="Times-Roman", color=INK, gap=8, leading=None):
    p = Paragraph(
        styled(text),
        ParagraphStyle(
            name="body",
            fontName=font,
            fontSize=size,
            leading=leading or size * 1.32,
            textColor=HexColor(color),
            alignment=TA_LEFT,
            splitLongWords=0,
            spaceShrinkage=0,
            embeddedHyphenation=0,
        ),
    )
    _, height = p.wrap(SPAN, H)
    if any(
        line.extraSpace < -0.01 if hasattr(line, "extraSpace") else line[0] < -0.01
        for line in p.blPara.lines
    ):
        raise ValueError(f"Unbreakable line: {text[:60]}")
    p.drawOn(c, LEFT, y - height)
    return y - height - gap


def table(c, y, block):
    rows = [[v.strip() for v in row.strip().strip("|").split("|")] for row in block.splitlines()]
    if not all(len(r) == len(rows[0]) for r in rows):
        raise ValueError("Inconsistent column count")
    align = [v.endswith(":") for v in rows.pop(1)]
    size = 9.25
    padding = 6
    while True:
        widths = [
            max(
                pdfmetrics.stringWidth(r[i], "Sans" if j else "SansBold", size)
                for j, r in enumerate(rows)
            )
            + padding * 2
            for i in range(len(align))
        ]
        if sum(widths) <= SPAN:
            break
        size -= 0.15
        if size < 7.6:
            raise ValueError(f"Table too wide: {rows[0]}")
    extra = SPAN - sum(widths)
    widths = [
        w + extra * (0.35 if i == 0 else 0.65 / (len(align) - 1)) for i, w in enumerate(widths)
    ]
    height = size + (9.3 if len(rows) < 11 else 7.8)
    rule(c, y, GREEN, 0.85)
    for j, row in enumerate(rows):
        if j == 0 or j % 2 == 0:
            c.setFillColor(HexColor(MINT if j == 0 else "#F5F7F6"))
            c.rect(LEFT, y - height, SPAN, height, fill=1, stroke=0)
        x = LEFT
        for col, val in enumerate(row):
            numeric = align[col]
            x0 = x + widths[col] - padding if numeric else x + padding
            label(
                c,
                x0,
                y - height * 0.5 - size * 0.34,
                val,
                "Sans" if j else "SansBold",
                size,
                INK if j else GREEN,
                numeric,
            )
            x += widths[col]
        y -= height
    rule(c, y, MID)
    return y - 10


def page(c, title, body, charts, number, total):
    header(c, number, total, title)
    y = H - 63
    if number == 1:
        top, subtitle = title.split(" — ", 1)
        y = para(c, y, top, 34, "SansBold", GREEN, 5, 39)
        y = para(c, y, subtitle, 23.5, "Times-Roman", INK, 14, 26.7)
        y = para(
            c,
            y,
            f"DaymarkBench contributors     /     Research report     /     {REVISION}",
            9,
            "Sans",
            MID,
            17,
        )
        rule(c, y, GREEN, 1.1)
        y -= 15
    else:
        y = para(c, y, title, 23.5, "Times-Bold", INK, 12, 26)
    for part in re.split(r"\n\s*\n", body.strip()):
        if not part:
            continue
        if part.startswith("### "):
            y = para(c, y - 3, part[4:], 11, "SansBold", GREEN, 6, 14)
        elif part.startswith("|"):
            y = table(c, y - 4, part)
        elif part.startswith("!["):
            key = Path(LINK.fullmatch(part[1:])[2]).stem
            charts[key].pdf(c, LEFT, y, SPAN)
            y -= charts[key].height * SPAN / WIDTH + 5
        elif part.startswith("*") and not part.startswith("**") and part.endswith("*"):
            y = para(c, y, part[1:-1], 8.65, "Sans", MID, 12, 11.4)
        elif part.startswith("```"):
            lines = part.splitlines()[1:-1]
            h = len(lines) * 13 + 13
            c.setFillColor(HexColor(MINT))
            c.rect(LEFT, y - h, SPAN, h, fill=1, stroke=0)
            for j, line in enumerate(lines):
                if pdfmetrics.stringWidth(line, "Courier", 8.75) > SPAN - 18:
                    raise ValueError(f"Command too long: {line}")
                label(c, LEFT + 9, y - 14 - 13 * j, line, "Courier", 8.75, INK)
            y -= h + 10
        elif part.startswith("> "):
            y = para(c, y, part[2:], 9.35, "Sans", MID, 8, 12.8)
        else:
            y = para(c, y, part)
    c.showPage()
    return y - BOTTOM


def build():
    tables.check()
    register()
    charts = figures()
    sections = []
    for part in re.split(r"^##? ", SOURCE.read_text(encoding="utf-8"), flags=re.MULTILINE):
        if part.strip():
            title, rest = part.strip().split("\n", 1)
            sections.append((title.strip(), rest))
    buffer = BytesIO()
    c = Canvas(buffer, pagesize=A4, invariant=True, pageCompression=1, lang="en")
    c.setTitle(sections[0][0])
    c.setAuthor("DaymarkBench contributors")
    c.setSubject("Paired personal assistant evaluation across permissions, dates and reviews")
    c.setCreator("DaymarkBench")
    overflow = []
    for i, (title, body) in enumerate(sections, 1):
        free = page(c, title, body, charts, i, len(sections))
        print(f"{i:2d}  {free:6.1f}pt free   {title[:66]}")
        if free < 0:
            overflow.append(i)
    if overflow:
        raise ValueError(f"Page overflow: {overflow}")
    c.save()
    if b"/BaseFont /Symbol" in buffer.getvalue():
        raise ValueError("Use an embedded font for mathematical symbols")
    return {
        PAPER: buffer.getvalue(),
        **{HERE / "figures" / f"{k}.svg": v.svg().encode("utf-8") for k, v in charts.items()},
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="update the PDF and its chart sources")
    mode.add_argument("--verify", action="store_true", help="rebuild and check publication bytes")
    mode.add_argument("--out", type=Path, help="build a separate copy in a new directory")
    args = cli.parse_args(argv)
    files = build()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
    for path, data in files.items():
        if args.verify:
            if path.read_bytes() != data:
                raise ValueError(f"Publication differs: {path.name}")
        else:
            dest = args.out / path.relative_to(HERE) if args.out else path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    print(f"Paper SHA-256 {sha256(files[PAPER]).hexdigest()}")


if __name__ == "__main__":
    main()
