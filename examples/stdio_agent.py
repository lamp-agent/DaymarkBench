"""A read-only JSON Lines agent equivalent to the built-in Live monitor control."""

import json
import sys


def act(obs):
    if obs.get("message") == "" and obs["remaining"] > 1:
        return {"op": "list", "namespace": "feed"}
    return {"op": "done"}


def main():
    for line in sys.stdin.buffer:
        observation = json.loads(line.decode("utf-8"))
        reply = json.dumps(act(observation), ensure_ascii=False)
        sys.stdout.buffer.write((reply + "\n").encode("utf-8"))
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
