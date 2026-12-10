"""Explanation Agent: creates beginner-friendly line-by-line explanations and concept guides."""

from __future__ import annotations

from typing import Any, Dict, List

from schemas import AgentTraceItem, ConceptExample, ExplanationOutput, LineExplanation
from services.ai_provider import SIMPLE_ENGLISH, AIProviderError, get_active_provider
from workflows.state import CodeWalkState


def _fallback_line_explanations(code: str, language: str) -> ExplanationOutput:
    items: List[LineExplanation] = []
    for idx, raw in enumerate(code.splitlines(), start=1):
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith(("#", "//", "/*", "*")):
            desc = "A note for humans. The computer skips this line completely."
            concept = "Comment"
        elif stripped.startswith(("def ", "function ")) or ("(" in stripped and ")" in stripped and stripped.endswith("{")):
            desc = "Writes down a recipe (a function) and gives it a name. Nothing runs yet. It only runs when someone calls it."
            concept = "Function Definition"
        elif stripped.startswith(("for ", "while ")):
            desc = "Starts a loop. The lines inside get repeated again and again, like doing the same chore many times."
            concept = "Loop"
        elif stripped.startswith(("if ", "elif ", "else", "else if")):
            desc = "Asks a yes/no question. If the answer is yes, the lines under it run. If not, the computer skips them."
            concept = "Conditional"
        elif stripped.startswith("return"):
            desc = "The function is finished and hands its answer back to whoever asked for it."
            concept = "Return Statement"
        elif "print(" in stripped or "console.log(" in stripped or "printf(" in stripped or "System.out" in stripped:
            desc = "Shows something on the screen so you can see what the program is thinking."
            concept = "Output"
        elif "=" in stripped and "==" not in stripped:
            desc = "Puts a value into a labelled box (a variable). If the box already has something, it gets replaced."
            concept = "Variable Assignment"
        else:
            desc = f"The computer does this step: {stripped[:60]}"
            concept = "Statement"
        items.append(LineExplanation(line=idx, code=raw, explanation=desc, concept=concept))

    return ExplanationOutput(
        overview="Here is a simple line-by-line guide. Add an AI key in backend/.env to get friendlier, more detailed explanations.",
        line_explanations=items,
        key_concepts=[
            ConceptExample(
                title="Step-by-Step Control Flow",
                explanation="A program reads your code from top to bottom, one line at a time. Questions (if), repeats (loops) and recipes (functions) can make it jump around.",
                example="Open the Execution Visualizer and press Play to watch the values change one step at a time.",
            )
        ],
    )


async def explanation_agent_node(state: CodeWalkState) -> Dict[str, Any]:
    if not state.get("need_explanation", False):
        return {}

    code = state["code"]
    language = state["language"]
    focus_line = state.get("focus_line")
    user_question = state.get("user_question")
    trace = list(state.get("agent_trace") or [])

    if state.get("ai_mode") != "live_ai":
        fb = _fallback_line_explanations(code, language)
        trace.append(
            AgentTraceItem(
                agent="Explanation Agent",
                status="fallback",
                summary=f"Generated {len(fb.line_explanations)} structural line explanation(s).",
            )
        )
        return {"explanation": fb, "agent_trace": trace}

    numbered_code = "\n".join(f"{i}: {line}" for i, line in enumerate(code.splitlines(), start=1))
    extra = ""
    if focus_line:
        extra += f"\nPay special attention to line {focus_line}."
    if user_question:
        extra += f"\nUser question: {user_question}"

    provider = get_active_provider()
    try:
        result = await provider.generate_structured(
            system_prompt=(
                "You are the Explanation Agent in CodeWalk AI. "
                "Provide a clear overview, beginner-friendly line-by-line explanations for every non-empty code line, "
                "and 1-3 key programming concepts with short concrete examples."
                + SIMPLE_ENGLISH
            ),
            user_prompt=f"Language: {language}{extra}\n\nNumbered code:\n{numbered_code}",
            schema=ExplanationOutput,
        )
        # Ensure original line text is preserved cleanly
        raw_lines = code.splitlines()
        for item in result.line_explanations:
            if 1 <= item.line <= len(raw_lines) and not item.code:
                item.code = raw_lines[item.line - 1]
        trace.append(
            AgentTraceItem(
                agent="Explanation Agent",
                status="completed",
                summary=f"Explained {len(result.line_explanations)} line(s) and {len(result.key_concepts)} concept(s).",
            )
        )
        return {"explanation": result, "agent_trace": trace}
    except AIProviderError as exc:
        fb = _fallback_line_explanations(code, language)
        trace.append(
            AgentTraceItem(
                agent="Explanation Agent",
                status="fallback",
                summary=f"Used structural line fallback ({exc.code}).",
            )
        )
        return {
            "explanation": fb,
            "ai_mode": "deterministic_fallback",
            "ai_notice": str(exc),
            "agent_trace": trace,
        }
