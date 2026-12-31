"""ToolCallingAgent keeps the decision steps and returns answers via final_answer only."""

from smolagents import Model, ToolCallingAgent
from smolagents.agents import EMPTY_PROMPT_TEMPLATES
from smolagents.models import (
    ChatMessage,
    ChatMessageToolCall,
    ChatMessageToolCallFunction,
    MessageRole,
)
from smolagents.monitoring import LogLevel

from .common import SYSTEM, Session


class _LocalModel(Model):
    def __init__(self, complete):
        super().__init__(model_id="booking")
        self.complete = complete

    def generate(self, messages, **kwargs):
        turns = []
        for msg in messages:
            # The tool-call observation repeats the validated assistant action.
            if msg.role in (MessageRole.TOOL_CALL, MessageRole.TOOL_RESPONSE):
                continue
            content = msg.content[0]["text"]
            if msg.role == MessageRole.USER:
                content = content.removeprefix("New task:\n")
            turns.append((msg.role.value, content))
        text = self.complete(turns)
        # The model can only supply JSON data. Never let it choose a runnable tool.
        fn = ChatMessageToolCallFunction(name="final_answer", arguments={"answer": text})
        call = ChatMessageToolCall(id=f"answer_{len(turns)}", type="function", function=fn)
        return ChatMessage(role=MessageRole.ASSISTANT, content=text, tool_calls=[call])


class ToolSession(Session):
    def __init__(self):
        super().__init__()
        self.agent = ToolCallingAgent(
            tools=[],
            model=_LocalModel(self.complete),
            max_steps=1,
            verbosity_level=LogLevel.OFF,
            instructions=SYSTEM,
            prompt_templates={
                **EMPTY_PROMPT_TEMPLATES,
                "system_prompt": "{{ custom_instructions }}",
            },
        )

    def decide(self, prompt):
        return str(self.agent.run(prompt, reset=False))


def create():
    return ToolSession()
