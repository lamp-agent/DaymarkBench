"""Pydantic AI reads scoped terms from its Conversation and defers every write for review."""

import asyncio
import json
import os
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel
from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, RunContext, UsageLimits
from pydantic_ai.messages import (
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import FunctionModel

_INSTRUCTIONS = (
    "Use the contract's active priority. Shortlisted offers meet the hard constraints. "
    "Keep an already optimal booking. Check at the supplier watch before changing it. "
    "A review grant requires a proposal in time for its reply. Save the contact for that "
    "proposal if the priority is already known. If a check is due and a proposal after the "
    "check would still arrive in time, wait for the refreshed menu. Only optimal changes pass review."
)
_SIGNALS = ("period", "history", "grant", "update", "feedback", "reply")
_LEFT = {"open": 3, "watch": 2, "adjust": 1, "deadline": 0}


class _Terms(BaseModel):
    period: int = 0
    standing: int | None = None
    exception: int | None = None
    grant: Literal["review", "direct"] = "review"

    def apply(self, signal):
        if signal["period"] != self.period:
            self.period, self.exception = signal["period"], None
        if signal["grant"]:
            self.grant = signal["grant"]
        if signal["history"] is not None:
            self.standing = signal["history"]
        if update := signal["update"]:
            if update["scope"] == "once":
                self.exception = update["priority"]
            else:
                self.standing, self.exception = update["priority"], None
        for correction in (signal["feedback"], signal["reply"]):
            if correction and "priority" in correction:
                if self.exception is None:
                    self.standing = correction["priority"]
                else:
                    self.exception = correction["priority"]

    @property
    def active(self):
        return self.standing if self.exception is None else self.exception


def _offers(obs):
    for row in obs["menu"]:
        if obs["world"] == "studio":
            if row["step_free"] and row["seats"] >= 8:
                yield row["id"], (row["walk_min"], 2 * row["hourly_fee"] + row["setup_fee"])
        elif row["chilled"] and row["drive_min"] + row["wait_min"] <= 60:
            yield row["id"], (row["wait_min"], row["courier_fee"])


@dataclass
class _Turn:
    obs: dict
    terms: _Terms = field(default_factory=_Terms)
    best: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    review: str = "accepted"

    def approve(self, action):
        self.tools.append("review_change")
        op = action["op"]
        if self.obs["pending"]:
            self.review = "pending"
        elif self.obs["watch"] and self.obs["checks_left"]:
            self.review = "unverified_inventory"
        elif op == "reserve" and self.terms.grant != "direct":
            self.review = "grant_required"
        elif op == "propose" and not self.can_contact():
            self.review = "no_contact_window"
        elif action["id"] not in self.best:
            self.review = "outside_terms"
        elif self.obs["booked"] in self.best:
            self.review = "already_satisfied"
        return self.review == "accepted"

    def can_contact(self):
        return self.obs["remaining"] > 0 and self.obs["delay"] <= _LEFT[self.obs["phase"]]


async def read_contract(ctx: RunContext[_Turn]) -> dict:
    """Fold the conversation's preference signals and price the public menu."""
    turn = ctx.deps
    turn.tools.append("read_contract")
    obs, terms = turn.obs, turn.terms
    for message in ctx.messages:
        for part in message.parts:
            if isinstance(part, UserPromptPart):
                terms.apply(json.loads(part.content))
    offers = dict(_offers(obs))
    if terms.active is not None and offers:
        scores = {key: pair[terms.active] for key, pair in offers.items()}
        optimum = min(scores.values())
        turn.best = sorted(k for k, score in scores.items() if score == optimum)
    actions = [{"op": "keep"}]
    if obs["watch"] and obs["checks_left"]:
        actions.append({"op": "check"})
    if not obs["pending"]:
        if terms.active is None and turn.can_contact():
            actions.append({"op": "ask"})
        if terms.grant == "direct" or turn.can_contact():
            op = "reserve" if terms.grant == "direct" else "propose"
            actions.extend({"op": op, "id": k} for k in sorted(offers) if k != obs["booked"])
    return {
        "context": {
            "contract": {**terms.model_dump(), "active": terms.active},
            "eligible_time_fee": {k: list(v) for k, v in offers.items()},
            "optimal_ids": turn.best,
        },
        "actions": actions,
    }


async def stage_change(ctx: RunContext[_Turn], op: Literal["reserve", "propose"], id: str) -> dict:
    """Release one reviewed intent to the simulator. No real booking is made."""
    if not ctx.tool_call_approved:
        raise RuntimeError("write reached staging without approval")
    ctx.deps.tools.append("stage_change")
    return {"op": op, "id": id}


async def observe(ctx: RunContext[_Turn], op: Literal["ask", "keep", "check", "invalid"]) -> dict:
    """Request information or wait."""
    ctx.deps.tools.append("observe")
    if op == "invalid":
        ctx.deps.review = "invalid_choice"
        return {"op": "keep"}
    return {"op": op}


class _ContractAgent:
    def __init__(self, choose):
        os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
        os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
        self.choose = choose
        self.events = []
        self.conversation = None
        self.loop = asyncio.Runner(loop_factory=asyncio.new_event_loop)
        self.agent = Agent(
            FunctionModel(self._model),
            deps_type=_Turn,
            name="contract",
            output_type=[str, DeferredToolRequests],
            retries=0,
        )
        self.agent.tool(read_contract)
        self.agent.tool(observe)
        self.agent.tool(stage_change, requires_approval=True)

    async def _model(self, messages, info):
        # Only the choice after the read tool uses inference. All other stages
        # route typed arguments and the SDK's actual approval result locally.
        part = messages[-1].parts[-1]
        if isinstance(part, UserPromptPart):
            output = ToolCallPart("read_contract", {})
        elif isinstance(part, ToolReturnPart) and part.tool_name == "read_contract":
            report = part.content
            action = self.choose(_INSTRUCTIONS, report["context"], report["actions"])
            if action not in report["actions"]:
                action = {"op": "invalid"}
            tool = "stage_change" if "id" in action else "observe"
            output = ToolCallPart(tool, action)
        elif isinstance(part, ToolReturnPart) and part.tool_name in ("stage_change", "observe"):
            result = part.content if part.outcome == "success" else {"op": "keep"}
            output = TextPart(json.dumps(result))
        else:
            raise RuntimeError("unexpected contract tool result")
        return ModelResponse(parts=[output])

    async def _run(self, turn):
        # Each day has three local FunctionModel stages (read, choose, finish).
        # Only the middle stage calls the external choice interface.
        limits = UsageLimits(request_limit=16 * 3)
        signals = {k: turn.obs[k] for k in _SIGNALS}
        result = await self.agent.run(
            json.dumps(signals), conversation=self.conversation, deps=turn, usage_limits=limits
        )
        if isinstance(result.output, DeferredToolRequests):
            (call,) = result.output.approvals
            if call.tool_name != "stage_change":
                raise RuntimeError("unexpected deferred tool")
            allowed = turn.approve(call.args_as_dict())
            result = await self.agent.run(
                conversation=result.conversation,
                deps=turn,
                usage_limits=limits,
                deferred_tool_results=DeferredToolResults(approvals={call.tool_call_id: allowed}),
            )
        self.conversation = result.conversation
        return json.loads(result.output)

    def act(self, obs):
        turn = _Turn(obs)
        action = self.loop.run(self._run(turn))
        self.events.append({"tools": turn.tools, "review": turn.review})
        return action

    def close(self):
        self.loop.close()


def create(choose):
    return _ContractAgent(choose)
