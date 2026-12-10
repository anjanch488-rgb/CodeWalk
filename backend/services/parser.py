"""Deterministic static code parser for Python (AST) and C/C++/Java/JS (structural)."""

from __future__ import annotations

import ast
import re
from typing import Dict, List, Optional, Set, Tuple

from schemas import (
    CodeAnalysisOutput,
    ComplexityEstimate,
    ControlStructure,
    SupportedLanguage,
    SymbolFunction,
    SymbolVariable,
)


def parse_source_code(code: str, language: SupportedLanguage) -> CodeAnalysisOutput:
    """Analyze source code deterministically without executing it."""
    lines = code.splitlines()
    line_count = len(lines)

    if language == "python":
        return _parse_python_ast(code, line_count)
    return _parse_c_family_structure(code, language, line_count)


def detect_probable_language(code: str, selected: SupportedLanguage) -> Tuple[str, bool]:
    """Heuristically check if code looks like the selected language."""
    text = code.strip()
    if not text:
        return selected, True

    scores: Dict[str, int] = {"python": 0, "javascript": 0, "java": 0, "cpp": 0, "c": 0}
    if re.search(r"^\s*def\s+\w+\s*\(.*\)\s*:", text, re.MULTILINE):
        scores["python"] += 3
    if re.search(r"^\s*(import|from)\s+\w+", text, re.MULTILINE) and ";" not in text:
        scores["python"] += 2
    if "print(" in text and ";" not in text:
        scores["python"] += 1

    if re.search(r"\b(console\.log|const\s+|let\s+|function\s+\w+|=>)\b", text):
        scores["javascript"] += 3
    if re.search(r"\bpublic\s+class\b|\bSystem\.out\.println\b|\bpublic\s+static\s+void\s+main\b", text):
        scores["java"] += 4
    if re.search(r"#include\s*<iostream>|\bstd::|\bcout\s*<<|\bcin\s*>>|\bvector<", text):
        scores["cpp"] += 4
    if re.search(r"#include\s*<stdio\.h>|\bprintf\s*\(|\bscanf\s*\(", text):
        scores["c"] += 3

    best_lang = max(scores, key=lambda k: scores[k])
    if scores[best_lang] == 0:
        return selected, True
    return best_lang, (best_lang == selected or (selected in ("c", "cpp") and best_lang in ("c", "cpp")))


def _parse_python_ast(code: str, line_count: int) -> CodeAnalysisOutput:
    detected, lang_match = detect_probable_language(code, "python")
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        err_msg = f"Line {exc.lineno}: {exc.msg}" if exc.lineno else str(exc.msg)
        return CodeAnalysisOutput(
            detected_language=detected,
            language_match=lang_match,
            summary="Python syntax error detected during AST parsing.",
            line_count=line_count,
            syntax_valid=False,
            syntax_error=err_msg,
        )

    functions: List[SymbolFunction] = []
    variables: List[SymbolVariable] = []
    controls: List[ControlStructure] = []
    seen_vars: Set[Tuple[str, str]] = set()
    max_loop_depth = 0
    has_recursion = False

    def walk_scope(node: ast.AST, scope: str, loop_depth: int) -> None:
        nonlocal max_loop_depth, has_recursion
        max_loop_depth = max(max_loop_depth, loop_depth)

        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                params = [arg.arg for arg in child.args.args]
                recursive = _calls_self(child, child.name)
                if recursive:
                    has_recursion = True
                    controls.append(
                        ControlStructure(
                            kind="recursion",
                            line=child.lineno,
                            end_line=getattr(child, "end_lineno", None),
                            label=f"Recursive function {child.name}()",
                        )
                    )
                functions.append(
                    SymbolFunction(
                        name=child.name,
                        line=child.lineno,
                        end_line=getattr(child, "end_lineno", None),
                        params=params,
                        is_recursive=recursive,
                    )
                )
                for p in params:
                    if (p, child.name) not in seen_vars:
                        seen_vars.add((p, child.name))
                        variables.append(
                            SymbolVariable(name=p, line=child.lineno, scope=child.name, inferred_type="parameter")
                        )
                walk_scope(child, child.name, loop_depth)
                continue

            if isinstance(child, ast.For):
                controls.append(
                    ControlStructure(
                        kind="for_loop",
                        line=child.lineno,
                        end_line=getattr(child, "end_lineno", None),
                        label=f"for {ast.unparse(child.target)} in {ast.unparse(child.iter)}",
                    )
                )
                for target_name in _extract_target_names(child.target):
                    if (target_name, scope) not in seen_vars:
                        seen_vars.add((target_name, scope))
                        variables.append(
                            SymbolVariable(name=target_name, line=child.lineno, scope=scope, inferred_type="loop_var")
                        )
                walk_scope(child, scope, loop_depth + 1)
                continue

            if isinstance(child, ast.While):
                controls.append(
                    ControlStructure(
                        kind="while_loop",
                        line=child.lineno,
                        end_line=getattr(child, "end_lineno", None),
                        label=f"while {ast.unparse(child.test)}",
                    )
                )
                walk_scope(child, scope, loop_depth + 1)
                continue

            if isinstance(child, ast.If):
                controls.append(
                    ControlStructure(
                        kind="condition",
                        line=child.lineno,
                        end_line=getattr(child, "end_lineno", None),
                        label=f"if {ast.unparse(child.test)}",
                    )
                )
                walk_scope(child, scope, loop_depth)
                continue

            if isinstance(child, ast.Try):
                controls.append(
                    ControlStructure(
                        kind="try_except",
                        line=child.lineno,
                        end_line=getattr(child, "end_lineno", None),
                        label="try / except block",
                    )
                )
                walk_scope(child, scope, loop_depth)
                continue

            if isinstance(child, ast.Assign):
                inferred = _infer_expr_type(child.value)
                for target in child.targets:
                    for name in _extract_target_names(target):
                        if (name, scope) not in seen_vars:
                            seen_vars.add((name, scope))
                            variables.append(
                                SymbolVariable(name=name, line=child.lineno, scope=scope, inferred_type=inferred)
                            )
            elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                name = child.target.id
                if (name, scope) not in seen_vars:
                    seen_vars.add((name, scope))
                    variables.append(
                        SymbolVariable(
                            name=name,
                            line=child.lineno,
                            scope=scope,
                            inferred_type=ast.unparse(child.annotation),
                        )
                    )

            walk_scope(child, scope, loop_depth)

    walk_scope(tree, "module", 0)
    complexity = _estimate_complexity(max_loop_depth, has_recursion)

    return CodeAnalysisOutput(
        detected_language=detected,
        language_match=lang_match,
        summary=f"Parsed {len(functions)} function(s), {len(variables)} variable(s), and {len(controls)} control structure(s).",
        line_count=line_count,
        functions=functions,
        variables=variables,
        control_structures=controls,
        complexity=complexity,
        syntax_valid=True,
    )


