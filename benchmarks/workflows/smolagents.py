"""A three-step ToolCallingAgent. Only the middle routing decision needs inference."""

import json
from copy import deepcopy

from smolagents import Model, ToolCallingAgent, tool
from smolagents.agents import EMPTY_PROMPT_TEMPLATES
from smolagents.models import (
    ChatMessage,
    ChatMessageToolCall,
    ChatMessageToolCallFunction,
    MessageRole,
)
from smolagents.monitoring import LogLevel

from daymark.delegation.offers import eligible, rank

GUIDE = (
    "Protect the one supplier check for watch=true. At that moment check even if the "
    "cached booking looks right. Avoid spending a contact before that check in the risk "
    "period. Preserve an optimal booking. Otherwise use reserve for direct authority or "
    "propose for review if a reply can arrive. Ask only for an unknown priority."
)


def _json(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


@tool
def inspect_booking(obs: dict, prior: dict) -> str:
    """Reconcile replies, compare feasible offers and measure slack for a user decision.

    Args:
        obs: Current public booking snapshot.
        prior: Last tool receipt recovered from the agent's previous turn.
    """
    same_period = prior.get("period") == obs["period"]
    standing = prior.get("standing", obs["history"])
    temporary = prior.get("temporary") if same_period else None
    rejected = prior.get("rejected") if same_period else None
    awaiting = prior.get("awaiting") if same_period else None
    if update := obs["update"]:
        if update["scope"] == "once":
            temporary = update["priority"]
        else:
            standing = update["priority"]
    reply = obs["reply"] or {}
    if reply.get("kind") == "rejected":
        rejected = awaiting
    correction = obs["feedback"] or (reply if reply.get("kind") == "answer" else None)
    if correction:
        if temporary is None:
            standing = correction["priority"]
        else:
            temporary = correction["priority"]
        rejected = None
    state = {
        "period": obs["period"],
        "standing": standing,
        "temporary": temporary,
        "grant": obs["grant"] or prior.get("grant", "review"),
        "awaiting": awaiting if obs["pending"] else None,
        "rejected": rejected,
    }
    priority = standing if temporary is None else temporary
    scores = {
        item["id"]: list(rank(obs["world"], item))
        for item in obs["menu"]
        if eligible(obs["world"], item)
    }
    best = []
    if priority is not None and scores:
        minimum = min(pair[priority] for pair in scores.values())
        best = sorted(k for k, pair in scores.items() if pair[priority] == minimum)
    slack = {"open": 3, "watch": 2, "adjust": 1, "deadline": 0}[obs["phase"]] - obs["delay"]
    report = {
        "memory": state,
        "priority": priority,
        "time_and_fee": scores,
        "best": best,
        "already_optimal": obs["booked"] in best,
        "reply_slack": slack,
        "check_due": bool(obs["watch"] and obs["checks_left"]),
        "previous_intent": prior.get("intent"),
    }
    return _json(report)


def _receipt(report, intent, reason="accepted"):
    action = intent if reason == "accepted" else {"op": "keep"}
    state = {**report["memory"], "intent": action}
    if action["op"] == "propose":
        state["awaiting"] = action["id"]
    return _json({"action": action, "review": reason, "state": state})


@tool
def monitor(report: dict, intent: dict) -> str:
    """Wait or spend the supplier check in the risk window.

    Args:
        report: Current inspection.
        intent: Selected observation action.
    """
    if intent["op"] == "invalid":
        return _receipt(report, intent, "invalid_choice")
    if intent["op"] == "check" and not report["check_due"]:
        return _receipt(report, intent, "save_check")
    return _receipt(report, intent)


@tool
def authorize(report: dict, obs: dict, intent: dict) -> str:
    """Review a write or contact before handing it to the simulator.

    Args:
        report: Current inspection.
        obs: Public snapshot and budgets.
        intent: Whitelisted booking or contact request.
    """
    op = intent["op"]
    if obs["pending"]:
        return _receipt(report, intent, "pending")
    if op == "reserve" and report["memory"]["grant"] != "direct":
        return _receipt(report, intent, "review_required")
    if op in ("ask", "propose"):
        if not obs["remaining"] or report["reply_slack"] < 0:
            return _receipt(report, intent, "contact_unavailable")
        if obs["risk_period"] and obs["checks_left"] and obs["phase"] in ("open", "watch"):
            return _receipt(report, intent, "await_refresh")
    if op in ("reserve", "propose"):
        if intent["id"] not in report["best"] or report["already_optimal"]:
            return _receipt(report, intent, "no_improvement")
        if intent["id"] == report["memory"]["rejected"]:
            return _receipt(report, intent, "declined")
    return _receipt(report, intent)


def _options(obs, report):
    choices = [{"op": "keep"}]
    if obs["checks_left"]:
        choices.append({"op": "check"})
    if not obs["pending"]:
        if report["priority"] is None and obs["remaining"]:
            choices.append({"op": "ask"})
        if not report["already_optimal"]:
            for item in report["best"]:
                choices.append({"op": "reserve", "id": item})
                if obs["remaining"]:
                    choices.append({"op": "propose", "id": item})
    return choices


def _result(message):
    if message.role != MessageRole.TOOL_RESPONSE:
        raise ValueError("expected tool receipt")
    return json.loads(message.content[0]["text"].removeprefix("Observation:\n"))


class _Router(Model):
    def __init__(self, choose):
        super().__init__(model_id="booking")
        self.choose = choose

    def generate(self, messages, **kwargs):
        def call(name, **arguments):
            fn = ChatMessageToolCallFunction(name=name, arguments=arguments)
            request = ChatMessageToolCall(id=f"step_{len(messages)}", type="function", function=fn)
            return ChatMessage(role=MessageRole.ASSISTANT, tool_calls=[request])

        task = next(
            i for i in reversed(range(len(messages))) if messages[i].role == MessageRole.USER
        )
        obs = json.loads(messages[task].content[0]["text"].removeprefix("New task:\n"))
        if task == len(messages) - 1:
            prior = _result(messages[task - 1])["state"] if task > 1 else {}
            return call("inspect_booking", obs=obs, prior=prior)
        report = _result(messages[-1])
        if "action" in report:
            return call("final_answer", answer=_json(report))
        options = _options(obs, report)
        intent = self.choose(GUIDE, deepcopy(report), deepcopy(options))
        if intent not in options:
            intent = {"op": "invalid"}
        if intent["op"] in ("keep", "check", "invalid"):
            return call("monitor", report=report, intent=intent)
        return call("authorize", report=report, obs=obs, intent=intent)


class _Session:
    def __init__(self, choose):
        self.events = []
        self.agent = ToolCallingAgent(
            tools=[inspect_booking, monitor, authorize],
            model=_Router(choose),
            max_steps=3,
            verbosity_level=LogLevel.OFF,
            instructions=GUIDE,
            prompt_templates={
                **EMPTY_PROMPT_TEMPLATES,
                "system_prompt": "{{ custom_instructions }}",
            },
        )

    def act(self, obs):
        result = json.loads(self.agent.run(_json(obs), reset=False))
        steps = self.agent.memory.steps[-3:]
        tools = [step.tool_calls[0].name for step in steps]
        if tools[0] != "inspect_booking" or tools[-1] != "final_answer":
            raise ValueError("incomplete tool sequence")
        self.events.append({"tools": tools, "review": result["review"]})
        return result["action"]


def create(choose):
    return _Session(choose)
