"""Flowchart Agent: generates valid Mermaid flowcharts with line-to-node execution mapping."""

from __future__ import annotations

from typing import Any, Dict

from schemas import AgentTraceItem, FlowchartOutput
from services.ai_provider import AIProviderError, get_active_provider
from services.parser import parse_source_code
from services.visualization import build_deterministic_flowchart, validate_and_repair_mermaid
from workflows.state import CodeWalkState


async def flowchart_agent_node(state: CodeWalkState) -> Dict[str, Any]:
    if not state.get("need_flowchart", False):
        return {}

    code = state["code"]
    language = state["language"]
    analysis = state.get("analysis") or parse_source_code(code, language)
    trace = list(state.get("agent_trace") or [])

    # Python AST flowchart produces exact control-flow branches and line mappings.
    deterministic = build_deterministic_flowchart(code, language, analysis)

    if language == "python" and analysis.syntax_valid:
        trace.append(
            AgentTraceItem(
                agent="Flowchart Agent",
                status="completed",
                summary=deterministic.summary,
            )
        )
        return {"flowchart": deterministic, "agent_trace": trace}

    # For C/C++/Java/JS, attempt AI control-flow refinement if live AI is enabled
    if state.get("ai_mode") == "live_ai":
        numbered_code = "\n".join(f"{i}: {ln}" for i, ln in enumerate(code.splitlines(), start=1))
        provider = get_active_provider()
        try:
            ai_flow = await provider.generate_structured(
                system_prompt=(
                    "You are the Flowchart Agent. Generate valid Mermaid `flowchart TD` syntax "
                    "representing the control flow (branches, loops, function calls) of the code. "
                    "Quote all node labels cleanly like N1[\"Label\"]. "
                    "Also return node_line_map mapping each node ID (e.g. N1) to the 1-based source line numbers it represents."
                ),
                user_prompt=f"Language: {language}\n\nNumbered code:\n{numbered_code}",
                schema=FlowchartOutput,
            )
            ok, fixed_code, _ = validate_and_repair_mermaid(ai_flow.mermaid_code)
            if ok and ai_flow.node_line_map:
                ai_flow.mermaid_code = fixed_code
                ai_flow.validated = True
                trace.append(
                    AgentTraceItem(
                        agent="Flowchart Agent",
                        status="completed",
                        summary=f"Generated AI control-flow diagram ({len(ai_flow.node_line_map)} mapped nodes).",
                    )
                )
                return {"flowchart": ai_flow, "agent_trace": trace}
        except AIProviderError:
            pass

    trace.append(
        AgentTraceItem(
            agent="Flowchart Agent",
            status="fallback" if state.get("ai_mode") != "live_ai" else "completed",
            summary=deterministic.summary,
        )
    )
    return {"flowchart": deterministic, "agent_trace": trace}
