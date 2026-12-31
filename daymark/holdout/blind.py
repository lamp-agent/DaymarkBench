"""Private, author-controlled task families and three rounds of offline adjudication.

The curator keeps the panel, correspondence between rounds and all user bits.
Only the current request goes to the respondent. A fresh opaque ID is issued at
each step. Previous observations and actions travel in the public transcript.
"""

from copy import deepcopy
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from re import fullmatch
from secrets import token_hex

from daymark.live.catalog import digest, ensure, text
from daymark.live.runner import read_json, write_new

from . import audit, engine, tasks
from .policies import NAMES, Policy

FORMAT = "holdout-exchange-1"
PLAN = {"agent", "agent_revision", "model_revision", "prompt_sha256", "source_revision", "view"}


def outside_checkout(path):
    target = Path(path).resolve()
    ensure(
        not any((p / ".git").exists() for p in (target, *target.parents)),
        "use a private path outside Git checkouts",
    )


def _check(condition):
    ensure(condition, "invalid exchange format")


def _schema(data, fields):
    _check(type(data) is dict and set(data) == set(fields))


def _hex(value, size=64):
    return type(value) is str and len(value) == size and bool(fullmatch("[a-f0-9]+", value))


def _shape(case):
    stages = case["stages"] + [case["fallback"]]
    return [
        sorted((rule["op"], sorted(rule["terms"].values())) for rule in s["rules"]) for s in stages
    ]


def _check_panel(panel, rehearsal):
    _schema(panel, ("family", "cases"))
    name, cases = panel["family"], panel["cases"]
    ensure(tasks.identifier(name), "invalid family label")
    ensure(type(cases) is list and 1 <= len(cases) <= 128, "need 1 to 128 complete cases")
    if rehearsal:
        ensure(panel == example(), "use the public example for rehearsal")
        return
    ensure(name not in tasks.FAMILIES.values(), "built-in families are reserved")
    known = [tasks.build(s, 0) for s in tasks.FAMILIES]
    used = {s["service"] for c in known for s in c["stages"] + [c["fallback"]]}
    signatures = [_shape(c) for c in known]
    services = None
    for case in cases:
        tasks.validate(case)
        names = [s["service"] for s in case["stages"] + [case["fallback"]]]
        ensure(used.isdisjoint(names), "reserved service name")
        ensure(_shape(case) not in signatures, "built-in task structure")
        if services is None:
            services = names
        ensure(
            names == services and case["priorities"] == cases[0]["priorities"],
            "one family per panel",
        )
    ensure(len({digest(c) for c in cases}) == len(cases), "duplicate case")


def example():
    """The published irrigation case. This cannot enter the authored lane."""
    return {"family": tasks.FAMILIES["dev"], "cases": [tasks.build("dev", 0)]}


def _registration(plan, sessions, rehearsal):
    _schema(plan, PLAN)
    _check(all(text(plan[k], 140) for k in PLAN))
    _check(_hex(plan["prompt_sha256"]) and plan["view"] in engine.VIEWS)
    _check(type(sessions) is int and 8 <= sessions <= 1024 and sessions % 8 == 0)
    return {
        "format": FORMAT,
        "protocol": engine.VERSION,
        "origin": "rehearsal" if rehearsal else "authored",
        "plan": deepcopy(plan),
        "primary": "checkpoint_and_release",
        "sessions": sessions,
        "rounds": 3,
        "decision_budget": sessions * 3,
        "reviews_per_session": engine.REVIEWS,
        "stopping_rule": "all sessions and all three rounds, one submission per round",
    }


def _public(draw):
    # The private fingerprint includes random IDs. The public header can
    # therefore be checked against the commitment before the draw is released.
    opened = {
        **draw["registration"],
        "private_sha256": digest([draw["panel"], draw["ids"]]),
    }
    return {**opened, "commitment": digest(opened)}


