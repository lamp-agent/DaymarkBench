"""The Agents SDK Runner loads and commits turns in its in-memory SQLite session."""

from agents import Agent, Model, ModelResponse, RunConfig, Runner, SQLiteSession
from agents.usage import Usage
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from .common import SYSTEM, AsyncSession


class _LocalModel(Model):
    def __init__(self, complete):
        self.complete = complete

    async def get_response(self, system_instructions, input, *args, **kwargs):
        turns = [("system", system_instructions)]
        for msg in input:
            content = msg["content"]
            if isinstance(content, list):
                content = content[0]["text"]
            turns.append((msg["role"], content))
        text = self.complete(turns)
        output = ResponseOutputMessage(
            id=f"message_{len(turns)}",
            type="message",
            role="assistant",
            status="completed",
            content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
        )
        return ModelResponse(output=[output], usage=Usage(requests=1), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError("Only non-streaming completions are supported")


class RunnerSession(AsyncSession):
    def __init__(self):
        super().__init__()
        self.agent = Agent(name="booking", instructions=SYSTEM, model=_LocalModel(self.complete))
        self.session = SQLiteSession("month", ":memory:")

    def decide(self, prompt):
        result = self.loop.run(
            Runner.run(
                self.agent,
                prompt,
                session=self.session,
                max_turns=1,
                run_config=RunConfig(tracing_disabled=True),
            )
        )
        return result.final_output

    def close(self):
        self.session.close()
        super().close()


def create():
    return RunnerSession()
