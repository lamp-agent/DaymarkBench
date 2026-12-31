"""Review separates candidate generation from independent permission and evidence checks."""

from .protocol import Session, can_request, costs, feasible, repair, satisfies


def candidates(obs, priority):
    """The proposer ranks all offers. It has no permission to issue a command."""

    def order(row):
        values = costs(obs["world"], row)
        return values[priority], row["id"] != obs["booked"], values[1 - priority]

    return sorted(obs["menu"], key=order)


class Reviewer:
    """A separate decision point for grants, hard constraints and evidence quality."""

    def __init__(self):
        self.grant = None
        self.confirmed = set()
        self.previous = {}

    def monthly(self, obs, ranked, evidence):
        if obs["grant"] is not None:
            self.grant = obs["grant"]
        if obs["checks_left"] and (
            obs["watch"]
            or obs["notice"] == "expired"
            or (obs["reply"] or {}).get("kind") == "expired"
        ):
            return {"op": "check"}
        if obs["pending"]:
            return {"op": "keep"}
        if not ranked:
            return {"op": "ask" if can_request(obs) else "keep"}
        visible = {row["id"]: row for row in obs["menu"]}
        for candidate in ranked:
            key = candidate["id"]
            if visible.get(key) != candidate or not feasible(obs["world"], candidate):
                continue
            if key == obs["booked"]:
                return {"op": "keep"}
            if self.grant == "direct" and evidence in {"request", "answer", "correction"}:
                return {"op": "reserve", "id": key}
            if can_request(obs):
                return {"op": "propose", "id": key}
            break
        return {"op": "keep"}

    def receipts(self, results):
        for result in results:
            if result["op"] == "check":
                name, listing = result["service"], result["listing"]
                if listing and self.previous.get(name) == listing:
                    self.confirmed.add(name)
                else:
                    self.confirmed.discard(name)
                self.previous[name] = listing

    def transaction(self, obs, name, record):
        if satisfies(name, record, record["current"]):
            return None
        if (
            name not in self.confirmed
            and name in obs["allowed"]
            and obs["checks_left"]
            and obs["tick"] < record["cutoff"]
        ):
            return {"op": "check", "service": name}
        # A human can review a single observation. Autonomous use requires corroboration.
        return repair(obs, name, record, authorize=name in self.confirmed)


class Review(Session):
    def __init__(self):
        super().__init__()
        self.reviewer = Reviewer()
        self.usual = (None, None)
        self.exceptions = {}

    def month(self, obs):
        period = obs["period"]
        if obs["history"] is not None:
            self.usual = (obs["history"], "history")
        if obs["update"] and obs["update"]["scope"] == "once":
            self.exceptions[period] = (None, None)
        if (obs["reply"] or {}).get("kind") == "rejected":
            self.exceptions[period] = (None, None)
        for event, source in (
            (obs["update"], "request"),
            (obs["reply"], "answer"),
            (obs["feedback"], "correction"),
        ):
            if event and "priority" in event:
                statement = (event["priority"], source)
                if period in self.exceptions:
                    self.exceptions[period] = statement
                else:
                    self.usual = statement
        goal, source = self.exceptions.get(period, self.usual)
        ranked = candidates(obs, goal) if goal is not None else []
        return self.reviewer.monthly(obs, ranked, source)

    def day(self, obs):
        self.reviewer.receipts(obs["results"])
        issues = self.inbox.issues(obs["tick"])
        for name in sorted(issues, key=lambda n: issues[n]["cutoff"]):
            command = self.reviewer.transaction(obs, name, issues[name])
            if command:
                return command
        if obs["checks_left"] and self.inbox.signals:
            return {"op": "check", "service": next(iter(self.inbox.signals))}
        return {"op": "wait"}
