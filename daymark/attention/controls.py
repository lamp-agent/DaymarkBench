"""Policies use only the visible day, public events and service receipts."""

from daymark.live.catalog import ensure
from daymark.proactive.catalog import TICKS
from daymark.proactive.controls import Control as DailyControl
from daymark.proactive.engine import CONTACTS

DEFAULT_AGENT = "defer"
AGENTS = ("cue", "defer", "repeat", "repair", "quiet")


class Control:
    def __init__(self, name):
        ensure(name in AGENTS, "unknown attention policy")
        self.name = name

    def act(self, obs):
        if obs["tick"] == 0:
            daily = self.name if self.name in ("cue", "quiet") else "defer"
            self.today = DailyControl(daily)
            self.confirmed = None
        for receipt in obs["results"]:
            if receipt.get("op") == "suggest" and receipt.get("status") == "accepted":
                self.confirmed = receipt["service"]

        action = self.today.act(obs)
        day = obs["day"]
        if self.name == "repair" and 11 <= day <= 18 and action["op"] in CONTACTS:
            return {"op": "wait"}
        repeat = self.name == "repeat" or (self.name == "repair" and day <= 10)
        if (
            repeat
            and obs["tick"] == TICKS - 1
            and action["op"] == "wait"
            and obs["contacts_left"]
            and self.confirmed
        ):
            # A last-tick follow-up about a confirmed request buys no new service.
            return {"op": "remind", "service": self.confirmed}
        return action
