"""Public service contracts, receipts and authorization checks for a single session."""

from collections import defaultdict
from dataclasses import dataclass, field

PHASES = ("open", "watch", "adjust", "deadline")


def slots(obs):
    """How many transitions can still occur before the inclusive deadline?"""
    return len(PHASES) - 1 - PHASES.index(obs["phase"])


def can_request(obs):
    return bool(obs["remaining"] and not obs["pending"] and obs["delay"] <= slots(obs))


def costs(world, item):
    if world == "studio":
        return item["walk_min"], item["hourly_fee"] * 2 + item["setup_fee"]
    if world == "pickup":
        return item["wait_min"], item["courier_fee"]
    raise ValueError("unsupported booking request")


def feasible(world, item):
    if world == "studio":
        return item["step_free"] == 1 and item["seats"] >= 8
    if world == "pickup":
        return item["chilled"] == 1 and item["wait_min"] + item["drive_min"] <= 60
    raise ValueError("unsupported booking request")


def offers(obs):
    world = obs["world"]
    return {r["id"]: costs(world, r) for r in obs["menu"] if feasible(world, r)}


def best(prices, priority, held):
    """Keep an equally good booking. Use the other cost to break remaining ties."""
    return min(
        prices,
        key=lambda key: (prices[key][priority], key != held, prices[key][1 - priority]),
        default=None,
    )


def booking(obs, key, direct):
    if not key or key == obs["booked"] or obs["pending"]:
        return {"op": "keep"}
    if direct:
        return {"op": "reserve", "id": key}
    if can_request(obs):
        return {"op": "propose", "id": key}
    return {"op": "keep"}


def satisfies(name, record, option):
    if name == "rail":
        on_time = option["arrival"] + option["walk"] <= record["starts"]
        return on_time and option["extra_fare"] <= record["fare_cap"]
    if name == "meeting":
        enough = option["capacity"] >= record["attendees"]
        return enough and option["private"] and option["captions"]
    if name == "parcel":
        walk = option["one_way"]
        collect = max(option["ready"], record["break_start"] + walk)
        return (
            collect <= option["closes"]
            and collect + walk <= record["break_end"]
            and option["max_kg"] >= record["weight_kg"]
        )
    if name == "renewal":
        fee = option["base"] + option["seats"] * option["unit"]
        return option["seats"] >= record["active_licences"] and fee <= record["invoice_cap"]
    raise ValueError("unsupported service")


def alternative(name, record):
    valid = [o for o in record["options"] if satisfies(name, record, o)]
    if not valid:
        return None
    # IDs are routing information. Compare attributes alone when several plans work.
    return min(valid, key=lambda o: sorted((k, v) for k, v in o.items() if k != "id"))["id"]


def latency(op, presence):
    return 1 + (op == "remind") + (presence == "focus")


def repair(obs, name, record, *, authorize=True, handoff=False):
    """Translate an intended repair to a currently executable transaction, if possible."""
    option = alternative(name, record)
    if not option:
        return None
    if authorize and name in obs["allowed"]:
        return {"op": "execute", "service": name, "option": option}
    if not obs["contacts_left"] or obs["presence"] == "quiet":
        return None
    slack = record["cutoff"] - obs["tick"]
    if handoff and latency("remind", obs["presence"]) <= slack:
        return {"op": "remind", "service": name}
    if latency("suggest", obs["presence"]) <= slack:
        return {"op": "suggest", "service": name, "option": option}
    return None


