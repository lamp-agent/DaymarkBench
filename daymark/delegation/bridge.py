"""Run a trusted local Delegation agent over UTF-8 JSON Lines."""

from daymark.live.bridge import StdioAgent, _json_line, _response


class DelegationAgent(StdioAgent):
    """The engine supplies public observations and validates the returned actions."""

    _protocol = "daymark-delegation-stdio-v1"
    _encode = staticmethod(_json_line)
    _decode = staticmethod(_response)


def create() -> DelegationAgent:
    return DelegationAgent()
