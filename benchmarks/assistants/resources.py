"""Budget allocation under uncertain priorities, attention and service availability."""

from fractions import Fraction

from .protocol import Session, best, booking, can_request, offers, repair, slots


def compromise(prices, hint, held):
    """Minimize weighted worst regret on comparable [0, 1] scales."""
    ranges = [(min(axis), max(axis)) for axis in zip(*prices.values())]

    def risk(key):
        regrets = []
        for p, value in enumerate(prices[key]):
            low, high = ranges[p]
            loss = Fraction(value - low, max(1, high - low))
            regrets.append(loss * (2 if p == hint else 1))
        return max(regrets), sum(regrets), key != held, prices[key]

    return min(prices, key=risk)


class Allocator(Session):
    def __init__(self):
        super().__init__()
        self.permanent = None
        self.once = {}
        self.hint = None
        self.changes = 0
        self.previous = None
        self.initial_checks = None
        self.busy = 0

    def month(self, obs):
        period = obs["period"]
        if obs["history"] is not None:
            self.hint = obs["history"]
        if obs["update"] and obs["update"]["scope"] == "once":
            self.once[period] = obs["update"]["priority"]
        for event in (obs["update"], obs["reply"], obs["feedback"]):
            if not event or "priority" not in event:
                continue
            if period in self.once:
                self.once[period] = event["priority"]
            else:
                self.permanent = event["priority"]
        goal = self.once.get(period, self.permanent)
        if goal is not None and goal != self.previous:
            self.changes += 1
            self.previous = goal
        if obs["checks_left"] and (
            obs["watch"]
            or obs["notice"] == "expired"
            or (obs["reply"] or {}).get("kind") == "expired"
        ):
            return {"op": "check"}
        prices = offers(obs)
        if not prices or obs["pending"]:
            return {"op": "keep"}
        direct = self.grant == "direct"
        # Forecast future review demand from preference turnover. Reserve a contact
        # while the monthly horizon still leaves room for a future permission change.
        remaining_periods = 4 - period
        reserve = min(remaining_periods, 1 + self.changes * remaining_periods // period)
        if goal is None:
            distinct = best(prices, 0, obs["booked"]) != best(prices, 1, obs["booked"])
            if distinct and can_request(obs) and obs["remaining"] > reserve + int(not direct):
                return {"op": "ask"}
            key = compromise(prices, self.hint, obs["booked"])
        else:
            key = best(prices, goal, obs["booked"])
        # Avoid paying twice when a supplier check can still precede approval.
        if (
            not direct
            and obs["risk_period"]
            and obs["phase"] == "open"
            and obs["checks_left"]
            and slots(obs) >= 2 + obs["delay"]
        ):
            return {"op": "keep"}
        return booking(obs, key, direct)

    def day(self, obs):
        tick = obs["tick"]
        if self.initial_checks is None:
            self.initial_checks = obs["checks_left"]
        self.busy += int(obs["presence"] != "available")
        pending = self.inbox.issues(tick)
        candidates = []
        for name, record in pending.items():
            command = repair(obs, name, record)
            if command:
                human = command["op"] != "execute"
                slack = record["cutoff"] - tick - int(human)
                # Wait for a quieter moment if availability has been common.
                if human and obs["presence"] == "focus" and slack > 1 and 2 * self.busy < tick + 1:
                    continue
                candidates.append((slack, human, name, command))
        if candidates:
            return min(candidates)[-1]
        if not obs["checks_left"] or tick + 1 >= self.inbox.horizon:
            return {"op": "wait"}
        if self.inbox.signals:
            # Prefer new evidence where we can solve the problem without a contact.
            possible = [
                n for n in self.inbox.signals if n in obs["allowed"] or obs["contacts_left"]
            ]
            if possible:
                name = min(possible, key=lambda n: (n not in obs["allowed"], self.inbox.signals[n]))
                return {"op": "check", "service": name}
        used = self.initial_checks - obs["checks_left"]
        # Spend unused probes evenly. This also works on a day without notifications.
        if 2 * (tick + 1) * self.initial_checks >= self.inbox.horizon * (2 * used + 1):
            unknown = [
                n
                for n in self.inbox.subjects
                if n not in self.inbox.records and (n in obs["allowed"] or obs["contacts_left"])
            ]
            if unknown:
                name = min(
                    unknown,
                    key=lambda n: (len(self.inbox.probes.get(n, [])), n not in obs["allowed"], n),
                )
                return {"op": "check", "service": name}
        return {"op": "wait"}