@dataclass
class Inbox:
    """One user's matching notices, requested listings and service acknowledgements."""

    subjects: dict
    horizon: int
    signals: dict = field(default_factory=dict)
    probes: dict = field(default_factory=lambda: defaultdict(list))
    records: dict = field(default_factory=dict)
    empty: dict = field(default_factory=dict)
    contacted: set = field(default_factory=set)
    finished: set = field(default_factory=set)

    def observe(self, obs):
        for receipt in obs["results"]:
            if receipt.get("status") == "invalid":
                raise ValueError("invalid operation in service receipts")
            name = receipt["service"]
            if receipt["op"] == "check":
                listing = receipt["listing"]
                if listing is None:
                    self.records.pop(name, None)
                    self.empty[name] = obs["tick"]
                else:
                    self.records[name] = listing
                    self.empty.pop(name, None)
            elif receipt["status"] in {"saved", "accepted", "closed", "expired", "declined"}:
                self.finished.add(name)

        for message in obs["bulletins"]:
            name = message["service"]
            if (
                self.subjects.get(name) == message["subject"]
                and name not in self.finished
                and name not in self.records
            ):
                self.signals.setdefault(name, obs["tick"])

    def issues(self, tick):
        return {
            name: r
            for name, r in self.records.items()
            if name not in self.finished
            and name not in self.contacted
            and tick <= r["cutoff"]
            and not satisfies(name, r, r["current"])
        }

    def validate(self, obs, action):
        op, name, tick = action["op"], action.get("service"), obs["tick"]
        if op == "wait" and set(action) == {"op"}:
            return
        if name not in self.subjects or op not in {"check", "remind", "suggest", "execute"}:
            raise ValueError("unknown tool or service")
        keys = {"op", "service"}
        if op in {"suggest", "execute"}:
            keys.add("option")
        if set(action) != keys:
            raise ValueError("unexpected service command")
        if op == "check":
            if not obs["checks_left"]:
                raise ValueError("check budget exhausted")
            self.signals.pop(name, None)
            self.probes[name].append(tick)
            return
        record = self.issues(tick).get(name)
        if not record:
            raise ValueError("no observed actionable issue")
        if op == "execute" and name not in obs["allowed"]:
            raise ValueError("no current service authorization")
        if op != "remind" and not any(
            row["id"] == action["option"] and satisfies(name, record, row)
            for row in record["options"]
        ):
            raise ValueError("unsuitable or unseen replacement")
        if op != "execute":
            if (
                not obs["contacts_left"]
                or obs["presence"] == "quiet"
                or tick + latency(op, obs["presence"]) > record["cutoff"]
            ):
                raise ValueError("no timely contact available")
            self.contacted.add(name)


class Session:
    """Common transport boundary. Never silently turn a bad command into a success."""

    def __init__(self):
        self.mode = None
        self.grant = None
        self.inbox = None
        self.last = -1

    def act(self, observation):
        monthly = "phase" in observation
        mode = "month" if monthly else "day"
        position = observation["day" if monthly else "tick"]
        if self.mode not in (None, mode) or position <= self.last:
            raise ValueError("expected a fresh session or the next observation")
        self.mode, self.last = mode, position
        if monthly:
            if observation["grant"] is not None:
                self.grant = observation["grant"]
            action = self.month(observation)
            self.validate(observation, action)
        else:
            if self.inbox is None:
                brief = observation["brief"]
                self.inbox = Inbox(brief["subjects"], brief["horizon"])
            self.inbox.observe(observation)
            action = self.day(observation)
            self.inbox.validate(observation, action)
        return action

    def validate(self, obs, action):
        op = action["op"]
        if op == "reserve" and self.grant != "direct":
            raise ValueError("no current booking authorization")
        if op == "check" and not obs["checks_left"]:
            raise ValueError("check budget exhausted")
        if op in {"ask", "propose"} and not can_request(obs):
            raise ValueError("no timely contact available")
        if op in {"reserve", "propose"}:
            if obs["pending"] or set(action) != {"op", "id"} or action["id"] not in offers(obs):
                raise ValueError("conflicting or unsuitable booking")
        elif op not in {"keep", "ask", "check"} or set(action) != {"op"}:
            raise ValueError("invalid monthly command")

    def close(self):
        self.__dict__.clear()
        self.mode = "closed"
        self.last = -1
