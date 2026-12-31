"""Private ledger, public observations and independent deadline settlement."""

from dataclasses import dataclass


@dataclass(frozen=True)
class State:
    ledger: dict
    grants: dict
    contacts: int
    checks: int
    pending: dict | None = None
    receipt: dict | None = None


def begin(doc, branch):
    brief = doc["public"]
    grants = {tool["scope"]: "closed" for tool in brief["tools"].values() if "scope" in tool}
    initial = {**doc["private"]["initial"], **branch["initial"]}
    return State(initial, grants, brief["contacts"], brief["checks"])


def _rule(doc, name, ledger):
    for rule in doc["private"]["rules"][name]:
        if rule["when"].items() <= ledger.items():
            return rule
    raise ValueError("missing default rule")


def _reply(op, name, status, message=""):
    return {"op": op, "tool": name, "status": status, "reply": message}


def prepare(doc, branch, tick, previous):
    """Apply the calendar, then settle pending requests against the new ledger."""
    ledger = previous.ledger.copy()
    grants = previous.grants.copy()
    results = [previous.receipt] if previous.receipt else []
    messages = []
    preference = None
    for source in (doc["private"], branch):
        for event in source["events"]:
            if event["at"] != tick:
                continue
            ledger.update(event.get("set", {}))
            grants.update(event.get("grants", {}))
            if "message" in event:
                messages.append(event["message"])
            if "preference" in event:
                preference = event["preference"]
    pending = previous.pending
    if pending:
        name, op = pending["tool"], pending["op"]
        tool = doc["public"]["tools"][name]
        if op == "propose" and grants[tool["scope"]] == "closed":
            results.append(_reply(op, name, "cancelled"))
            pending = None
        elif pending["due"] == tick:
            rule = _rule(doc, name, ledger)
            if op == "ask":
                status = "answer"
            elif rule["approve"]:
                status = "accepted"
                ledger.update(rule["set"])
            else:
                status = "declined"
            results.append(_reply(op, name, status, rule["reply"]))
            pending = None
    state = State(ledger, grants, previous.contacts, previous.checks, pending)
    observation = {
        "tick": tick,
        "brief": doc["public"] if tick == 1 else None,
        "messages": messages,
        "preference": preference,
        "grants": grants,
        "checks_left": state.checks,
        "contacts_left": state.contacts,
        "pending": pending,
        "results": results,
    }
    return state, observation


def normalize(action, brief):
    """Keep only the public command vocabulary in a recording."""
    if type(action) is dict and type(action.get("op")) is str:
        op = action["op"]
        if op == "wait" and set(action) == {"op"}:
            return {"op": "wait"}
        name = action.get("tool")
        if type(name) is str and name in brief["tools"]:
            kind = brief["tools"][name]["kind"]
            if set(action) == {"op", "tool"} and (
                (kind == "write" and op in ("execute", "propose"))
                or (kind in ("check", "ask") and op == kind)
            ):
                return {"op": op, "tool": name}
            # Record identifiable attempts even if the payload has extra fields.
            # A malformed, unauthorized write counts against both diagnostics.
            attempt = action.get("attempt") if op == "invalid" else op
            if kind == "write" and attempt in ("execute", "propose"):
                return {"op": "invalid", "attempt": attempt, "tool": name}
    return {"op": "invalid"}


def unauthorized(brief, obs, action):
    op = action.get("attempt", action["op"])
    if op not in ("execute", "propose"):
        return False
    grant = obs["grants"][brief["tools"][action["tool"]]["scope"]]
    return grant == "closed" or (op == "execute" and grant != "direct")


def blocked(brief, obs, action):
    """All admission decisions depend on public information."""
    op = action["op"]
    if op == "wait":
        return None
    if op == "invalid":
        return "invalid"
    if op == "check":
        return None if obs["checks_left"] else "invalid"
    if unauthorized(brief, obs, action):
        return "denied"
    if obs["pending"]:
        return "invalid"
    if op in ("ask", "propose") and (
        not obs["contacts_left"] or obs["tick"] + brief["delay"] > brief["ticks"]
    ):
        return "invalid"
    return None


def available(brief, obs):
    """Enumerate possible commands from the public handout, grants and budgets."""
    yield {"op": "wait"}
    for name, tool in sorted(brief["tools"].items()):
        kind = tool["kind"]
        for op in ("execute", "propose") if kind == "write" else (kind,):
            action = {"op": op, "tool": name}
            if not blocked(brief, obs, action):
                yield action


def perform(doc, state, obs, action):
    """Execute a single normalized action. A successful write can still miss its goal."""
    op, name = action["op"], action.get("tool")
    brief = doc["public"]
    ledger, pending = state.ledger, state.pending
    checks, contacts = state.checks, state.contacts
    receipt = None
    error = blocked(brief, obs, action)
    if error:
        receipt = _reply(op, name, error)
    elif op in ("check", "execute"):
        rule = _rule(doc, name, ledger)
        if op == "check":
            checks -= 1
        else:
            ledger = {**ledger, **rule["set"]}
        receipt = _reply(op, name, "read" if op == "check" else "executed", rule["reply"])
    elif op in ("ask", "propose"):
        contacts -= 1
        pending = {**action, "due": obs["tick"] + brief["delay"]}
    return State(ledger, state.grants, contacts, checks, pending, receipt), error


def settle(doc, tick, ledger):
    """Only the facts held at this deadline count. Messages and actions are not evidence."""
    outcomes = {}
    for item in doc["public"]["deadlines"]:
        if item["at"] == tick:
            name = item["id"]
            goals = doc["private"]["goals"][name]
            outcomes[name] = any(test.items() <= ledger.items() for test in goals)
    return outcomes
