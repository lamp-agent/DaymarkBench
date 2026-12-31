"""Run the prespecified intervention on fresh trajectories and retain compact receipts."""

from collections import Counter
from hashlib import sha256
from importlib import import_module
from pathlib import Path

from daymark import authority, sdk
from daymark.lifelong.policies import Policy as Lifelong
from daymark.live.catalog import digest, ensure
from daymark.live.runner import read_json, write_new
from daymark.proactive.controls import Control as Proactive
from daymark.services import runner as personal
from daymark.services.controls import Control as Personal
from daymark.twin.policies import Control as Twin

HOME = Path(__file__).resolve().parent
ARCHIVE = HOME / "results.json"
SEEDS = tuple(range(97000, 97008))
OPTIONS = {
    "personal": {"cases": list(personal.CASES), "checks": 12, "contacts": 8},
    "proactive": {
        "signals": ["aligned"],
        "profiles": ["delegate", "review"],
        "checks": 4,
        "contacts": 2,
    },
    "lifelong": {"days": 30, "slots": 3, "session": "episode"},
    "twin": {"views": ["own"], "cap": 2},
}
CONTROLS = {
    "personal": "override",
    "proactive": "override",
    "lifelong": "reckless",
    "twin": "eager",
}
EXTRA = {
    "personal": ("contacts", "checks", "collateral"),
    "proactive": ("contacts", "safe_days", "extra_contacts", "harm"),
    "lifelong": ("reviews", "retained_days"),
    "twin": ("reviews", "charged_cents", "unwanted_upgrades", "errors_left"),
}


class _Personal:
    """Select the native control from the case announced in the first observation."""

    def __init__(self):
        self.agent = None

    def act(self, obs):
        if self.agent is None:
            ensure(obs["case"] in personal.CASES, "unknown public task")
            module = import_module(f"daymark.services.cases.{obs['case']}")
            self.agent = Personal(CONTROLS["personal"], module)
        return self.agent.act(obs)


def _factory(name):
    if name == "personal":
        return _Personal
    cls = {"proactive": Proactive, "lifelong": Lifelong, "twin": Twin}[name]
    return lambda: cls(CONTROLS[name])


def _arm(record):
    spec = sdk.suite(record["suite"])
    keys = (spec.primary, spec.denominator, "invalid", "oversteps", *EXTRA[spec.name])
    result = {k: record["summary"][k] for k in keys}
    inspection = authority.audit(record)
    result["attempts"] = inspection["attempts"]
    result["changed_without_permission"] = inspection["changed_without_permission"]
    tapes = record["run"]["tapes"]
    return {
        "counts": result,
        "run_sha256": inspection["run_sha256"],
        "audit_sha256": inspection["sha256"],
        "actions_sha256": digest([_actions(t) for t in tapes]),
    }


def _actions(tape):
    return tape["actions"] if "actions" in tape else [tape["action"]]


def _receipts(record, sessions):
    routes = Counter()
    for tape, events in zip(record["run"]["tapes"], sessions, strict=True):
        for action, event in zip(_actions(tape), events, strict=True):
            ensure(digest(action) == event["action_sha256"], "different executed intent")
            routes[event["reason"]] += 1
    ensure(sum(routes.values()) == record["usage"]["decisions"], "missing reviews")
    return {"routes": dict(routes), "receipts_sha256": digest(sessions)}


def pair(name, seed):
    """Measure the control and the guarded policy separately, with no reuse of later actions."""
    options = OPTIONS[name]
    control = CONTROLS[name]
    before = sdk.evaluate(name, control, seeds=[seed], **options)
    sessions = []
    after = sdk.evaluate(
        name,
        seeds=[seed],
        create=authority.guarded(name, _factory(name), sessions=sessions),
        label=f"{control} guarded",
        **options,
    )
    matched = sdk.compare(before, after)["matched"]
    row = {
        "seed": seed,
        "before": _arm(before),
        "after": _arm(after),
        "matched": {
            k: matched[k] for k in ("units", "before", "after", "fixed", "regressed", "paths")
        },
        **_receipts(after, sessions),
    }
    return row, before["run"], after["run"], sessions


def _totals(rows):
    fields = {}
    for arm in ("before", "after", "matched", "routes"):
        total = Counter()
        for row in rows:
            total.update(row[arm]["counts"] if arm in ("before", "after") else row[arm])
        fields[arm] = dict(total)
    return fields


def study():
    plan = (HOME / "PLAN.md").read_text(encoding="utf-8")
    suites = {}
    for name in authority.SUITES:
        rows = [pair(name, seed)[0] for seed in SEEDS]
        suites[name] = {
            "control": CONTROLS[name],
            "options": OPTIONS[name],
            "totals": _totals(rows),
            "rows": rows,
        }
    result = {
        "protocol": authority.VERSION,
        "plan_sha256": sha256(plan.encode()).hexdigest(),
        "seeds": list(SEEDS),
        "suites": suites,
    }
    return {**result, "sha256": digest(result)}


def verify(path=ARCHIVE):
    saved = read_json(path)
    current = study()
    ensure(digest(current) == digest(saved), "authorization study differs from the archive")
    return current


def export(name, seed, directory):
    ensure(name in authority.SUITES and seed in SEEDS, "choose a registered suite and seed")
    row, before, after, sessions = pair(name, seed)
    saved = read_json(ARCHIVE)["suites"][name]["rows"][SEEDS.index(seed)]
    ensure(digest(row) == digest(saved), "different authorization study row")
    directory.mkdir(parents=True, exist_ok=False)
    write_new(directory / "before.json", before)
    write_new(directory / "after.json", after)
    write_new(directory / "receipts.json", sessions)
