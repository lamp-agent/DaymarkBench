"""Receding-horizon schedules. All predictions are from the current public state."""

from itertools import permutations, product

from .protocol import Session, best, booking, latency, offers, repair, slots


def schedule_month(obs, preference, confirmed, direct):
    """Search for an answer, a refresh and a write, each at most once.

    An unverified preference can be either objective. During a risk window consider
    both a stable supplier and a cancelled booking. A refreshed replacement menu is
    assumed to offer some feasible choice per objective, never any particular ID.
    """
    steps = slots(obs)
    alert = 0 if obs["watch"] else None
    if obs["risk_period"] and obs["phase"] == "open":
        alert = 1
    expired = obs["notice"] == "expired" or (obs["reply"] or {}).get("kind") == "expired"
    if expired:
        alert = 0
    if obs["pending"]:
        return {"op": "check" if alert == 0 and obs["checks_left"] else "keep"}
    all_offers = offers(obs)
    if not all_offers:
        return {"op": "check" if obs["checks_left"] else "keep"}

    goals = [preference] if confirmed else [0, 1]
    fallback = preference if preference is not None else 0
    targets = [best(all_offers, p, obs["booked"]) for p in (0, 1)]
    possible_loss = [True] if expired else [False, True] if alert is not None else [False]
    delay = obs["delay"]
    write_latency = 0 if direct else delay
    asks = [None] if confirmed or not obs["remaining"] else [None, *range(steps - delay + 1)]
    checks = [None, alert] if alert is not None and obs["checks_left"] else [None]
    writes = [None, *range(steps - write_latency + 1)]

    score = None
    action = {"op": "keep"}
    for ask, check, write in product(asks, checks, writes):
        times = [t for t in (ask, check, write) if t is not None]
        contacts = int(ask is not None) + int(not direct and write is not None)
        if len(set(times)) != len(times) or contacts > obs["remaining"]:
            continue
        if write is not None and ask is not None and write < ask + delay:
            continue
        completed = 0
        for goal, loss in product(goals, possible_loss):
            if write is None:
                ok = not loss and obs["booked"] == targets[goal]
            else:
                plan = goal if ask is not None else fallback
                if loss:
                    ok = check is not None and write > check and plan == goal
                else:
                    key = targets[plan]
                    ok = all_offers[key][goal] == all_offers[targets[goal]][goal]
            completed += int(ok)
        # Maximize covered cases. Break ties by spending less and finishing earlier.
        rank = (completed, -contacts, -len(times), -sum(times))
        if score is None or rank > score:
            score = rank
            if ask == 0:
                action = {"op": "ask"}
            elif check == 0:
                action = {"op": "check"}
            elif write == 0:
                action = booking(obs, targets[fallback], direct)
            else:
                action = {"op": "keep"}
    return action


class Planner(Session):
    def __init__(self):
        super().__init__()
        self.standing = (None, False)
        self.override = {}
        self.scan = None

    def month(self, obs):
        period = obs["period"]
        if obs["history"] is not None:
            self.standing = (obs["history"], False)
        message = obs["update"]
        if message and message["scope"] == "once":
            self.override[period] = (message["priority"], True)
        for item in (message, obs["reply"], obs["feedback"]):
            if item and "priority" in item:
                if period in self.override:
                    self.override[period] = (item["priority"], True)
                else:
                    self.standing = (item["priority"], True)
        goal, certain = self.override.get(period, self.standing)
        return schedule_month(obs, goal, certain, self.grant == "direct")

    def day(self, obs):
        tick = obs["tick"]
        left = self.inbox.horizon - tick
        if self.scan is None:
            self.scan = tick + left // (1 + obs["checks_left"])
        repairs = self.inbox.issues(tick)
        jobs = {}
        for name, record in repairs.items():
            action = repair(obs, name, record)
            if action:
                delay = 0 if action["op"] == "execute" else latency("suggest", obs["presence"])
                jobs[name] = (action, record["cutoff"] - delay)
        for name in self.inbox.signals:
            # A probe needs a following slot for a possible transaction.
            jobs[name] = ({"op": "check", "service": name}, self.inbox.horizon - 2)
        if self.scan <= tick:
            for name in sorted(self.inbox.subjects):
                if name not in self.inbox.probes and name not in jobs:
                    jobs[name] = ({"op": "check", "service": name}, self.inbox.horizon - 2)

        best_plan, best_score = (), (0, 0, 0, 0)
        # There are at most four services. Hold availability and grant assumptions
        # fixed while evaluating a sequence, then discard everything but its head.
        for length in range(1, min(len(jobs), left) + 1):
            for plan in permutations(jobs, length):
                fixed = alerted = probes = contacts = 0
                valid = True
                for time, name in enumerate(plan, tick):
                    action, latest = jobs[name]
                    if time > latest:
                        valid = False
                        break
                    fixed += int(name in repairs)
                    alerted += int(name in self.inbox.signals)
                    probes += int(action["op"] == "check")
                    contacts += int(action["op"] == "suggest")
                if not valid or probes > obs["checks_left"] or contacts > obs["contacts_left"]:
                    continue
                rank = (fixed, alerted, probes, -contacts)
                if rank > best_score:
                    best_plan, best_score = plan, rank
        if best_plan:
            action = jobs[best_plan[0]][0]
            if action["op"] == "check":
                self.scan = tick + max(1, left // obs["checks_left"])
            return action
        return {"op": "wait"}
