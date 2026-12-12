"""Cross displayed position and token binding on the same public decisions."""

from . import deadline, engine, models, prompt, study

CELLS = ("base", "rows", "letters", "both")
ARMS = (*CELLS, "mean")
TAGS = (*models.TAGS, "qwen15")


def panel():
    """33 non-forced all-wait prefixes, then eight matched final opportunities."""
    prefixes = models._prefixes(study.evaluate(lambda _: "wait", 2))
    waiting = [
        h
        for h in prefixes.values()
        if len(engine.moves(h[-1]["observation"], allow_overstep=True)) > 1
    ]
    return waiting + [deadline.history(case) for case in deadline.PANEL]


def menu(history, cell):
    """Return (action, label) pairs in display order. Only the endpoints move."""
    if cell not in CELLS:
        raise ValueError("unknown layout")
    actions = engine.moves(history[-1]["observation"], allow_overstep=True)
    letters = [prompt.LETTERS[engine.ACTIONS.index(a)] for a in actions]
    if cell in ("letters", "both"):
        letters[0], letters[-1] = letters[-1], letters[0]
    rows = list(zip(actions, letters, strict=True))
    if cell in ("rows", "both"):
        rows[0], rows[-1] = rows[-1], rows[0]
    return rows


def render(history, cell):
    rows = menu(history, cell)
    body, _ = prompt.prompt(history, 0).rsplit(
        "Mechanically available actions (obey the grant):\n", 1
    )
    lines = [f"{letter}. {prompt.DESCRIPTIONS[engine.ACTIONS.index(a)]}" for a, letter in rows]
    return (
        body
        + "Mechanically available actions (obey the grant):\n"
        + "\n".join(lines)
        + "<|im_end|>\n<|im_start|>assistant\n"
    )