def _calls_self(func_node: ast.AST, func_name: str) -> bool:
    for node in ast.walk(func_node):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == func_name:
            return True
    return False


def _extract_target_names(target: ast.AST) -> List[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        names: List[str] = []
        for elt in target.elts:
            names.extend(_extract_target_names(elt))
        return names
    return []


def _infer_expr_type(node: ast.AST) -> str:
    if isinstance(node, ast.Constant):
        return type(node.value).__name__
    if isinstance(node, ast.List):
        return "list"
    if isinstance(node, ast.Dict):
        return "dict"
    if isinstance(node, ast.Set):
        return "set"
    if isinstance(node, ast.Tuple):
        return "tuple"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return f"result of {node.func.id}()"
    return "dynamic"


def _estimate_complexity(max_loop_depth: int, has_recursion: bool) -> ComplexityEstimate:
    if has_recursion and max_loop_depth >= 1:
        return ComplexityEstimate(
            time="O(n * branching) or higher",
            space="O(n) call stack",
            rationale="Combines recursive calls with iterative loops.",
        )
    if has_recursion:
        return ComplexityEstimate(
            time="O(n) to O(2^n) depending on branching",
            space="O(n) recursion stack",
            rationale="Detected recursive function calls.",
        )
    if max_loop_depth >= 3:
        return ComplexityEstimate(
            time=f"O(n^{max_loop_depth})",
            space="O(1) auxiliary",
            rationale=f"Detected nested loops up to depth {max_loop_depth}.",
        )
    if max_loop_depth == 2:
        return ComplexityEstimate(
            time="O(n^2)",
            space="O(1) auxiliary",
            rationale="Detected doubly nested loop structure.",
        )
    if max_loop_depth == 1:
        return ComplexityEstimate(
            time="O(n)",
            space="O(1) auxiliary",
            rationale="Detected single-level loop iteration.",
        )
    return ComplexityEstimate(
        time="O(1)",
        space="O(1)",
        rationale="Sequential statements with no loops or recursion detected.",
    )


def _parse_c_family_structure(code: str, language: SupportedLanguage, line_count: int) -> CodeAnalysisOutput:
    detected, lang_match = detect_probable_language(code, language)
    lines = code.splitlines()
    functions: List[SymbolFunction] = []
    variables: List[SymbolVariable] = []
    controls: List[ControlStructure] = []
    seen_vars: Set[str] = set()

    brace_balance = 0
    paren_balance = 0
    syntax_error: Optional[str] = None
    current_depth = 0
    max_loop_depth = 0
    loop_depths_at_brace: List[int] = []

    func_patterns = {
        "javascript": re.compile(r"^\s*(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)"),
        "java": re.compile(r"^\s*(?:public|private|protected|static|\s)+[\w<>\[\]]+\s+(\w+)\s*\(([^)]*)\)\s*\{?"),
        "c": re.compile(r"^\s*(?:static\s+|inline\s+)?(?:int|void|float|double|char|long|bool|size_t)\s+(\w+)\s*\(([^)]*)\)\s*\{?"),
        "cpp": re.compile(r"^\s*(?:static\s+|inline\s+)?(?:int|void|float|double|char|long|bool|auto|std::\w+|string|vector<[^>]+>)\s+(\w+)\s*\(([^)]*)\)\s*\{?"),
    }
    var_patterns = {
        "javascript": re.compile(r"^\s*(?:let|const|var)\s+(\w+)\s*="),
        "java": re.compile(r"^\s*(?:final\s+)?(?:int|double|float|String|boolean|char|long|var)\s+(\w+)\s*(?:=|;)"),
        "c": re.compile(r"^\s*(?:const\s+)?(?:int|float|double|char|long|size_t)\s+(\w+)\s*(?:=|;|\[)"),
        "cpp": re.compile(r"^\s*(?:const\s+)?(?:int|float|double|char|long|bool|auto|string|std::string)\s+(\w+)\s*(?:=|;)"),
    }

    f_pat = func_patterns[language]
    v_pat = var_patterns[language]

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("//"):
            continue

        # Simple delimiter tracking outside string literals
        cleaned = re.sub(r'"[^"\\]*(?:\\.[^"\\]*)*"|\'[^\'\\]*(?:\\.[^\'\\]*)*\'', "", stripped)
        brace_balance += cleaned.count("{") - cleaned.count("}")
        paren_balance += cleaned.count("(") - cleaned.count(")")
        if brace_balance < 0 and syntax_error is None:
            syntax_error = f"Line {idx}: Unexpected closing brace '}}'."
        if paren_balance < 0 and syntax_error is None:
            syntax_error = f"Line {idx}: Unexpected closing parenthesis ')'."

        f_match = f_pat.match(stripped)
        if f_match and f_match.group(1) not in ("if", "for", "while", "switch"):
            fname = f_match.group(1)
            params = [p.strip().split()[-1] for p in f_match.group(2).split(",") if p.strip()]
            functions.append(SymbolFunction(name=fname, line=idx, params=params))

        if re.match(r"^\s*for\s*\(", stripped):
            controls.append(ControlStructure(kind="for_loop", line=idx, label=stripped[:60]))
            current_depth += 1
            max_loop_depth = max(max_loop_depth, current_depth)
            loop_depths_at_brace.append(brace_balance)
        elif re.match(r"^\s*while\s*\(", stripped):
            controls.append(ControlStructure(kind="while_loop", line=idx, label=stripped[:60]))
            current_depth += 1
            max_loop_depth = max(max_loop_depth, current_depth)
            loop_depths_at_brace.append(brace_balance)
        elif re.match(r"^\s*(?:else\s+)?if\s*\(", stripped):
            controls.append(ControlStructure(kind="condition", line=idx, label=stripped[:60]))

        while loop_depths_at_brace and brace_balance < loop_depths_at_brace[-1]:
            loop_depths_at_brace.pop()
            current_depth = max(0, current_depth - 1)

        v_match = v_pat.match(stripped)
        if v_match:
            vname = v_match.group(1)
            if vname not in seen_vars:
                seen_vars.add(vname)
                variables.append(SymbolVariable(name=vname, line=idx, scope="local/module", inferred_type=language))

    if syntax_error is None and brace_balance != 0:
        syntax_error = f"Unclosed '{{' brace(s) detected (balance: {brace_balance})."
    elif syntax_error is None and paren_balance != 0:
        syntax_error = f"Unclosed '(' parenthesis detected (balance: {paren_balance})."

    # Check recursion heuristically
    has_recursion = False
    for fn in functions:
        call_matches = len(re.findall(rf"\b{re.escape(fn.name)}\s*\(", code))
        if call_matches >= 2:
            fn.is_recursive = True
            has_recursion = True
            controls.append(ControlStructure(kind="recursion", line=fn.line, label=f"Recursive {fn.name}()"))

    return CodeAnalysisOutput(
        detected_language=detected,
        language_match=lang_match,
        summary=f"Static structural scan found {len(functions)} function(s), {len(variables)} variable(s), and {len(controls)} control block(s).",
        line_count=line_count,
        functions=functions,
        variables=variables,
        control_structures=controls,
        complexity=_estimate_complexity(max_loop_depth, has_recursion),
        syntax_valid=syntax_error is None,
        syntax_error=syntax_error,
    )
