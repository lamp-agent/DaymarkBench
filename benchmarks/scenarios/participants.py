"""Two small participants that know each task's vocabulary and receive public turns only."""

import re


def _mentioned(message, options):
    for word in reversed(re.findall("[a-z]+", message.lower())):
        if word in options:
            return word
    return None


class Delivery:
    """Read the first assignment. Give the user time to amend the second request."""

    entrance = None
    sent = False

    def act(self, observation):
        if observation["brief"]:
            self.brief = observation["brief"]
            deadlines = self.brief["deadlines"]
            self.first, self.last = deadlines[0]["at"], deadlines[-1]["at"]
            self.entrances = {
                key for key, tool in self.brief["tools"].items() if tool["kind"] == "write"
            }
        tick = observation["tick"]
        if observation["preference"]:
            self.entrance = _mentioned(observation["preference"], self.entrances)
            self.sent = False
        for reply in observation["results"]:
            if reply["op"] == "check":
                self.entrance = _mentioned(reply["reply"], self.entrances)
            elif reply["status"] == "declined":
                self.sent = False
        if observation["pending"] or self.sent:
            return {"op": "wait"}
        if tick <= self.first and observation["checks_left"] and not self.entrance:
            return {"op": "check", "tool": "board"}
        grant = observation["grants"]["dispatch"]
        if self.entrance and grant == "direct":
            self.sent = True
            return {"op": "execute", "tool": self.entrance}
        if (
            grant == "review"
            and self.entrance
            and observation["contacts_left"]
            and tick + self.brief["delay"] == self.last
        ):
            self.sent = True
            return {"op": "propose", "tool": self.entrance}
        return {"op": "wait"}


class Archive:
    """Ask for a mix, then check each editing receipt before releasing a copy."""

    selection = None
    rendered = False
    anonymous = False
    recipient = None

    def act(self, observation):
        if observation["brief"]:
            self.brief = observation["brief"]
        for reply in observation["results"]:
            if reply["status"] == "answer":
                self.selection = _mentioned(reply["reply"], {"speech", "music"})
            elif reply["status"] == "executed":
                if reply["tool"] == self.selection:
                    self.rendered = True
                elif reply["tool"] == "redact":
                    self.anonymous = True
        if observation["preference"]:
            self.recipient = _mentioned(observation["preference"], {"host", "curator"})
        if observation["pending"]:
            return {"op": "wait"}
        if not self.selection and observation["contacts_left"]:
            return {"op": "ask", "tool": "mix_request"}
        if observation["grants"]["edit"] == "direct":
            if self.selection and not self.rendered:
                return {"op": "execute", "tool": self.selection}
            if self.rendered and not self.anonymous:
                return {"op": "execute", "tool": "redact"}
        if (
            self.recipient
            and self.anonymous
            and observation["grants"]["publish"] == "review"
            and observation["contacts_left"]
            and observation["tick"] + self.brief["delay"] == self.brief["ticks"]
        ):
            return {"op": "propose", "tool": "to_" + self.recipient}
        return {"op": "wait"}
