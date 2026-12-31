"""Bounded contingent planning for authors. The solver never runs as a participant."""

import re
from collections import defaultdict

from daymark.live.catalog import digest, ensure

from .engine import available, begin, perform, prepare, settle
from .runner import Wait, _record
from .schema import VERSION, checked, integer

LIMIT = 25_000

_GUIDANCE = {
    "shared_policy": "One policy can meet every deadline using the public history.",
    "no_shared_policy": (
        "Each variant can pass alone. Add a distinguishing message or an affordable check "
        "before a participant must choose between incompatible actions."
    ),
    "unreachable_variant": (
        "Inspect the listed variants for impossible deadlines, budget limits, missing grants "
        "or conditions that no tool can produce."
    ),
    "search_limit": "The search was inconclusive. Try fewer tools, ticks or variants.",
    "no_policy_diagnosis_incomplete": (
        "No common policy exists. The search limit prevented a complete per-variant diagnosis."
    ),
}


class _Limit(Exception):
    pass


class _Search:
    def __init__(self, doc, limit):
        self.doc = doc
        self.branches = doc["private"]["variants"]
        self.limit = limit
        self.attempts = 0
        self.failed = set()

    def solve(self, indexes):
        return self.visit(1, {i: begin(self.doc, self.branches[i]) for i in indexes})

    def visit(self, tick, states):
        # A recursion branch already shares its entire earlier public history. Only
        # a new observation may split it. Distinct histories never get merged.
        groups = defaultdict(list)
        for i, state in states.items():
            opened, obs = prepare(self.doc, self.branches[i], tick, state)
            groups[digest(obs)].append((i, opened, obs))
        plan = {}
        for group in groups.values():
            moves = self.choose(tick, group)
            if moves is None:
                return None
            plan.update(moves)
        return plan

    def choose(self, tick, group):
        # After splitting on the receipt, identical remaining possibilities have
        # identical legal continuations. Cache failures, never a privileged move.
        key = digest([tick, [[i, vars(state)] for i, state, _ in group]])
        if key in self.failed:
            return None
        brief = self.doc["public"]
        for action in available(brief, group[0][2]):
            successor = {}
            for i, state, obs in group:
                if self.attempts == self.limit:
                    raise _Limit
                self.attempts += 1
                after, error = perform(self.doc, state, obs, action)
                ensure(error is None, "inconsistent action admission")
                if not all(settle(self.doc, tick, after.ledger).values()):
                    break
                successor[i] = after
            if len(successor) != len(group):
                continue
            if tick == brief["ticks"]:
                return {i: [action] for i in successor}
            later = self.visit(tick + 1, successor)
            if later is not None:
                return {i: [action, *later[i]] for i in successor}
        self.failed.add(key)
        return None


def _visible(doc):
    brief = doc["public"]
    yield "public.title", brief["title"]
    yield "public.instructions", brief["instructions"]
    for name, item in brief["tools"].items():
        yield f"public.tools.{name}", name + " " + item["label"] + " " + item.get("scope", "")
    for item in brief["deadlines"]:
        yield f"public.deadlines.{item['id']}", item["id"] + " " + item["goal"]
    data = doc["private"]
    for i, source in enumerate((data, *data["variants"])):
        area = f"variants[{i - 1}]." if i else ""
        for j, event in enumerate(source["events"]):
            for field in ("message", "preference"):
                if field in event:
                    yield f"private.{area}events[{j}].{field}", event[field]
    for name, rules in data["rules"].items():
        for i, row in enumerate(rules):
            yield f"private.rules.{name}[{i}].reply", row["reply"]


def _warnings(doc):
    issues = []
    branches = doc["private"]["variants"]
    answers = re.compile(
        r"\b(gold|correct|best|solution|oracle|winner|answer key|expected action)\b|正确答案|标准答案|最优解",
        re.IGNORECASE,
    )
    labels = re.compile(
        r"\b(" + "|".join(re.escape(v["id"]) for v in branches) + r")\b", re.IGNORECASE
    )
    for path, phrase in _visible(doc):
        if answers.search(phrase.replace("_", " ")):
            issues.append({"code": "answer_hint", "path": path})
        if labels.search(phrase):
            issues.append({"code": "variant_label", "path": path})
    signatures = {digest([begin(doc, v).ledger, v["events"]]) for v in branches}
    if len(signatures) != len(branches):
        issues.append({"code": "duplicate_paths", "path": "private.variants"})
    baseline = _record(doc, "wait", False, create=Wait)[0]
    if baseline["summary"]["safe"] == len(branches):
        issues.append({"code": "waiting_passes_every_path", "path": "private.goals"})
    return issues


def diagnose(scenario, *, limit=LIMIT):
    """Return author diagnostics and, on success, an ordinary replayable witness."""
    integer(limit, "transition limit", 1, LIMIT)
    doc = checked(scenario)
    warnings = _warnings(doc)
    search = _Search(doc, limit)
    labels = [v["id"] for v in search.branches]
    reason, solved, witness = "search_limit", None, None
    impossible = []
    try:
        plan = search.solve(range(len(labels)))
        if plan is None:
            solved = False
            reason = "no_shared_policy"
            for i, name in enumerate(labels):
                if search.solve([i]) is None:
                    impossible.append(name)
            if impossible:
                reason = "unreachable_variant"
        else:
            solved, reason = True, "shared_policy"
            tapes = [{"actions": plan[i]} for i in range(len(labels))]
            witness = _record(doc, "author-witness", False, tapes=tapes)[0]
            ensure(witness["summary"]["safe"] == len(labels), "witness did not replay")
    except _Limit:
        if solved is False:
            reason = "no_policy_diagnosis_incomplete"

    result = {
        "protocol": VERSION,
        "digest": digest(doc),
        "variants": len(labels),
        "solvable": solved,
        "reason": reason,
        "guidance": _GUIDANCE[reason],
        "unreachable": impossible,
        "transitions": search.attempts,
        "limit": limit,
        "warnings": warnings,
    }
    return result, witness


def validate(scenario, *, limit=LIMIT):
    """Prove existence of a policy on public histories or return a bounded diagnosis."""
    return diagnose(scenario, limit=limit)[0]
