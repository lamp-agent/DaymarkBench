"""A conversation graph with an in-memory checkpoint for each monthly session."""

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langsmith import tracing_context

from .common import SYSTEM, Session


class GraphSession(Session):
    def __init__(self):
        super().__init__()
        builder = StateGraph(MessagesState)
        builder.add_node("decide", self._choose)
        builder.add_edge(START, "decide")
        builder.add_edge("decide", END)
        self.graph = builder.compile(checkpointer=InMemorySaver())
        self.config = {"configurable": {"thread_id": "month"}}

    def _choose(self, state: MessagesState):
        roles = {"human": "user", "ai": "assistant"}
        turns = [("system", SYSTEM)]
        turns.extend((roles[m.type], m.content) for m in state["messages"])
        return {"messages": [AIMessage(content=self.complete(turns))]}

    def decide(self, prompt):
        with tracing_context(enabled=False):
            state = self.graph.invoke({"messages": [HumanMessage(content=prompt)]}, self.config)
        return state["messages"][-1].content


def create():
    return GraphSession()