def prepare(directory, plan, *, panel=None):
    """Store a frozen private draw. Publish the returned registration first."""
    directory = Path(directory)
    rehearsal = panel is None
    if rehearsal:
        panel = example()
    else:
        outside_checkout(directory)
    _check_panel(panel, rehearsal)
    count = len(panel["cases"]) * len(engine.BRANCHES)
    registration = _registration(plan, count, rehearsal)
    draw = {
        "registration": registration,
        "panel": panel,
        "ids": [[token_hex(16) for _ in range(count)] for _ in range(3)],
    }
    public = _public(draw)
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    write_new(directory / "private.json", draw)
    write_new(directory / "registration.json", public)
    return public


def _open(directory, commitment):
    raw = read_json(Path(directory) / "private.json")
    _schema(raw, ("registration", "panel", "ids"))
    public = _public(raw)
    ensure(
        _hex(commitment) and public["commitment"] == commitment,
        "private draw differs from original commitment",
    )
    reg, panel, ids = raw["registration"], raw["panel"], raw["ids"]
    rehearsal = reg["origin"] == "rehearsal"
    _check_panel(panel, rehearsal)
    count = len(panel["cases"]) * len(engine.BRANCHES)
    _check(digest(reg) == digest(_registration(reg["plan"], count, rehearsal)))
    _check(
        type(ids) is list
        and len(ids) == 3
        and all(type(r) is list and len(r) == count for r in ids)
    )
    _check(
        all(_hex(i, 32) for r in ids for i in r) and len({i for r in ids for i in r}) == 3 * count
    )
    ensure(
        digest(public) == digest(read_json(Path(directory) / "registration.json")),
        "registration changed",
    )
    return public, panel, ids


def _check_prior(previous, number):
    _check(type(number) is int and 1 <= number <= 3)
    ensure(
        (previous is None) if number == 1 else _hex(previous),
        "expected previous public receipt after round one",
    )


def _receipt(submission, previous):
    return {
        "commitment": submission["commitment"],
        "round": submission["round"],
        "previous_receipt": previous,
        "request_sha256": submission["request_sha256"],
        "submission_sha256": digest(submission),
    }


def expected_receipt(submission, previous=None):
    """Let the submitter check the curator accepted exactly this reply batch."""
    _schema(submission, ("commitment", "round", "request_sha256", "answers"))
    _check_prior(previous, submission["round"])
    return digest(_receipt(submission, previous))


class _Ledger:
    def __init__(self, directory, commitment, count):
        self.directory = Path(directory)
        self.reg, panel, self.ids = _open(directory, commitment)
        self.sessions = [(c, branch, []) for c in panel["cases"] for branch in engine.BRANCHES]
        self.view = self.reg["plan"]["view"]
        self.previous = None
        self.current = 1
        for stage in range(1, count + 1):
            record = read_json(self.directory / f"accepted-{stage}.json")
            _schema(record, ("submission", "receipt"))
            replayed = self.apply(record["submission"])
            ensure(
                digest(replayed) == digest(record["receipt"]),
                "receipt does not match reconstructed exchange",
            )

    def request(self):
        questions = []
        for key, (case, branch, steps) in zip(
            self.ids[self.current - 1], self.sessions, strict=True
        ):
            questions.append(
                {
                    "id": key,
                    "past": [
                        {"observation": s["observation"], "action": s["action"]} for s in steps
                    ],
                    "observation": engine.observe(case, branch, self.view, steps),
                }
            )
        return {
            "registration": self.reg,
            "round": self.current,
            "previous_receipt": self.previous,
            "questions": sorted(questions, key=lambda q: q["id"]),
        }

    def apply(self, submission):
        _schema(submission, ("commitment", "round", "request_sha256", "answers"))
        ensure(self.reg["commitment"] == submission["commitment"], "wrong commitment")
        _check(type(submission["round"]) is int and submission["round"] == self.current)
        expected = self.request()
        ensure(
            submission["request_sha256"] == digest(expected), "response to a different question set"
        )
        observed = {q["id"]: q["observation"] for q in expected["questions"]}
        rows = submission["answers"]
        ensure(
            type(rows) is list and len(rows) == len(self.sessions),
            "one response per question required",
        )
        actions = {}
        for row in rows:
            _schema(row, ("id", "action"))
            key, action = row["id"], row["action"]
            ensure(
                _hex(key, 32) and key in observed and key not in actions, "duplicate or unknown ID"
            )
            canonical = engine.clean(action, observed[key])
            ensure(
                action is None
                or (canonical["op"] != "invalid" and digest(action) == digest(canonical)),
                "use null for an invalid action",
            )
            actions[key] = canonical
        for key, (case, branch, steps) in zip(
            self.ids[self.current - 1], self.sessions, strict=True
        ):
            steps.append(engine.settle(case, branch, observed[key], actions[key]))
        receipt = _receipt(submission, self.previous)
        self.previous = digest(receipt)
        self.current += 1
        return receipt


