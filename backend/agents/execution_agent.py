"""Execution Analysis Agent: captures real sandbox traces and summarizes control flow."""

from __future__ import annotations

from typing import Any, Dict

from pydantic import BaseModel

from schemas import AgentTraceItem, ExecutionOutput
from services.ai_provider import SIMPLE_ENGLISH, AIProviderError, get_active_provider
from services.execution import execute_in_sandbox
from workflows.state import CodeWalkState


class _ExecutionNarrative(BaseModel):
    narrative_summary: str


async def execution_agent_node(state: CodeWalkState) -> Dict[str, Any]:
    if not state.get("need_execution", False):
        return {}

    code = state["code"]
    language = state["language"]
    max_steps = state.get("max_steps")
    trace = list(state.get("agent_trace") or [])

    exec_result: ExecutionOutput = execute_in_sandbox(code, language, max_steps=max_steps)

    # Summarize ONLY observed sandbox output; never invent execution steps
    if exec_result.supported and exec_result.steps and state.get("ai_mode") == "live_ai":
        provider = get_active_provider()
        sample_steps = [
            f"Step {s.step} (L{s.line} {s.event}): vars={s.variables}, note={s.note}"
            for s in exec_result.steps[:20]
        ]
        try:
            narrative = await provider.generate_structured(
                system_prompt=(
                    "You are the Execution Analysis Agent. Summarize the actual captured execution trace "
                    "in 2-3 clear sentences for a learner. Do NOT invent steps or values not in the trace."
                    + SIMPLE_ENGLISH
                ),
                user_prompt=(
                    f"Status: {exec_result.status}\n"
                    f"Total steps: {len(exec_result.steps)}\n"
                    f"Stdout: {exec_result.stdout[:500]}\n"
                    f"Sample trace:\n" + "\n".join(sample_steps)
                ),
                schema=_ExecutionNarrative,
            )
            exec_result.narrative_summary = narrative.narrative_summary
        except AIProviderError:
            exec_result.narrative_summary = exec_result.message
    else:
        exec_result.narrative_summary = exec_result.message

    trace_status = "completed" if exec_result.supported else "skipped"
    trace.append(
        AgentTraceItem(
            agent="Execution Analysis Agent",
            status=trace_status,
            summary=exec_result.message,
        )
    )
    return {"execution": exec_result, "agent_trace": trace}
