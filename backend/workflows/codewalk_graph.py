"""Compiled LangGraph multi-agent workflow for CodeWalk AI."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict

from langgraph.graph import END, START, StateGraph

from agents.code_analyzer import code_analyzer_node
from agents.debugger_agent import debugger_agent_node
from agents.execution_agent import execution_agent_node
from agents.explanation_agent import explanation_agent_node
from agents.flowchart_agent import flowchart_agent_node
from agents.orchestrator import orchestrator_node
from agents.review_agent import review_agent_node
from workflows.state import CodeWalkState


def _route_after_orchestrator(state: CodeWalkState) -> str:
    return "code_analyzer"


def _route_after_analysis(state: CodeWalkState) -> str:
    if state.get("need_execution"):
        return "execution_agent"
    if state.get("need_explanation"):
        return "explanation_agent"
    if state.get("need_flowchart"):
        return "flowchart_agent"
    if state.get("need_debug"):
        return "debugger_agent"
    return "review_agent"


def _route_after_execution(state: CodeWalkState) -> str:
    if state.get("need_explanation"):
        return "explanation_agent"
    if state.get("need_flowchart"):
        return "flowchart_agent"
    if state.get("need_debug"):
        return "debugger_agent"
    return "review_agent"


def _route_after_explanation(state: CodeWalkState) -> str:
    if state.get("need_flowchart"):
        return "flowchart_agent"
    if state.get("need_debug"):
        return "debugger_agent"
    return "review_agent"


def _route_after_flowchart(state: CodeWalkState) -> str:
    if state.get("need_debug"):
        return "debugger_agent"
    return "review_agent"


@lru_cache(maxsize=1)
def get_codewalk_graph():
    builder = StateGraph(CodeWalkState)

    builder.add_node("orchestrator", orchestrator_node)
    builder.add_node("code_analyzer", code_analyzer_node)
    builder.add_node("execution_agent", execution_agent_node)
    builder.add_node("explanation_agent", explanation_agent_node)
    builder.add_node("flowchart_agent", flowchart_agent_node)
    builder.add_node("debugger_agent", debugger_agent_node)
    builder.add_node("review_agent", review_agent_node)

    builder.add_edge(START, "orchestrator")
    builder.add_conditional_edges("orchestrator", _route_after_orchestrator, {"code_analyzer": "code_analyzer"})
    builder.add_conditional_edges(
        "code_analyzer",
        _route_after_analysis,
        {
            "execution_agent": "execution_agent",
            "explanation_agent": "explanation_agent",
            "flowchart_agent": "flowchart_agent",
            "debugger_agent": "debugger_agent",
            "review_agent": "review_agent",
        },
    )
    builder.add_conditional_edges(
        "execution_agent",
        _route_after_execution,
        {
            "explanation_agent": "explanation_agent",
            "flowchart_agent": "flowchart_agent",
            "debugger_agent": "debugger_agent",
            "review_agent": "review_agent",
        },
    )
    builder.add_conditional_edges(
        "explanation_agent",
        _route_after_explanation,
        {
            "flowchart_agent": "flowchart_agent",
            "debugger_agent": "debugger_agent",
            "review_agent": "review_agent",
        },
    )
    builder.add_conditional_edges(
        "flowchart_agent",
        _route_after_flowchart,
        {
            "debugger_agent": "debugger_agent",
            "review_agent": "review_agent",
        },
    )
    builder.add_edge("debugger_agent", "review_agent")
    builder.add_edge("review_agent", END)

    return builder.compile()


async def run_codewalk_workflow(initial_state: Dict[str, Any]) -> CodeWalkState:
    graph = get_codewalk_graph()
    result = await graph.ainvoke(initial_state)
    return result