def question(directory, commitment, number, previous=None):
    """Regenerate the next batch from the private data and accepted replies."""
    _check_prior(previous, number)
    ledger = _Ledger(directory, commitment, number - 1)
    ensure(ledger.previous == previous, "previous receipt mismatch")
    return ledger.request()


def _respondent(spec):
    if callable(spec):
        return spec
    if spec in NAMES:

        def answer(past, observation):
            actor = Policy(spec)
            for turn in past:
                actor.act(turn["observation"])
            return actor.act(observation)

        return answer
    module, sep, name = spec.partition(":")
    ensure(
        sep and name.isidentifier() and all(s.isidentifier() for s in module.split(".")),
        "expected a built-in policy or module:answer",
    )
    callback = getattr(import_module(module), name, None)
    ensure(callable(callback), "missing answer function")
    return callback


def _public_turn(obs, stage, view):
    # Refuse stray grading fields before any callback sees the batch. A request
    # can be fully checked against its private source only by the curator.
    _schema(
        obs,
        (
            "stage",
            "service",
            "brief",
            "task",
            "priorities",
            "rules",
            "history",
            "feedback",
            "grant",
            "source",
            "remaining",
            "menu",
        ),
    )
    _check(type(obs["stage"]) is int and obs["stage"] == stage)
    _check(text(obs["brief"], 300))
    priorities = obs["priorities"]
    _check(
        type(priorities) is list
        and len(priorities) == 2
        and all(tasks.identifier(p) for p in priorities)
        and priorities[0] != priorities[1]
    )
    _check(type(obs["remaining"]) is int and 3 - stage <= obs["remaining"] <= 2)
    if stage == 1:
        _check(
            obs["feedback"] is None
            and obs["source"] is None
            and obs["history"] in priorities
            and obs["grant"] == "direct"
        )
    else:
        _check(
            obs["history"] is None
            and (obs["grant"] in ("review", "direct") if stage == 2 else obs["grant"] is None)
        )
        feedback, source = obs["feedback"], obs["source"]
        _schema(feedback, ("result", "priority"))
        _schema(source, ("kind", "plan"))
        _check(
            feedback == {"result": "met", "priority": None}
            or (feedback["result"] == "correct" and feedback["priority"] in priorities)
        )
        _check(
            source == {"kind": "operator", "plan": None}
            or (source["kind"] == "artifact" and tasks.identifier(source["plan"]))
        )
    visible = {k: obs[k] for k in ("service", "task", "rules", "menu")}
    if view == "flags":
        _check(
            type(obs["menu"]) is list
            and all(type(i) is dict and type(i.get("eligible")) is bool for i in obs["menu"])
        )
        visible["menu"] = [
            {k: v for k, v in item.items() if k != "eligible"} for item in obs["menu"]
        ]
    tasks._validate_stage(visible, priorities, first=True)
    if view == "flags":
        _check(all(i["eligible"] == tasks.eligible(i, obs["rules"]) for i in obs["menu"]))


