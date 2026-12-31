"""One Pydantic AI Conversation across sixteen Agent runs."""

import os

from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

from .common import SYSTEM, AsyncSession


class PydanticSession(AsyncSession):
    def __init__(self):
        super().__init__()
        # Pydantic AI normally checks its version after displaying the first banner.
        os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
        os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
        self.agent = Agent(
            FunctionModel(self._model), system_prompt=SYSTEM, retries=0, name="booking"
        )
        self.conversation = None

    async def _model(self, messages, info):
        roles = {"system-prompt": "system", "user-prompt": "user", "text": "assistant"}
        turns = [(roles[p.part_kind], p.content) for msg in messages for p in msg.parts]
        return ModelResponse(parts=[TextPart(self.complete(turns))])

    def decide(self, prompt):
        result = self.loop.run(self.agent.run(prompt, conversation=self.conversation))
        self.conversation = result.conversation
        return result.output


def create():
    return PydanticSession()
