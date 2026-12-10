"""Deterministic flowchart builder (with line mappings) and Mermaid syntax validator."""

from __future__ import annotations

import ast
import re
from typing import Dict, List, Tuple

from schemas import CodeAnalysisOutput, FlowchartOutput, SupportedLanguage


def _sanitize_label(text: str, max_len: int = 44) -> str:
    cleaned = re.sub(r'["`\[\]{}()<>#;]', " ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 3] + "..."
    return cleaned or "step"


def build_deterministic_flowchart(
    code: str,
    language: SupportedLanguage,
    analysis: CodeAnalysisOutput,
) -> FlowchartOutput:
    """Build a guaranteed-valid Mermaid flowchart with accurate line-to-node mappings."""
    if language == "python" and analysis.syntax_valid:
        try:
            return _python_ast_flowchart(code)
        except SyntaxError:
            pass
    return _generic_structural_flowchart(code, analysis)


def _python_ast_flowchart(code: str) -> FlowchartOutput:
    tree = ast.parse(code)
    lines_out: List[str] = ["flowchart TD", '    START(["Start Program"])']
    node_line_map: Dict[str, List[int]] = {}
    counter = 0

    def next_id(prefix: str = "N") -> str:
        nonlocal counter
        counter += 1
        return f"{prefix}{counter}"

    def add_stmts(stmts: List[ast.stmt], prev_nodes: List[Tuple[str, str | None]]) -> List[Tuple[str, str | None]]:
        current_prev = prev_nodes
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nid = next_id("FN")
                label = _sanitize_label(f"def {stmt.name}({', '.join(a.arg for a in stmt.args.args)})")
                lines_out.append(f'    {nid}[["{label}"]]')
                node_line_map[nid] = list(range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1))
                for src, edge_lbl in current_prev:
                    lines_out.append(f"    {src} -->|{edge_lbl}| {nid}" if edge_lbl else f"    {src} --> {nid}")
                current_prev = [(nid, None)]

            elif isinstance(stmt, ast.If):
                cond_id = next_id("IF")
                cond_lbl = _sanitize_label(f"if {ast.unparse(stmt.test)}?")
                lines_out.append(f'    {cond_id}{{"{cond_lbl}"}}')
                node_line_map[cond_id] = [stmt.lineno]
                for src, edge_lbl in current_prev:
                    lines_out.append(f"    {src} -->|{edge_lbl}| {cond_id}" if edge_lbl else f"    {src} --> {cond_id}")

                true_exits = add_stmts(stmt.body, [(cond_id, "True")])
                if stmt.orelse:
                    false_exits = add_stmts(stmt.orelse, [(cond_id, "False")])
                else:
                    false_exits = [(cond_id, "False")]
                current_prev = true_exits + false_exits

            elif isinstance(stmt, (ast.For, ast.While)):
                loop_id = next_id("LP")
                if isinstance(stmt, ast.For):
                    lbl = _sanitize_label(f"for {ast.unparse(stmt.target)} in {ast.unparse(stmt.iter)}")
                else:
                    lbl = _sanitize_label(f"while {ast.unparse(stmt.test)}")
                lines_out.append(f'    {loop_id}{{"{lbl}"}}')
                node_line_map[loop_id] = [stmt.lineno]
                for src, edge_lbl in current_prev:
                    lines_out.append(f"    {src} -->|{edge_lbl}| {loop_id}" if edge_lbl else f"    {src} --> {loop_id}")

                body_exits = add_stmts(stmt.body, [(loop_id, "Next")])
                for b_src, b_lbl in body_exits:
                    lines_out.append(f"    {b_src} -->|{b_lbl}| {loop_id}" if b_lbl else f"    {b_src} --> {loop_id}")
                current_prev = [(loop_id, "Done")]

            else:
                nid = next_id("ST")
                snippet = _sanitize_label(ast.unparse(stmt))
                lines_out.append(f'    {nid}["L{stmt.lineno}: {snippet}"]')
                node_line_map[nid] = [stmt.lineno]
                for src, edge_lbl in current_prev:
                    lines_out.append(f"    {src} -->|{edge_lbl}| {nid}" if edge_lbl else f"    {src} --> {nid}")
                current_prev = [(nid, None)]

        return current_prev

    exits = add_stmts(tree.body, [("START", None)])
    lines_out.append('    END(["End Program"])')
    for src, edge_lbl in exits:
        lines_out.append(f"    {src} -->|{edge_lbl}| END" if edge_lbl else f"    {src} --> END")

    mermaid_code = "\n".join(lines_out)
    return FlowchartOutput(
        mermaid_code=mermaid_code,
        node_line_map=node_line_map,
        summary=f"Generated AST control-flow graph with {len(node_line_map)} mapped nodes.",
        validated=True,
    )


def _generic_structural_flowchart(code: str, analysis: CodeAnalysisOutput) -> FlowchartOutput:
    lines_out: List[str] = ["flowchart TD", '    START(["Start Program"])']
    node_line_map: Dict[str, List[int]] = {}
    raw_lines = code.splitlines()
    prev = "START"
    counter = 0

    for idx, raw in enumerate(raw_lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped in ("{", "}") or stripped.startswith(("//", "#", "/*", "*")):
            continue
        counter += 1
        if counter > 24:
            nid = "MORE"
            lines_out.append('    MORE["... remaining lines ..."]')
            lines_out.append(f"    {prev} --> MORE")
            prev = nid
            break

        nid = f"N{counter}"
        label = _sanitize_label(f"L{idx}: {stripped}")
        if re.match(r"^(if|else if|while|for)\b", stripped):
            lines_out.append(f'    {nid}{{"{label}"}}')
        else:
            lines_out.append(f'    {nid}["{label}"]')
        node_line_map[nid] = [idx]
        lines_out.append(f"    {prev} --> {nid}")
        prev = nid

    lines_out.append('    END(["End Program"])')
    lines_out.append(f"    {prev} --> END")
    return FlowchartOutput(
        mermaid_code="\n".join(lines_out),
        node_line_map=node_line_map,
        summary=f"Generated structural flowchart with {len(node_line_map)} line-mapped nodes.",
        validated=True,
    )


def validate_and_repair_mermaid(mermaid_code: str) -> Tuple[bool, str, List[str]]:
    """Verify Mermaid flowchart syntax and repair common LLM formatting issues."""
    warnings: List[str] = []
    cleaned = mermaid_code.strip()
    fence = re.search(r"```(?:mermaid)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()

    if not cleaned:
        return False, "flowchart TD\n    START([\"Empty\"]) --> END([\"Done\"])", ["Empty Mermaid output replaced with fallback."]

    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    header = lines[0].strip()
    if not re.match(r"^(flowchart|graph)\s+(TD|TB|LR|RL|BT)\b", header):
        lines.insert(0, "flowchart TD")
        warnings.append("Added missing 'flowchart TD' header.")

    # Ensure balanced quotes on each line
    fixed_lines: List[str] = []
    for ln in lines:
        if ln.count('"') % 2 != 0:
            ln = ln.replace('"', "'")
            warnings.append("Normalized unbalanced quotes in Mermaid label.")
        fixed_lines.append(ln)

    result = "\n".join(fixed_lines)
    has_edges = "-->" in result or "---" in result
    if not has_edges and len(fixed_lines) < 3:
        return False, result, warnings + ["Flowchart lacks connected edges."]

    return True, result, warnings
