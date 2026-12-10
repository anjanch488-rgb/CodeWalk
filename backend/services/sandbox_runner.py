"""Isolated Python trace runner executed inside a locked-down subprocess.

This file is launched via `python -I sandbox_runner.py` with scrubbed environment
variables and a separate working directory. It must remain self-contained (stdlib only).
"""

from __future__ import annotations

import ast
import io
import json
import sys
import time
import tracemalloc
from contextlib import redirect_stdout
from typing import Any, Dict, List, Set

BLOCKED_MODULES = {
    "os", "sys", "subprocess", "socket", "http", "urllib", "requests", "httpx",
    "ctypes", "importlib", "pathlib", "shutil", "tempfile", "threading",
    "multiprocessing", "concurrent", "asyncio", "signal", "gc", "inspect",
    "builtins", "code", "pty", "fcntl", "resource", "winreg", "msvcrt", "webbrowser",
}

ALLOWED_MODULES = {
    "math", "random", "collections", "itertools", "functools", "statistics",
    "string", "re", "json", "datetime", "heapq", "bisect", "dataclasses", "typing",
    "decimal", "fractions", "copy", "operator",
}

BLOCKED_CALLS = {
    "open", "eval", "exec", "compile", "__import__", "input", "breakpoint",
    "exit", "quit", "globals", "locals", "vars", "dir", "getattr", "setattr", "delattr",
}

BLOCKED_ATTRS = {
    "__class__", "__bases__", "__subclasses__", "__mro__", "__globals__",
    "__builtins__", "__code__", "__closure__", "__dict__", "__import__",
}


def _validate_ast(tree: ast.AST) -> List[str]:
    issues: List[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in BLOCKED_MODULES or root_mod not in ALLOWED_MODULES:
                    issues.append(f"Line {node.lineno}: Import '{alias.name}' is blocked in sandbox.")
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if mod in BLOCKED_MODULES or mod not in ALLOWED_MODULES:
                issues.append(f"Line {node.lineno}: Import from '{node.module}' is blocked in sandbox.")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in BLOCKED_CALLS:
                issues.append(f"Line {node.lineno}: Call '{node.func.id}()' is blocked in sandbox.")
        elif isinstance(node, ast.Attribute):
            if node.attr in BLOCKED_ATTRS or node.attr.startswith("__"):
                issues.append(f"Line {node.lineno}: Attribute '{node.attr}' is blocked in sandbox.")
    return issues


def _collect_loop_lines(tree: ast.AST) -> Set[int]:
    loop_lines: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.While)):
            loop_lines.add(node.lineno)
    return loop_lines


def _safe_repr(value: Any, depth: int = 0) -> Any:
    if depth > 2:
        return repr(value)[:80]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value if len(value) <= 120 else value[:117] + "..."
    if isinstance(value, list):
        items = [_safe_repr(v, depth + 1) for v in value[:20]]
        if len(value) > 20:
            items.append(f"...(+{len(value) - 20})")
        return items
    if isinstance(value, tuple):
        return [_safe_repr(v, depth + 1) for v in value[:15]]
    if isinstance(value, set):
        return sorted([str(_safe_repr(v, depth + 1)) for v in list(value)[:15]])
    if isinstance(value, dict):
        out: Dict[str, Any] = {}
        for idx, (k, v) in enumerate(value.items()):
            if idx >= 15:
                out["..."] = f"+{len(value) - 15} keys"
                break
            out[str(k)[:40]] = _safe_repr(v, depth + 1)
        return out
    return repr(value)[:100]


def _safe_import(name: str, globals_dict: Any = None, locals_dict: Any = None, fromlist: Any = (), level: int = 0) -> Any:
    root_mod = name.split(".")[0]
    if root_mod not in ALLOWED_MODULES:
        raise ImportError(f"Module '{name}' is not allowed in the sandbox.")
    return __import__(name, globals_dict, locals_dict, fromlist, level)


def _build_safe_builtins() -> Dict[str, Any]:
    allowed_names = [
        "abs", "all", "any", "ascii", "bin", "bool", "bytearray", "bytes",
        "callable", "chr", "complex", "dict", "divmod", "enumerate", "filter",
        "float", "format", "frozenset", "hash", "hex", "int", "isinstance",
        "issubclass", "iter", "len", "list", "map", "max", "min", "next",
        "oct", "ord", "pow", "print", "range", "repr", "reversed", "round",
        "set", "slice", "sorted", "str", "sum", "tuple", "type", "zip",
        "Exception", "ValueError", "TypeError", "IndexError", "KeyError",
        "ZeroDivisionError", "RuntimeError", "StopIteration", "AssertionError",
    ]
    safe: Dict[str, Any] = {}
    import builtins
    for name in allowed_names:
        safe[name] = getattr(builtins, name)
    safe["__import__"] = _safe_import
    return safe


