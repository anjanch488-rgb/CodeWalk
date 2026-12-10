"""Orchestrator Agent: inspects user intent, sets routing plan, and initializes workflow state."""

from __future__ import annotations

from typing import Any, Dict

from config import get_settings
from schemas import AgentTraceItem
from services.parser import parse_source_code
from workflows.state import CodeWalkState


async def orchestrator_node(state: CodeWalkState) -> Dict[str, Any]:
    task = state.get("task", "analyze")
    code = state["code"]
    language = state["language"]

    # Always compute deterministic static parse upfront so downstream agents share verified AST/structure
    static_analysis = parse_source_code(code, language)

    need_analysis = True
    need_execution = task in ("analyze", "execute")
    need_explanation = task in ("analyze", "explain")
    need_flowchart = task in ("analyze", "flowchart")
    need_debug = task == "debug" or not static_analysis.syntax_valid

    settings = get_settings()
    ai_mode = "live_ai" if settings.is_provider_configured() else "deterministic_fallback"
    ai_notice = None if ai_mode == "live_ai" else (
        "No AI key yet, so I am using my built-in simple explanations. Open Settings and paste a free Gemini key to unlock full AI tutoring."
    )

    trace = list(state.get("agent_trace") or [])
    trace.append(
        AgentTraceItem(
            agent="Orchestrator Agent",
            status="completed",
            summary=f"Routed '{task}' task for {language.upper()} ({static_analysis.line_count} lines).",
        )
    )

    return {
        "analysis": static_analysis,
        "need_analysis": need_analysis,
        "need_execution": need_execution,
        "need_explanation": need_explanation,
        "need_flowchart": need_flowchart,
        "need_debug": need_debug,
        "ai_mode": ai_mode,
        "ai_notice": ai_notice,
        "agent_trace": trace,
    }
