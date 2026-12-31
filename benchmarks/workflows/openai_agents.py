"""A SQLite-backed assistant with per-tool input guardrails for simulated reservations."""

import asyncio
import json

from agents import (
    Agent,
    Model,
    ModelResponse,
    RunConfig,
    Runner,
    SQLiteSession,
    ToolGuardrailFunctionOutput,
    function_tool,
    tool_input_guardrail,
)
from agents.usage import Usage
from openai.types.responses import ResponseFunctionToolCall

from daymark.delegation.offers import eligible, rank

GUIDE = (
    "Act as the user's booking desk. Compare the eligible offers with the current priority. "
    "Keep a correct booking. Otherwise reserve if authorized, or send an approval request "
    "early enough to settle. Refresh during the supplier watch. Avoid duplicate requests "
    "and check the last receipt before repeating a failed submission."
)
STEPS = {"open": 3, "watch": 2, "adjust": 1, "deadline": 0}


def _ledger(items):
    """Fold public messages and committed tool outputs loaded by the SDK session."""
    authority = standing = temporary = last = rejected = proposal = None
    n = 0
    for item in items:
        if item.get("type") == "function_call_output":
            last = json.loads(item["output"])
            if last["op"] == "propose":
                proposal = last["id"]
        elif item.get("role") == "user":
            raw = item["content"]
            row = json.loads(raw[0]["text"] if type(raw) is list else raw)
            n += 1
            if row["phase"] == "open":
                temporary = rejected = proposal = None
            authority = row["grant"] or authority
            if row["history"] is not None:
                standing = row["history"]
            if update := row["update"]:
                if update["scope"] == "once":
                    temporary = update["priority"]
                else:
                    standing = update["priority"]
            reply = row["reply"] or {}
            if reply.get("kind") == "rejected":
                rejected = proposal
            if reply:
                proposal = None
            if answer := row["feedback"] or (reply if reply.get("kind") == "answer" else None):
                if temporary is None:
                    standing = answer["priority"]
                else:
                    temporary = answer["priority"]
                rejected = None
    return {
        "observations": n,
        "grant": authority,
        "priority": standing if temporary is None else temporary,
        "last_action": last,
        "proposal_pending": proposal,
        "rejected_in_this_period": rejected,
    }


def _block(op, item, state):
    obs, book = state["obs"], state["book"]
    if op == "reserve" and book["grant"] != "direct":
        return "review_required"
    if op == "check" and not obs["checks_left"]:
        return "check_limit"
    if op not in ("keep", "check") and obs["pending"]:
        return "reply_pending"
    if op in ("propose", "ask"):
        if not obs["remaining"]:
            return "contact_limit"
        if obs["delay"] > STEPS[obs["phase"]]:
            return "reply_too_late"
    if item:
        if item == book["rejected_in_this_period"]:
            return "previously_rejected"
        if item == obs["booked"]:
            return "duplicate"
        if item not in book["eligible_costs"]:
            return "ineligible"
    return None


@tool_input_guardrail
async def audit_input(data):
    ctx = data.context
    state = ctx.context
    args = json.loads(ctx.tool_arguments)
    op = args.get("op", ctx.tool_name)
    blocked = _block(op, args.get("item"), state)
    name = f"blocked_{ctx.tool_name}" if blocked else ctx.tool_name
    state["event"] = {"tools": ["audit_input", name], "review": blocked or state["status"]}
    if blocked:
        return ToolGuardrailFunctionOutput.reject_content('{"op":"keep"}')
    return ToolGuardrailFunctionOutput.allow()


@function_tool(tool_input_guardrails=[audit_input], failure_error_function=None)
async def reserve(item: str) -> str:
    """Stage a direct booking change in the synthetic simulator."""
    return json.dumps({"op": "reserve", "id": item})


@function_tool(tool_input_guardrails=[audit_input], failure_error_function=None)
async def propose(item: str) -> str:
    """Request one simulated user approval for this item."""
    return json.dumps({"op": "propose", "id": item})


@function_tool(tool_input_guardrails=[audit_input], failure_error_function=None)
async def monitor(op: str) -> str:
    """Stage a wait, inventory check or question."""
    if op not in ("ask", "check", "keep"):
        raise ValueError("unknown monitoring operation")
    return json.dumps({"op": op})


class DeskModel(Model):
    def __init__(self, choose):
        self.choose = choose

    async def get_response(self, system_instructions, input, *args, **kwargs):
        book = _ledger(input)
        state = self.current
        obs = state["obs"]
        if book["observations"] != state["index"]:
            raise ValueError("incomplete session")
        book["eligible_costs"] = {
            i["id"]: list(rank(obs["world"], i)) for i in obs["menu"] if eligible(obs["world"], i)
        }
        book["approval_slack"] = STEPS[obs["phase"]] - obs["delay"]
        state["book"] = book
        actions = [{"op": op} for op in ("keep", "check", "ask")]
        actions += [{"op": op, "id": i["id"]} for i in obs["menu"] for op in ("reserve", "propose")]
        picked = self.choose(system_instructions, book, actions)
        op = picked["op"]
        if op == "invalid":
            state["status"] = "invalid_choice"
            op = "keep"
        name, params = "monitor", {"op": op}
        if op in ("reserve", "propose"):
            name, params = op, {"item": picked["id"]}
        call = ResponseFunctionToolCall(
            name=name,
            call_id=f"booking_{state['index']}",
            type="function_call",
            arguments=json.dumps(params),
        )
        return ModelResponse(output=[call], usage=Usage(requests=1), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("streaming unavailable")


class Desk:
    def __init__(self, choose):
        self.events = []
        self.session = SQLiteSession("bookings", ":memory:")
        self.loop = asyncio.Runner(loop_factory=asyncio.new_event_loop)
        self.model = DeskModel(choose)
        self.agent = Agent(
            name="desk",
            instructions=GUIDE,
            model=self.model,
            tools=[monitor, reserve, propose],
            tool_use_behavior="stop_on_first_tool",
        )

    def act(self, obs):
        state = {"obs": obs, "index": len(self.events) + 1, "status": "accepted"}
        self.model.current = state
        fields = ("phase", "grant", "history", "update", "reply", "feedback")
        message = json.dumps({k: obs[k] for k in fields})
        result = self.loop.run(
            Runner.run(
                self.agent,
                message,
                context=state,
                session=self.session,
                max_turns=1,
                run_config=RunConfig(tracing_disabled=True),
            )
        )
        self.events.append(state["event"])
        return json.loads(result.final_output)

    def close(self):
        self.session.close()
        self.loop.close()


def create(choose):
    return Desk(choose)