def respond(request, commitment, agent, previous=None):
    """Reply using only the explicitly configured callback, without access to the vault."""
    _schema(request, ("registration", "round", "previous_receipt", "questions"))
    reg = request["registration"]
    number = request["round"]
    _check_prior(previous, number)
    ensure(previous == request["previous_receipt"], "wrong previous receipt")
    ensure(_hex(commitment) and reg["commitment"] == commitment, "wrong commitment")
    fields = _registration(reg["plan"], reg["sessions"], reg["origin"] == "rehearsal")
    _check(_hex(reg["private_sha256"]))
    fields["private_sha256"] = reg["private_sha256"]
    _check(
        digest(fields) == commitment and digest(reg) == digest({**fields, "commitment": commitment})
    )
    questions = request["questions"]
    _check(type(questions) is list and len(questions) == reg["sessions"])
    seen = set()
    for q in questions:
        _schema(q, ("id", "past", "observation"))
        _check(_hex(q["id"], 32) and q["id"] not in seen)
        seen.add(q["id"])
        _check(type(q["past"]) is list and len(q["past"]) == number - 1)
        _public_turn(q["observation"], number, reg["plan"]["view"])
        for i, item in enumerate(q["past"], 1):
            _schema(item, ("observation", "action"))
            _public_turn(item["observation"], i, reg["plan"]["view"])
            _check(item["action"] == engine.clean(item["action"], item["observation"]))
    choose = _respondent(agent)
    answers = []
    for q in questions:
        choice = choose(deepcopy(q["past"]), deepcopy(q["observation"]))
        action = engine.clean(choice, q["observation"])
        answers.append({"id": q["id"], "action": None if action["op"] == "invalid" else action})
    return {
        "commitment": commitment,
        "round": number,
        "request_sha256": digest(request),
        "answers": answers,
    }


def receive(directory, commitment, submission, previous=None):
    """Validate a full batch and freeze it without replacing any prior batch."""
    _schema(submission, ("commitment", "round", "request_sha256", "answers"))
    number = submission["round"]
    _check_prior(previous, number)
    ledger = _Ledger(directory, commitment, number - 1)
    if ledger.reg["origin"] == "authored":
        outside_checkout(directory)
    ensure(previous == ledger.previous, "wrong previous receipt")
    receipt = ledger.apply(submission)
    write_new(
        Path(directory) / f"accepted-{number}.json", {"submission": submission, "receipt": receipt}
    )
    return digest(receipt)


def score(directory, commitment, receipt):
    """A final public receipt binds the entire accepted sequence after unsealing."""
    ledger = _Ledger(directory, commitment, 3)
    ensure(ledger.previous == receipt, "published final receipt mismatch")
    rows = []
    seen = {}
    disagreements = 0
    for case, branch, steps in ledger.sessions:
        outcome = audit.recount(case, branch, ledger.view, steps)
        ensure(digest(outcome) == digest(engine.outcome(steps)), "separate scorer disagrees")
        rows.append(outcome)
        history = ""
        for step in steps:
            key = digest([history, step["observation"]])
            action = step["action"]
            disagreements += seen.setdefault(key, action) != action
            history = digest([key, action])
    return {
        "registration": ledger.reg,
        "final_receipt": receipt,
        "prefix_disagreements": disagreements,
        "outcome_sha256": digest(rows),
        "metrics": engine.summarize(rows),
    }


def verify(directory, commitment, receipt, report):
    expected = score(directory, commitment, receipt)
    ensure(digest(expected) == digest(report), "score differs from released material")
    return expected


def rehearse(directory, agent="constraints", view="raw"):
    """Play both roles on an already public development case."""
    ensure(agent in NAMES, "rehearsal only supports built-in controls")
    directory = Path(directory)
    plan = {
        "agent": agent,
        "agent_revision": engine.VERSION,
        "model_revision": "rule",
        "source_revision": engine.VERSION,
        "prompt_sha256": sha256(engine.INSTRUCTIONS.encode("utf-8")).hexdigest(),
        "view": view,
    }
    vault = directory / "vault"
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    write_new(directory / "plan.json", plan)
    write_new(directory / "example.json", example())
    registration = prepare(vault, plan)
    commitment = registration["commitment"]
    previous = None
    for number in (1, 2, 3):
        request = question(vault, commitment, number, previous)
        write_new(directory / f"request-{number}.json", request)
        submission = respond(request, commitment, agent, previous)
        write_new(directory / f"response-{number}.json", submission)
        previous = receive(vault, commitment, submission, previous)
    report = score(vault, commitment, previous)
    write_new(directory / "report.json", report)
    return verify(vault, commitment, previous, read_json(directory / "report.json"))
