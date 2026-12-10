"""Review Agent: validates structured outputs, Mermaid syntax, completeness, and sets mascot state."""

from __future__ import annotations

from typing import Any, Dict, List

from schemas import AgentTraceItem, ReviewOutput, RobotState
from services.visualization import validate_and_repair_mermaid
from workflows.state import CodeWalkState


async def review_agent_node(state: CodeWalkState) -> Dict[str, Any]:
    checks_passed: List[str] = []
    warnings: List[str] = []
    mermaid_valid = True

    analysis = state.get("analysis")
    explanation = state.get("explanation")
    execution = state.get("execution")
    flowchart = state.get("flowchart")
    debug = state.get("debug")

    if analysis is not None:
        checks_passed.append("Static analysis schema verified.")
        if not analysis.language_match:
            warnings.append(
                f"Code looks closer to {analysis.detected_language.upper()} than selected {state['language'].upper()}."
            )

    if flowchart is not None:
        ok, repaired, mermaid_warnings = validate_and_repair_mermaid(flowchart.mermaid_code)
        mermaid_valid = ok
        flowchart.mermaid_code = repaired
        flowchart.validated = ok
        warnings.extend(mermaid_warnings)
        if ok:
            checks_passed.append("Mermaid flowchart syntax validated.")
        else:
            warnings.append("Mermaid flowchart required fallback normalization.")

    if explanation is not None:
        if explanation.line_explanations:
            checks_passed.append(f"Explanation covers {len(explanation.line_explanations)} line(s).")
        else:
            warnings.append("Line-by-line explanations were empty.")

    if debug is not None:
        if debug.original_code != state["code"]:
            debug.original_code = state["code"]
            warnings.append("Restored original_code integrity in debugger payload.")
        checks_passed.append("Debugger preserved original code separately from fix.")

    if execution is not None:
        if execution.supported:
            checks_passed.append(f"Sandboxed trace recorded {len(execution.steps)} step(s).")
        else:
            checks_passed.append("Static-only mode enforced for unsupported runtime language.")

    # Determine honest robot state and short message from actual pipeline results
    robot_state: RobotState = "success"
    robot_message = "All done! I checked your code. Take a look."

    if analysis and not analysis.syntax_valid:
        robot_state = "error"
        robot_message = analysis.syntax_error or "Syntax error detected."
    elif execution and execution.status in ("runtime_error", "blocked", "timeout"):
        robot_state = "error"
        robot_message = execution.message
    elif state.get("task") == "debug" and debug and debug.has_issues:
        robot_state = "speaking"
        robot_message = f"Found {len(debug.issues)} issue(s) with suggested fixes."
    elif state.get("task") == "execute" and execution and not execution.supported:
        robot_state = "speaking"
        robot_message = f"{state['language'].upper()} runtime sandbox unavailable; static view ready."
    elif state.get("ai_mode") == "deterministic_fallback":
        robot_state = "speaking"
        robot_message = "All done! Add a free AI key in Settings and I can explain even more."
    elif state.get("task") == "explain":
        robot_state = "speaking"
        robot_message = "Your line-by-line explanation is ready."

    review = ReviewOutput(
        approved=mermaid_valid,
        mermaid_valid=mermaid_valid,
        checks_passed=checks_passed,
        warnings=warnings,
    )

    trace = list(state.get("agent_trace") or [])
    trace.append(
        AgentTraceItem(
            agent="Review Agent",
            status="completed",
            summary=f"Passed {len(checks_passed)} validation check(s), {len(warnings)} warning(s).",
        )
    )

    return {
        "flowchart": flowchart,
        "debug": debug,
        "review": review,
        "robot_state": robot_state,
        "robot_message": robot_message,
        "agent_trace": trace,
    }
