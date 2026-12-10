"""Debugging Agent: identifies syntax/logic bugs and proposes corrected code separately."""

from __future__ import annotations

from typing import Any, Dict, List

from pydantic import BaseModel, Field

from schemas import AgentTraceItem, DebugIssue, DebugOutput
from services.ai_provider import SIMPLE_ENGLISH, AIProviderError, get_active_provider
from services.parser import parse_source_code
from workflows.state import CodeWalkState


class _AIDebugResult(BaseModel):
    has_issues: bool
    summary: str
    issues: List[DebugIssue] = Field(default_factory=list)
    corrected_code: str
    changes_overview: List[str] = Field(default_factory=list)


async def debugger_agent_node(state: CodeWalkState) -> Dict[str, Any]:
    if not state.get("need_debug", False):
        return {}

    code = state["code"]
    language = state["language"]
    analysis = state.get("analysis") or parse_source_code(code, language)
    execution = state.get("execution")
    trace = list(state.get("agent_trace") or [])

    static_issues: List[DebugIssue] = []
    if not analysis.syntax_valid and analysis.syntax_error:
        static_issues.append(
            DebugIssue(
                severity="error",
                title="Syntax Error Detected",
                cause=analysis.syntax_error,
                suggestion="Fix the syntax mismatch at the reported line before running the program.",
            )
        )
    if execution and execution.stderr:
        static_issues.append(
            DebugIssue(
                severity="error",
                title="Runtime / Sandbox Exception",
                cause=execution.stderr.splitlines()[0],
                suggestion="Inspect the failing line and guard edge-case inputs or infinite loops.",
            )
        )

    if state.get("ai_mode") != "live_ai":
        summary = (
            f"Static check found {len(static_issues)} issue(s)."
            if static_issues
            else "No syntax errors found by static check. Connect a Gemini API key in backend/.env for deep logical bug detection."
        )
        fallback = DebugOutput(
            has_issues=bool(static_issues),
            summary=summary,
            issues=static_issues,
            original_code=code,
            corrected_code=code,
            changes_overview=[],
        )
        trace.append(
            AgentTraceItem(
                agent="Debugging Agent",
                status="fallback",
                summary=summary,
            )
        )
        return {"debug": fallback, "agent_trace": trace}

    numbered_code = "\n".join(f"{i}: {ln}" for i, ln in enumerate(code.splitlines(), start=1))
    context_notes = ""
    if static_issues:
        context_notes += "\nStatic/runtime diagnostics:\n" + "\n".join(f"- {i.title}: {i.cause}" for i in static_issues)
    if state.get("user_question"):
        context_notes += f"\nUser note: {state['user_question']}"

    provider = get_active_provider()
    try:
        ai_res = await provider.generate_structured(
            system_prompt=(
                "You are the Debugging Agent in CodeWalk AI. "
                "Inspect the code for syntax bugs, logical bugs (off-by-one, infinite loops, wrong conditions, edge cases), "
                "and runtime errors. Explain each cause in simple beginner-friendly language, suggest fixes, "
                "and provide complete working `corrected_code` while keeping the original code untouched."
                + SIMPLE_ENGLISH
            ),
            user_prompt=f"Language: {language}{context_notes}\n\nNumbered code:\n{numbered_code}",
            schema=_AIDebugResult,
        )
        debug_output = DebugOutput(
            has_issues=ai_res.has_issues or bool(static_issues),
            summary=ai_res.summary,
            issues=ai_res.issues or static_issues,
            original_code=code,
            corrected_code=ai_res.corrected_code or code,
            changes_overview=ai_res.changes_overview,
        )
        trace.append(
            AgentTraceItem(
                agent="Debugging Agent",
                status="completed",
                summary=f"Found {len(debug_output.issues)} issue(s) and prepared corrected code.",
            )
        )
        return {"debug": debug_output, "agent_trace": trace}
    except AIProviderError as exc:
        fallback = DebugOutput(
            has_issues=bool(static_issues),
            summary=f"AI debugger unavailable ({exc.code}); showing static diagnostics only.",
            issues=static_issues,
            original_code=code,
            corrected_code=code,
            changes_overview=[],
        )
        trace.append(
            AgentTraceItem(
                agent="Debugging Agent",
                status="fallback",
                summary=fallback.summary,
            )
        )
        return {
            "debug": fallback,
            "ai_mode": "deterministic_fallback",
            "ai_notice": str(exc),
            "agent_trace": trace,
        }
