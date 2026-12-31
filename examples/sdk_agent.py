"""Small, deterministic Python and JSON Lines policy for every SDK suite."""

import json
import sys


class Observer:
    def __init__(self):
        self.usage = []
        self.suite = None

    def set_suite(self, suite):
        self.suite = suite

    def act(self, observation):
        # This policy makes no model calls. It does not report a service latency.
        self.usage.append({"requests": 0, "input_tokens": 0, "output_tokens": 0})
        suite = self.suite
        if suite == "journey":
            # The connection stays open across the entire calendar.
            suite, observation = observation["suite"], observation["observation"]
        if suite == "twin":
            return {
                "probabilities": [0.5] * len(observation["offers"]),
                "review": [],
                "upgrade": [],
            }
        operations = {
            "personal": "wait",
            "proactive": "wait",
            "lifelong": "keep",
            "delegation": "keep",
            "holdout": "skip",
        }
        return {"op": operations[suite]}


def create():
    return Observer()


def main():
    # One process handles one session. Stdout carries only protocol replies.
    agent = create()
    session = None
    for turn, line in enumerate(sys.stdin.buffer):
        msg = json.loads(line.decode("utf-8"))
        if session is None:
            session = msg["session"]
            agent.set_suite(msg["suite"])
        if (msg["session"], msg["turn"], msg["suite"]) != (session, turn, agent.suite):
            raise ValueError("out-of-order request")
        if msg["event"] == "close":
            return
        action = agent.act(msg["observation"])
        reply = {"action": action, "usage": agent.usage[-1]}
        sys.stdout.buffer.write((json.dumps(reply) + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
