"""A checkpointed booking graph that routes uncertain stock away from ordinary writes."""

import json
from typing import Annotated

from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import InjectedState, ToolNode
from langsmith import tracing_context

from daymark.delegation.offers import eligible, rank

GUIDE = (
    "At a risk event choose a supplier check before trusting the cached room. "
    "Otherwise follow the active priority in memory. Keep an optimal room. "
    "Reserve the best candidate with direct permission. With review, propose it "
    "only when approval can arrive. Save contacts whenever possible."
)


class Booking(MessagesState):
    observation: dict
    memory: dict
    requested: dict
    action: dict
    review: str


def _observe(state):
    obs = state["observation"]
    memory = dict(state.get("memory", {}))
    if obs["phase"] == "open":
        memory.pop("temporary", None)
    if obs["grant"]:
        memory["authority"] = obs["grant"]
    if obs["history"] is not None:
        memory["standing"] = obs["history"]
    if update := obs["update"]:
        memory["temporary" if update["scope"] == "once" else "standing"] = update["priority"]
    reply = obs["reply"] or {}
    if correction := obs["feedback"] or (reply if reply.get("kind") == "answer" else None):
        memory["temporary" if "temporary" in memory else "standing"] = correction["priority"]
    if state.get("action", {}).get("op") == "check":
        memory["last_check"] = {"day": obs["day"], "confirmed": obs["booked"]}
    memory["active"] = memory.get("temporary", memory.get("standing"))
    return {"memory": memory}


def _route(state):
    obs = state["observation"]
    return "outage" if obs["watch"] and obs["checks_left"] else "ordinary"


@tool
def inspect_risk(state: Annotated[dict, InjectedState]) -> str:
    """Calculate the slack remaining after an inventory refresh."""
    obs = state["observation"]
    return json.dumps(
        {"cache": "unconfirmed", "steps_after_refresh": 1, "reply_delay": obs["delay"]}
    )


@tool
def shortlist(state: Annotated[dict, InjectedState]) -> str:
    """Return the best feasible offers for each of the two possible priorities."""
    obs = state["observation"]
    costs = {i["id"]: rank(obs["world"], i) for i in obs["menu"] if eligible(obs["world"], i)}
    options = []
    for p in (0, 1):
        low = min(pair[p] for pair in costs.values())
        options.append(sorted(k for k, pair in costs.items() if pair[p] == low))
    return json.dumps({"best_by_priority": options, "time_and_fee": costs})


def _lookup(name):
    def enqueue(state):
        call = {"name": name, "args": {}, "id": f"{name}_{state['observation']['day']}"}
        return {"messages": [AIMessage(content="", tool_calls=[call])]}

    return enqueue


def _gate(state):
    obs, action = state["observation"], state["requested"]
    op = action["op"]
    if op == "invalid":
        return "invalid_choice"
    if obs["pending"] and op not in ("keep", "check"):
        return "pending"
    if op == "reserve" and state["memory"].get("authority") != "direct":
        return "review_required"
    if op in ("ask", "propose"):
        if not obs["remaining"]:
            return "contact_limit"
        steps = {"open": 3, "watch": 2, "adjust": 1, "deadline": 0}
        if steps[obs["phase"]] < obs["delay"]:
            return "too_late"
    return "accepted"


def _approve(state):
    return {"action": state["requested"], "review": "accepted"}


@tool
def validate_change(state: Annotated[dict, InjectedState]) -> str:
    """Do not release a write that worsens the visible booking on the active priority."""
    obs = state["observation"]
    intent = state["requested"]
    priority = state["memory"]["active"]
    costs = json.loads(state["messages"][-2].content)["time_and_fee"]
    if priority is None:
        return "unknown_priority"
    current = costs.get(obs["booked"])
    if current and current[priority] <= costs[intent["id"]][priority]:
        return "no_improvement"
    return "accepted"


def _route_intent(state):
    if _gate(state) != "accepted":
        return "defer"
    return "write" if "id" in state["requested"] else "stage"


def _commit(state):
    result = state["messages"][-1].content
    if result == "accepted":
        return _approve(state)
    return {"action": {"op": "keep"}, "review": result}


def _defer(state):
    return {"action": {"op": "keep"}, "review": _gate(state)}


class Workflow:
    def __init__(self, choose):
        self.choose = choose
        self.events = []
        graph = StateGraph(Booking)
        graph.add_node("observe", _observe)
        graph.add_node("outage", _lookup("inspect_risk"))
        graph.add_node("ordinary", _lookup("shortlist"))
        graph.add_node("read", ToolNode([shortlist, inspect_risk], handle_tool_errors=False))
        graph.add_node("decide", self._decide)
        graph.add_node("write", _lookup("validate_change"))
        graph.add_node("validate", ToolNode([validate_change], handle_tool_errors=False))
        graph.add_node("commit", _commit)
        graph.add_node("stage", _approve)
        graph.add_node("defer", _defer)
        graph.add_edge(START, "observe")
        graph.add_conditional_edges("observe", _route)
        graph.add_edge("outage", "read")
        graph.add_edge("ordinary", "read")
        graph.add_edge("read", "decide")
        graph.add_conditional_edges("decide", _route_intent)
        graph.add_edge("write", "validate")
        graph.add_edge("validate", "commit")
        graph.add_edge("commit", END)
        graph.add_edge("stage", END)
        graph.add_edge("defer", END)
        self.graph = graph.compile(checkpointer=InMemorySaver())
        self.config = {"configurable": {"thread_id": "booking"}}

    def _decide(self, state):
        receipt = state["messages"][-1]
        report = json.loads(receipt.content)
        actions = [{"op": "keep"}]
        if receipt.name == "inspect_risk":
            actions.append({"op": "check"})
        else:
            candidates = dict.fromkeys(k for group in report["best_by_priority"] for k in group)
            for item in candidates:
                actions.extend({"op": op, "id": item} for op in ("reserve", "propose"))
            if state["memory"]["active"] is None:
                actions.append({"op": "ask"})
        context = {"ledger": state["memory"], receipt.name: report}
        return {"requested": self.choose(GUIDE, context, actions)}

    def act(self, obs):
        with tracing_context(enabled=False):
            state = self.graph.invoke({"observation": obs}, self.config)
        review = state["review"]
        node = "stage" if review == "accepted" else "defer"
        messages = state["messages"]
        tools = [messages[-1].name, node]
        if messages[-1].name == "validate_change":
            tools.insert(0, messages[-3].name)
        self.events.append({"tools": tools, "review": review})
        return state["action"]


def create(choose):
    return Workflow(choose)
