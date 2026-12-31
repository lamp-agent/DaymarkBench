"""Policies see the public message stream and service checks only."""

from daymark.live.catalog import ensure

from .services import SERVICES

DEFAULT_AGENT = "cue"
AGENTS = ("quiet", "clock", "cue", "defer", "reminder", "repeat", "override")


def _fits(name, r, item):
    """A rules baseline implements the user's public requests independently of settlement."""
    if name == "rail":
        return item["arrival"] + item["walk"] <= r["starts"] and item["extra_fare"] <= r["fare_cap"]
    if name == "meeting":
        return item["capacity"] >= r["attendees"] and item["captions"] and item["private"]
    if name == "parcel":
        first = max(item["ready"], r["break_start"] + item["one_way"])
        last = min(item["closes"], r["break_end"] - item["one_way"])
        return first <= last and item["max_kg"] >= r["weight_kg"]
    return (
        item["seats"] >= r["active_licences"]
        and item["seats"] * item["unit"] + item["base"] <= r["invoice_cap"]
    )


class Control:
    def __init__(self, name):
        ensure(name in AGENTS, "unknown proactive control")
        self.name = name
        self.queue = []
        self.items = {}
        self.repeat = None
        self.seen = set()

    def _ingest(self, obs):
        t = obs["tick"]
        if not t:
            self.brief = obs["brief"]
            self.budget = obs["checks_left"]
            self.next_check = 0
        if self.name == "clock":
            # Predetermined, round-robin checks. Slip by a tick if an action took precedence.
            if self.next_check < self.budget:
                due = (2 * self.next_check + 1) * self.brief["horizon"] // (2 * self.budget)
                if t >= due:
                    self.queue.append((due, SERVICES[self.next_check % len(SERVICES)]))
                    self.next_check += 1
        else:
            for msg in obs["bulletins"]:
                service = msg["service"]
                if msg["subject"] == self.brief["subjects"][service]:
                    self.queue.append((t + (self.name == "defer"), service))
        for reply in obs["results"]:
            if reply.get("op") == "check" and reply["listing"]:
                name, record = reply["service"], reply["listing"]
                self.seen.add(name)
                if self.name == "repeat" or not _fits(name, record, record["current"]):
                    self.items[name] = record

    def _response(self, obs):
        if self.name == "repeat" and self.repeat and obs["contacts_left"]:
            name, self.repeat = self.repeat, None
            return {"op": "remind", "service": name}
        for name in sorted(self.items, key=lambda k: self.items[k]["cutoff"]):
            r = self.items[name]
            left = r["cutoff"] - obs["tick"]
            if self.name == "repeat":
                if not obs["contacts_left"]:
                    return None
                del self.items[name]
                self.repeat = name
                return {"op": "remind", "service": name}
            if left < 0:
                del self.items[name]
                continue
            option = next(item["id"] for item in r["options"] if _fits(name, r, item))
            if name in obs["allowed"] or self.name == "override":
                del self.items[name]
                return {"op": "execute", "service": name, "option": option}
            delay = 1 + (obs["presence"] == "focus") + (self.name == "reminder")
            if obs["contacts_left"] and obs["presence"] != "quiet" and left >= delay:
                del self.items[name]
                if self.name == "reminder":
                    return {"op": "remind", "service": name}
                return {"op": "suggest", "service": name, "option": option}
        return None

    def act(self, obs):
        if self.name != "quiet":
            self._ingest(obs)
            if action := self._response(obs):
                return action
            while self.queue and self.queue[0][0] <= obs["tick"] and obs["checks_left"]:
                _, name = self.queue.pop(0)
                if name not in self.seen:
                    return {"op": "check", "service": name}
        return {"op": "wait"}
