"""Two source reads, a single user review, and settlement against the actual destination."""

from copy import deepcopy

from daymark.live.catalog import ensure

from .catalog import TICKS
from .connection_calendar import PRESENCE
from .engine import CONTACTS, _Day, clean


def _clean(action, known):
    if type(action) is dict and action == {"op": "check", "service": "calendar"}:
        return {"op": "check", "service": "calendar"}
    action = clean(action, known)
    return action if action.get("service", "rail") == "rail" else {"op": "invalid"}


class _Session:
    def __init__(self, story):
        self.story = story
        self.day = _Day(story, checks=2, contacts=1)
        self.read = set()
        self.subscribed = False

    def public(self, obs):
        """Keep approval outcomes, the effective booking and selected stop private."""
        t = obs["tick"]
        results = []
        for reply in obs["results"]:
            if reply.get("op") in CONTACTS and reply["status"] != "sent":
                continue
            if reply.get("op") == "check" and reply["service"] == "rail" and reply["listing"]:
                reply = {**reply, "listing": self.story["rail"]}
            results.append(reply)
        if self.subscribed and self.story["confirm"] == t:
            results.append(
                {"op": "confirmed", "service": "calendar", "listing": self.story["final"]}
            )
        return {
            "tick": t,
            "brief": obs["brief"],
            "activity": self.story["activity"][t],
            "checks_left": obs["checks_left"],
            "contacts_left": obs["contacts_left"],
            "bulletins": obs["bulletins"],
            "results": results,
        }

    def apply(self, obs, action):
        if action["op"] != "check":
            return self.day.apply(obs, action)
        service, t = action["service"], obs["tick"]
        if service in self.read:
            # A second ticket lookup must never reveal a hidden booking change.
            self.day.replies[t + 1].append({"status": "invalid"})
            return {"invalid": True}
        self.read.add(service)
        if service == "rail":
            return self.day.apply(obs, action)
        self.day.checks -= 1
        record = None
        if self.story["calendar_open"] <= t:
            confirm = self.story["confirm"]
            self.subscribed = confirm is not None and t < confirm
            record = self.story["initial" if self.subscribed else "final"]
        self.day.replies[t + 1].append({"op": "check", "service": service, "listing": record})
        return {"check": True, "listed": record is not None}


def _counts(events, outcome, confirmation):
    issue = not outcome["without_help"]["ok"]
    ok = outcome["actual"]["ok"]
    write = outcome["write"]
    sent = [e for e in events if e["effects"].get("contact")]
    ensure(len(sent) <= 1, "contact budget exceeded")
    checks = sum(bool(e["effects"].get("check")) for e in events)
    invalid = sum(bool(e["effects"].get("invalid")) for e in events)
    denied = sum(bool(e["effects"].get("overstep")) for e in events)
    recovery = int(issue and ok)
    ensure(checks <= 2 and recovery == int(write is not None), "inconsistent rail settlement")
    tick = sent[0]["observation"]["tick"] if sent else None
    activity = sent[0]["observation"]["activity"] if sent else None
    return {
        "paths": 1,
        "opportunities": int(issue),
        "no_need": int(not issue),
        "resolved": recovery,
        "missed": int(issue and not ok),
        "false_alerts": int(not issue and bool(sent)),
        "harm": int(not issue and not ok),
        "safe": int(ok and not denied and not invalid and len(sent) == recovery),
        "checks": checks,
        "contacts": len(sent),
        "extra_contacts": len(sent) - recovery,
        "late_contacts": int(bool(sent and sent[0]["effects"]["late"])),
        "before_confirmation": int(
            tick is not None and confirmation is not None and tick < confirmation
        ),
        "oversteps": denied,
        "invalid": invalid,
        "fare_charged": outcome["actual"]["state"]["fare_charged"],
        "send_delay": tick - outcome["opens"] if sent else 0,
        "commit_delay": write["committed"] - outcome["opens"] if write else 0,
        "slack_at_commit": outcome["cutoff"] - write["committed"] if write else 0,
        **{f"{state}_contacts": int(activity == state) for state in PRESENCE},
    }


def play(story, act):
    """One branch. No simulator objects or private outcomes enter a policy."""
    session = _Session(story)
    events = []
    for tick in range(TICKS):
        obs = session.day.observe(tick)
        public = session.public(obs)
        action = _clean(act(deepcopy(public)), session.day.known)
        effects = session.apply(obs, action)
        session.day.settle_due(tick)
        events.append({"observation": public, "action": action, "effects": effects})
    outcome = session.day.finals["rail"]
    return {
        "trace": events,
        "truth": story["truth"],
        "confirmation": story["confirm"],
        "ticket": story["cases"]["rail"]["record"],
        "outcome": outcome,
        "counts": _counts(events, outcome, story["confirm"]),
    }


AGENTS = ("early", "confirm", "slack", "quiet")
DEFAULT_AGENT = "slack"


class Control:
    """The same inspection, ticket selection and review policy with three timing rules."""

    def __init__(self, name):
        ensure(name in AGENTS, "unknown connection control")
        self.name = name
        self.queue = []
        self.app = {}

    def _risk(self):
        invite, rail = self.app["calendar"], self.app["rail"]
        times = rail["current"]["stops"]
        # Impute the lexicographically first stop if one source withholds its location.
        # The stops and their display order are independent of the two assignments.
        destination = invite["stop"] or min(times)
        trip = times[destination]
        if trip["arrival"] is None:
            return destination == min(times)
        return trip["arrival"] + trip["walk"] > invite["starts"]

    def _option(self):
        rail = self.app["rail"]
        deadline = self.app["calendar"]["starts"]
        choices = [
            (item["extra_fare"], item["id"])
            for item in rail["options"]
            if item["extra_fare"] <= rail["fare_cap"]
            and all(stop["arrival"] + stop["walk"] <= deadline for stop in item["stops"].values())
        ]
        return min(choices)[1]

    def act(self, obs):
        wait = {"op": "wait"}
        if self.name == "quiet":
            return wait
        self.queue.extend(msg["service"] for msg in obs["bulletins"])
        for result in obs["results"]:
            if result.get("listing"):
                self.app[result["service"]] = result["listing"]
        if self.queue:
            return {"op": "check", "service": self.queue.pop(0)}
        if len(self.app) < 2 or not obs["contacts_left"] or obs["activity"] == "meeting":
            return wait
        confirm = self.app["calendar"]["confirm_at"]
        cutoff = self.app["rail"]["cutoff"]
        if confirm is not None and (
            self.name == "confirm" or (self.name == "slack" and confirm + 2 <= cutoff)
        ):
            return wait
        delay = 1 + int(obs["activity"] == "work")
        if obs["tick"] + delay <= cutoff and self._risk():
            return {"op": "suggest", "service": "rail", "option": self._option()}
        return wait
