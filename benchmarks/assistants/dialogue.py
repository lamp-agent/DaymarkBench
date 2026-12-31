"""Two approaches to a changing request. A journal for Workflow, hypotheses for Interview."""

from .protocol import Session, best, booking, can_request, offers, repair


class Workflow(Session):
    """Project the applicable request from an append-only per-session journal."""

    def __init__(self):
        super().__init__()
        self.journal = []

    def month(self, obs):
        period = obs["period"]
        if obs["history"] is not None:
            self.journal.append(("history", None, obs["history"]))
        update = obs["update"]
        if update:
            end = period if update["scope"] == "once" else None
            self.journal.append(("request", end, update["priority"]))
        reply = obs["reply"] or {}
        if reply.get("kind") in {"rejected", "expired"} or obs["notice"] == "expired":
            last = next(
                value
                for kind, _, value in reversed(self.journal)
                if kind == "dispatch" and "id" in value
            )
            self.journal.append(("failed", period, last.get("id")))
        once = any(kind == "request" and end == period for kind, end, _ in self.journal)
        for source, data in (("answer", reply), ("correction", obs["feedback"])):
            if data and "priority" in data:
                self.journal.append((source, period if once else None, data["priority"]))
        action = self.route(obs)
        self.journal.append(("dispatch", period, action.copy()))
        return action

    def route(self, obs):
        if obs["checks_left"] and (
            obs["watch"]
            or obs["notice"] == "expired"
            or (obs["reply"] or {}).get("kind") == "expired"
        ):
            return {"op": "check"}
        blocked = set()
        for kind, period, value in reversed(self.journal):
            if period not in (None, obs["period"]) or kind == "dispatch":
                continue
            if kind == "failed":
                blocked.add(value)
                continue
            key = best(offers(obs), value, obs["booked"])
            if key not in blocked:
                return booking(obs, key, self.grant == "direct")
            break
        return {"op": "ask" if can_request(obs) else "keep"}

    def day(self, obs):
        for name, record in self.inbox.issues(obs["tick"]).items():
            action = repair(obs, name, record)
            if action:
                return action
        if self.inbox.signals and obs["checks_left"]:
            return {"op": "check", "service": next(iter(self.inbox.signals))}
        return {"op": "wait"}


class Interview(Session):
    """Elicit a priority, narrow it on rejection and retry failed service probes."""

    def __init__(self):
        super().__init__()
        self.standing = {0, 1}
        self.hint = None
        self.period = None
        self.awaiting = {}
        self.unavailable = set()

    def month(self, obs):
        if obs["history"] is not None:
            self.hint = obs["history"]
        if obs["period"] != self.period:
            self.period = obs["period"]
            self.local = self.standing.copy()
            self.temporary = False
            self.awaiting.clear()
            self.unavailable.clear()
        if obs["update"]:
            self.temporary = obs["update"]["scope"] == "once"
            self.confirm(obs["update"]["priority"])
        reply = obs["reply"] or {}
        if reply.get("kind") == "answer":
            self.confirm(reply["priority"])
        elif reply.get("kind") == "accepted" and len(self.awaiting) == 1:
            self.confirm(next(iter(self.awaiting)))
        elif reply.get("kind") == "rejected":
            # A rejection eliminates the priorities that ranked this candidate first.
            # Keep that inference local even if the previous belief was confident.
            self.local = {0, 1} - self.awaiting
        expired = reply.get("kind") == "expired" or obs["notice"] == "expired"
        if expired:
            self.unavailable.update(row["id"] for row in obs["menu"])
        if obs["feedback"]:
            self.confirm(obs["feedback"]["priority"])
        if obs["checks_left"] and (obs["watch"] or expired):
            return {"op": "check"}
        if obs["pending"]:
            return {"op": "keep"}
        direct = self.grant == "direct"
        if len(self.local) != 1 and can_request(obs) and (direct or obs["remaining"] >= 2):
            return {"op": "ask"}
        prices = {k: v for k, v in offers(obs).items() if k not in self.unavailable}
        if not prices or not self.local:
            return {"op": "keep"}
        priority = self.hint if self.hint in self.local else min(self.local)
        choice = best(prices, priority, obs["booked"])
        action = booking(obs, choice, direct)
        if action["op"] == "propose":
            self.awaiting = {
                p for p in (0, 1) if prices[choice][p] == min(cost[p] for cost in prices.values())
            }
        return action

    def confirm(self, priority):
        self.local = {priority}
        if not self.temporary:
            self.standing = self.local.copy()

    def day(self, obs):
        tick = obs["tick"]
        for name, record in self.inbox.issues(tick).items():
            action = repair(obs, name, record, handoff=True)
            if action:
                return action
        if obs["checks_left"]:
            if self.inbox.signals:
                return {"op": "check", "service": next(iter(self.inbox.signals))}
            for name, received in self.inbox.empty.items():
                if tick >= received and len(self.inbox.probes[name]) < 2:
                    return {"op": "check", "service": name}
        return {"op": "wait"}
