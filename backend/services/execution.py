"""Controlled execution service that delegates Python tracing to an isolated subprocess."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List

from config import get_settings
from schemas import ExecutionOutput, ExecutionStep, SupportedLanguage

RUNNER_PATH = Path(__file__).resolve().parent / "sandbox_runner.py"


def execute_in_sandbox(
    code: str,
    language: SupportedLanguage,
    max_steps: int | None = None,
) -> ExecutionOutput:
    """Execute supported code inside an isolated subprocess or return an honest static-only notice."""
    if language != "python":
        return ExecutionOutput(
            supported=False,
            mode="static_only",
            status="unsupported_language",
            message=(
                f"Isolated runtime execution is currently available for Python only. "
                f"{language.upper()} is analyzed statically without executing arbitrary binaries on the host."
            ),
            steps=[],
            unsupported_features=[
                f"{language.upper()} compiler/runtime sandbox is not enabled; showing static structure, flowchart, and AI explanation."
            ],
        )

    settings = get_settings()
    resolved_max_steps = max_steps or settings.execution_max_steps
    payload = {
        "code": code,
        "max_steps": resolved_max_steps,
        "max_output_bytes": settings.execution_max_output_bytes,
        "max_memory_mb": settings.execution_max_memory_mb,
    }

    try:
        with tempfile.TemporaryDirectory(prefix="codewalk_sbx_") as tmpdir:
            proc = subprocess.run(
                [sys.executable, "-I", str(RUNNER_PATH)],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                cwd=tmpdir,
                env={},
                timeout=settings.execution_timeout_seconds,
            )
    except subprocess.TimeoutExpired:
        return ExecutionOutput(
            supported=True,
            mode="sandboxed_python",
            status="timeout",
            message=f"Execution timed out after {settings.execution_timeout_seconds}s safety limit.",
            stderr=f"TimeoutError: Exceeded {settings.execution_timeout_seconds}s wall-clock limit.",
            truncated=True,
        )
    except OSError as exc:
        return ExecutionOutput(
            supported=False,
            mode="error",
            status="sandbox_unavailable",
            message=f"Isolated Python sandbox could not start: {exc}",
        )

    if not proc.stdout.strip():
        return ExecutionOutput(
            supported=True,
            mode="error",
            status="runner_failed",
            message="Sandbox runner produced no output.",
            stderr=proc.stderr[:1000],
        )

    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return ExecutionOutput(
            supported=True,
            mode="error",
            status="invalid_trace",
            message="Failed to parse trace output from sandbox.",
            stderr=proc.stderr[:1000],
        )

    raw_steps: List[dict] = raw.get("steps", [])
    steps = [ExecutionStep.model_validate(item) for item in raw_steps]
    mode = "blocked" if raw.get("status") == "blocked" else "sandboxed_python"

    return ExecutionOutput(
        supported=True,
        mode=mode,  # type: ignore[arg-type]
        status=raw.get("status", "ok"),
        message=raw.get("message", ""),
        steps=steps,
        stdout=raw.get("stdout", ""),
        stderr=raw.get("stderr", ""),
        truncated=bool(raw.get("truncated", False)),
        duration_ms=float(raw.get("duration_ms", 0.0)),
        peak_memory_kb=float(raw.get("peak_memory_kb", 0.0)),
        unsupported_features=raw.get("unsupported_features", []),
    )
