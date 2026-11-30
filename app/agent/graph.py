"""The agent as a LangGraph flowchart.

    START -> agent --(asks for a tool)--> tools -> agent -> ... -> END
                  +--(plain answer)----> END

Write tools pause the graph with interrupt(); the UI resumes it with
Command(resume={"approved": ..., "selected": [...]}).
"""
from langchain_core.messages import SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.llm import bind_tools, get_chat_model
from app.agent.prompts import build_system_prompt
from app.agent.tools import make_tools
from app.security.auth import CurrentUser

MAX_STEPS = 12  # safety limit on think->tool loops per user message


def build_agent(user: CurrentUser, llm=None, checkpointer=None):
    tools = make_tools(user)
    model = bind_tools(llm or get_chat_model(), tools)
    system = SystemMessage(build_system_prompt(user))

    def agent(state: MessagesState):
        return {"messages": [model.invoke([system, *state["messages"]])]}

    g = StateGraph(MessagesState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer or InMemorySaver())


def run_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS * 2 + 1}