def run_sandboxed(payload: Dict[str, Any]) -> Dict[str, Any]:
    code: str = payload["code"]
    max_steps: int = int(payload.get("max_steps", 500))
    max_output_bytes: int = int(payload.get("max_output_bytes", 16384))
    max_memory_bytes: int = int(payload.get("max_memory_mb", 64)) * 1024 * 1024

    try:
        tree = ast.parse(code, filename="<user_code>", mode="exec")
    except SyntaxError as exc:
        return {
            "status": "syntax_error",
            "message": f"SyntaxError on line {exc.lineno}: {exc.msg}",
            "steps": [],
            "stdout": "",
            "stderr": f"SyntaxError: {exc.msg} (line {exc.lineno})",
            "truncated": False,
            "duration_ms": 0.0,
            "peak_memory_kb": 0.0,
            "unsupported_features": [],
        }

    blocked_issues = _validate_ast(tree)
    if blocked_issues:
        return {
            "status": "blocked",
            "message": "Blocked potentially unsafe operation in sandbox: " + blocked_issues[0],
            "steps": [],
            "stdout": "",
            "stderr": "\n".join(blocked_issues),
            "truncated": False,
            "duration_ms": 0.0,
            "peak_memory_kb": 0.0,
            "unsupported_features": blocked_issues,
        }

    loop_lines = _collect_loop_lines(tree)
    compiled = compile(tree, "<user_code>", "exec")

    stdout_buf = io.StringIO()
    steps: List[Dict[str, Any]] = []
    call_stack: List[str] = ["<module>"]
    loop_counts: Dict[str, int] = {}
    prev_vars: Dict[str, Any] = {}
    truncated = False
    runtime_error: str | None = None
    last_stdout_len = 0

    tracemalloc.start()
    start_time = time.perf_counter()

    def tracer(frame: Any, event: str, arg: Any) -> Any:
        nonlocal truncated, last_stdout_len
        if frame.f_code.co_filename != "<user_code>":
            return None

        if len(steps) >= max_steps:
            truncated = True
            raise RuntimeError(f"Execution step limit ({max_steps}) reached.")

        current_mem, _ = tracemalloc.get_traced_memory()
        if current_mem > max_memory_bytes:
            truncated = True
            raise MemoryError("Sandbox memory limit exceeded.")

        if len(stdout_buf.getvalue().encode("utf-8", errors="replace")) > max_output_bytes:
            truncated = True
            raise RuntimeError("Sandbox output limit exceeded.")

        func_name = frame.f_code.co_name
        lineno = frame.f_lineno

        if event == "call":
            if func_name != "<module>":
                call_stack.append(func_name)
        elif event == "return":
            pass

        if event in ("line", "call", "return", "exception"):
            snapshot: Dict[str, Any] = {}
            for k, v in frame.f_locals.items():
                if k.startswith("__") or callable(v) and getattr(v, "__module__", "") == "builtins":
                    continue
                if isinstance(v, type(sys)):
                    continue
                snapshot[k] = _safe_repr(v)

            changed = [
                k for k, v in snapshot.items()
                if k not in prev_vars or prev_vars[k] != v
            ]
            prev_vars.clear()
            prev_vars.update(snapshot)

            if event == "line" and lineno in loop_lines:
                key = f"line_{lineno}"
                loop_counts[key] = loop_counts.get(key, 0) + 1

            current_stdout = stdout_buf.getvalue()
            note = ""
            if len(current_stdout) > last_stdout_len:
                new_out = current_stdout[last_stdout_len:].strip()
                last_stdout_len = len(current_stdout)
                if new_out:
                    note = f"Printed: {new_out[:80]}"

            if event == "exception" and isinstance(arg, tuple) and len(arg) >= 2:
                note = f"{arg[0].__name__}: {arg[1]}"
            elif event == "return" and func_name != "<module>":
                note = f"Returning {_safe_repr(arg)}"

            steps.append(
                {
                    "step": len(steps) + 1,
                    "line": lineno,
                    "event": event,
                    "function_name": func_name,
                    "call_stack": list(call_stack),
                    "variables": snapshot,
                    "changed_variables": changed,
                    "loop_iterations": dict(loop_counts),
                    "stdout_snapshot": current_stdout[:max_output_bytes],
                    "note": note,
                }
            )

        if event == "return" and func_name != "<module>" and len(call_stack) > 1:
            call_stack.pop()

        return tracer

    exec_globals: Dict[str, Any] = {"__builtins__": _build_safe_builtins(), "__name__": "__main__"}

    try:
        with redirect_stdout(stdout_buf):
            sys.settrace(tracer)
            try:
                exec(compiled, exec_globals, exec_globals)
            finally:
                sys.settrace(None)
    except Exception as exc:
        runtime_error = f"{exc.__class__.__name__}: {exc}"

    duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    status = "ok"
    message = f"Captured {len(steps)} execution step(s) in {duration_ms} ms."
    if truncated:
        status = "truncated"
        message = f"Execution stopped at safety limit ({len(steps)} steps)."
    elif runtime_error:
        status = "runtime_error"
        message = runtime_error

    return {
        "status": status,
        "message": message,
        "steps": steps,
        "stdout": stdout_buf.getvalue()[:max_output_bytes],
        "stderr": runtime_error or "",
        "truncated": truncated,
        "duration_ms": duration_ms,
        "peak_memory_kb": round(peak_mem / 1024, 2),
        "unsupported_features": [],
    }


if __name__ == "__main__":
    raw = sys.stdin.read()
    data = json.loads(raw)
    result = run_sandboxed(data)
    sys.stdout.write(json.dumps(result))
