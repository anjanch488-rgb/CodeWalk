"""Code Analysis Agent: enriches static AST/structural facts with AI semantic insights."""

from __future__ import annotations

from typing import Any, Dict, List

from pydantic import BaseModel, Field

from schemas import AgentTraceItem, CodeAnalysisOutput, ComplexityEstimate
from services.ai_provider import SIMPLE_ENGLISH, AIProviderError, get_active_provider
from services.parser import parse_source_code
from workflows.state import CodeWalkState


class _AIAnalysisEnrichment(BaseModel):
    summary: str
    function_summaries: Dict[str, str] = Field(default_factory=dict)
    variable_roles: Dict[str, str] = Field(default_factory=dict)
    complexity_time: str = "O(1)"
    complexity_space: str = "O(1)"
    complexity_rationale: str = ""


async def code_analyzer_node(state: CodeWalkState) -> Dict[str, Any]:
    if not state.get("need_analysis", True):
        return {}

    code = state["code"]
    language = state["language"]
    base: CodeAnalysisOutput = state.get("analysis") or parse_source_code(code, language)
    trace = list(state.get("agent_trace") or [])

    if state.get("ai_mode") != "live_ai":
        trace.append(
            AgentTraceItem(
                agent="Code Analysis Agent",
                status="fallback",
                summary=base.summary,
            )
        )
        return {"analysis": base, "agent_trace": trace}

    provider = get_active_provider()
    system_prompt = (
        "You are the Code Analysis Agent in CodeWalk AI. "
        "Analyze the given code accurately using the supplied static facts. "
        "Provide a concise plain-English summary, 1-sentence summaries per function name, "
        "1-sentence roles per variable name, and Big-O time/space complexity estimates. "
        "For the complexity rationale, say in plain words how the work grows when the input gets bigger."
        + SIMPLE_ENGLISH
    )
    user_prompt = (
        f"Language: {language}\n"
        f"Detected functions: {[f.name for f in base.functions]}\n"
        f"Detected variables: {[v.name for v in base.variables]}\n"
        f"Control structures: {[c.label for c in base.control_structures]}\n\n"
        f"Code:\n```{language}\n{code}\n```"
    )

    try:
        enriched = await provider.generate_structured(system_prompt, user_prompt, _AIAnalysisEnrichment)
        updated = base.model_copy(deep=True)
        if enriched.summary:
            updated.summary = enriched.summary
        for fn in updated.functions:
            if fn.name in enriched.function_summaries:
                fn.summary = enriched.function_summaries[fn.name]
        for var in updated.variables:
            if var.name in enriched.variable_roles:
                var.role = enriched.variable_roles[var.name]
        updated.complexity = ComplexityEstimate(
            time=enriched.complexity_time or updated.complexity.time,
            space=enriched.complexity_space or updated.complexity.space,
            rationale=enriched.complexity_rationale or updated.complexity.rationale,
        )
        trace.append(
            AgentTraceItem(
                agent="Code Analysis Agent",
                status="completed",
                summary=f"Analyzed {len(updated.functions)} function(s), {len(updated.variables)} variable(s), complexity {updated.complexity.time}.",
            )
        )
        return {"analysis": updated, "agent_trace": trace}
    except AIProviderError as exc:
        trace.append(
            AgentTraceItem(
                agent="Code Analysis Agent",
                status="fallback",
                summary=f"Used static parser fallback ({exc.code}).",
            )
        )
        return {
            "analysis": base,
            "ai_mode": "deterministic_fallback",
            "ai_notice": str(exc),
            "agent_trace": trace,
        }
