"""Variant 1: the CodeHealth agent as an explicit LangGraph loop."""
import time
from pathlib import Path
from typing import Callable

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from api_agent.tools import make_tools
from shared.config import MAX_TURNS, MODEL, RunResult
from shared.prompt import SYSTEM_PROMPT, build_task


def run(project_path: Path, on_event: Callable[[str], None]) -> RunResult:
    """Audit the project and return the report with usage numbers."""
    tools = make_tools(project_path, on_event)
    llm = ChatAnthropic(model=MODEL, max_tokens=8192).bind_tools(tools)

    def agent_node(state: MessagesState) -> dict:
        return {"messages": [llm.invoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)   # tool calls -> "tools", else END
    graph.add_edge("tools", "agent")

    start = time.perf_counter()
    try:
        state = graph.compile().invoke({"messages": [HumanMessage(build_task("langgraph", project_path.name))]},
                                       {"recursion_limit": 2 * MAX_TURNS + 1})
    except GraphRecursionError:
        raise RuntimeError("Agent stopped: turn limit reached") from None
    duration = time.perf_counter() - start

    ai_messages = [m for m in state["messages"] if isinstance(m, AIMessage)]
    usage = [m.usage_metadata for m in ai_messages if m.usage_metadata]
    return RunResult(
        report=ai_messages[-1].text.strip(),
        duration_s=duration,
        input_tokens=sum(u["input_tokens"] for u in usage),   # langchain-anthropic includes cache tokens
        cached_input_tokens=sum((u.get("input_token_details") or {}).get("cache_read") or 0 for u in usage),
        output_tokens=sum(u["output_tokens"] for u in usage),
        tool_calls=sum(isinstance(m, ToolMessage) for m in state["messages"]),
        cost_usd=None,
    )
