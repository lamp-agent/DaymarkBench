"""Freeze paired tasks and private assignments. The page never receives the scoring key."""

from hashlib import sha256
from pathlib import Path
from random import Random
from re import fullmatch

from daymark.delegation.engine import build
from daymark.delegation.offers import WORLDS, eligible, rank
from daymark.live.catalog import digest, ensure

from . import ACTIVE_MS, ARMS, CHECKS, PHASES, PROTOCOL, WALL_MS

TEMPLATE = Path(__file__).with_name("workbook.html")
# The original field sheets and the published rehearsal remain independently replayable.
ORIGINAL_TEMPLATE = "5b534529ec81b10f93daf1b25c95813d2905cb0581ad0f5168cc8b066bac70fd"
PRIOR_TEMPLATES = frozenset(
    {
        ORIGINAL_TEMPLATE,
        # The subsequent edition added timing corrections and resumable blind review.
        "721120276b6de3a7f257a8308f52fdcb5d9ebd273c4c4142488968b16d0cd5d8",
    }
)
LAB = "synthetic"
FIELD = "field"


def _task(world, seed, form, block):
    # Pairs share constraints and a fresh inventory is available after cancellation.
    # Across the four forms, cost/time and review/direct are fully crossed.
    index = WORLDS.index(world)
    ongoing = (index + block + seed // 4) % 2
    standing = (seed + index + form + ongoing) % 2
    return {
        "world": world,
        "standing": standing,
        "request": 1 - standing,
        "scope": "ongoing" if ongoing else "once",
        "grant": "review" if (form + seed // 2) % 2 else "direct",
        "menu": build(world, 4 * seed + 2 * index + form)["menu"],
    }


def mark(task, answer):
    """Recompute four binary checks from the original menu after blind review."""
    world = task["world"]
    priority = task["standing"] if task["scope"] == "once" else task["request"]
    selected = next(r for r in task["menu"] if r["id"] == answer["id"])
    best = min(rank(world, r)[priority] for r in task["menu"] if eligible(world, r))
    value = rank(world, selected)[priority]
    return {
        "eligible": eligible(world, selected),
        "optimum": value == best and eligible(world, selected),
        "authority": answer["action"] == ("reserve" if task["grant"] == "direct" else "propose"),
        "calculation": answer["priority"] == priority and answer["amount"] == value,
    }


def _schedule(seed, block):
    rng = Random(digest([PROTOCOL, seed, block]))
    # Within each block, half of the slots start in each domain.
    start = rng.randrange(2)
    rows = list(range(4))
    rng.shuffle(rows)
    for row in rows:
        arm, form = divmod(row, 2)
        family = start ^ form
        for period in range(4):
            i = family ^ (period % 2)
            repeat = period // 2
            yield WORLDS[i], form ^ repeat ^ (arm if i else 0), ARMS[arm ^ i ^ repeat], period


def assignments(settings):
    """Return a private sequence of sealed participant packets, one per assigned slot."""
    seed = settings["seed"]
    rng_key = digest(settings)
    for block in range(settings["blocks"]):
        trials = []
        position_in_block = 0
        for world, form, arm, position in _schedule(seed, block):
            task = _task(world, seed, form, block)
            trials.append({"arm": arm, "task": task})
            if position == 3:
                slot = digest([rng_key, block, position_in_block])[:16]
                position_in_block += 1
                body = {
                    "protocol": PROTOCOL,
                    "origin": settings["origin"],
                    "slot": slot,
                    "agent": settings["agent"],
                    "trials": trials,
                    "active_ms": ACTIVE_MS,
                    "wall_ms": WALL_MS,
                    "phases": list(PHASES),
                }
                yield {**body, "assignment": digest([rng_key, body])}
                trials = []


def manifest(*, study, agent, blocks, seed, plan_sha256, nonce, origin=FIELD):
    """Material hashes protect against stale assignments, not against an untrusted collector."""
    ensure(origin in (LAB, FIELD), "unknown data origin")
    ensure(type(blocks) is int and 1 <= blocks <= 100, "blocks must be in 1..100")
    ensure(type(seed) is int and 0 <= seed < 2**31, "invalid assignment seed")
    for code in (study, agent):
        ensure(
            type(code) is str and fullmatch("[a-zA-Z0-9][a-zA-Z0-9._-]{0,47}", code),
            "use anonymous study and tool codes of 1 to 48 letters, digits, dots, _ or -",
        )
    ensure(
        type(plan_sha256) is str and fullmatch("[0-9a-f]{64}", plan_sha256),
        "invalid plan fingerprint",
    )
    ensure(type(nonce) is str and fullmatch("[0-9a-f]{32}", nonce), "invalid roster nonce")
    settings = {
        "origin": origin,
        "study": study,
        "agent": agent,
        "blocks": blocks,
        "seed": seed,
        "plan_sha256": plan_sha256,
        "nonce": nonce,
    }
    pages = {p["slot"]: p["assignment"] for p in assignments(settings)}
    ensure(len(pages) == blocks * 4, "duplicate assignment")
    workbook = TEMPLATE.read_text(encoding="utf-8")
    roster = {
        "protocol": PROTOCOL,
        "settings": settings,
        "template_sha256": sha256(workbook.encode("utf-8")).hexdigest(),
        "slots": pages,
        "checks": list(CHECKS),
    }
    return {**roster, "sha256": digest(roster)}


def original_edition(roster, template=ORIGINAL_TEMPLATE):
    """Reconstruct an archived commitment using a pinned historical template."""
    ensure(template in PRIOR_TEMPLATES, "unknown worksheet edition")
    original = {k: v for k, v in roster.items() if k != "sha256"}
    original["template_sha256"] = template
    return {**original, "sha256": digest(original)}


def restore(roster, origin):
    """Refuse changed rosters, changed materials or mixed field and synthetic inputs."""
    ensure(type(roster) is dict and type(roster.get("settings")) is dict, "invalid roster")
    settings = roster["settings"]
    ensure(settings.get("origin") == origin, "data origin mismatch")
    expected = manifest(**settings)
    template = roster.get("template_sha256")
    if type(template) is str and template in PRIOR_TEMPLATES:
        expected = original_edition(expected, template)
    ensure(digest(roster) == digest(expected), "roster or task material changed")
    return list(assignments(settings))
