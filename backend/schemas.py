"""Pydantic schemas for requests, agent outputs, execution traces, and API responses."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

SupportedLanguage = Literal["python", "c", "cpp", "java", "javascript"]
RobotState = Literal["idle", "listening", "thinking", "analyzing", "speaking", "success", "error"]


# --- Core Request Schemas ---

class CodeRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50000, description="Source code to process")
    language: SupportedLanguage = Field(default="python", description="Programming language")
    filename: Optional[str] = Field(default=None, max_length=255)
    focus_line: Optional[int] = Field(default=None, ge=1)
    user_question: Optional[str] = Field(default=None, max_length=1000)


class ExecuteRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50000)
    language: SupportedLanguage = Field(default="python")
    max_steps: Optional[int] = Field(default=None, ge=1, le=1000)


class HistoryCreateRequest(BaseModel):
    language: SupportedLanguage
    code: str = Field(..., min_length=1, max_length=50000)
    title: Optional[str] = Field(default=None, max_length=160)
    summary: str = Field(default="", max_length=2000)
    analysis_payload: Optional[Dict[str, Any]] = None


class SettingsUpdateRequest(BaseModel):
    ai_provider: Optional[Literal["gemini", "openai_compatible"]] = None
    model: Optional[str] = Field(default=None, max_length=120)
    auto_save_history: Optional[bool] = None
    execution_speed_ms: Optional[int] = Field(default=None, ge=150, le=3000)
    show_line_numbers: Optional[bool] = None
    reduced_motion: Optional[bool] = None


# --- Static Analysis & Agent Structured Outputs ---

class SymbolFunction(BaseModel):
    name: str
    line: int
    end_line: Optional[int] = None
    params: List[str] = Field(default_factory=list)
    is_recursive: bool = False
    summary: str = ""


class SymbolVariable(BaseModel):
    name: str
    line: int
    scope: str = "module"
    inferred_type: str = "unknown"
    role: str = ""


class ControlStructure(BaseModel):
    kind: Literal["for_loop", "while_loop", "do_while_loop", "condition", "try_except", "recursion"]
    line: int
    end_line: Optional[int] = None
    label: str = ""


class ComplexityEstimate(BaseModel):
    time: str = "O(1)"
    space: str = "O(1)"
    rationale: str = ""


class CodeAnalysisOutput(BaseModel):
    detected_language: str
    language_match: bool = True
    summary: str = ""
    line_count: int = 0
    functions: List[SymbolFunction] = Field(default_factory=list)
    variables: List[SymbolVariable] = Field(default_factory=list)
    control_structures: List[ControlStructure] = Field(default_factory=list)
    complexity: ComplexityEstimate = Field(default_factory=ComplexityEstimate)
    syntax_valid: bool = True
    syntax_error: Optional[str] = None


class LineExplanation(BaseModel):
    line: int
    code: str = ""
    explanation: str
    concept: Optional[str] = None


class ConceptExample(BaseModel):
    title: str
    explanation: str
    example: str = ""


class ExplanationOutput(BaseModel):
    overview: str = ""
    line_explanations: List[LineExplanation] = Field(default_factory=list)
    key_concepts: List[ConceptExample] = Field(default_factory=list)


# --- Execution Trace Schemas ---

class ExecutionStep(BaseModel):
    step: int
    line: int
    event: Literal["line", "call", "return", "exception", "output", "static_note"] = "line"
    function_name: str = "<module>"
    call_stack: List[str] = Field(default_factory=list)
    variables: Dict[str, Any] = Field(default_factory=dict)
    changed_variables: List[str] = Field(default_factory=list)
    loop_iterations: Dict[str, int] = Field(default_factory=dict)
    stdout_snapshot: str = ""
    note: str = ""


class ExecutionOutput(BaseModel):
    supported: bool = False
    mode: Literal["sandboxed_python", "static_only", "blocked", "error"] = "static_only"
    status: str = "ok"
    message: str = ""
    steps: List[ExecutionStep] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    truncated: bool = False
    duration_ms: float = 0.0
    peak_memory_kb: float = 0.0
    unsupported_features: List[str] = Field(default_factory=list)
    narrative_summary: str = ""


# --- Flowchart Schemas ---

class FlowchartOutput(BaseModel):
    mermaid_code: str
    node_line_map: Dict[str, List[int]] = Field(default_factory=dict)
    summary: str = ""
    validated: bool = False


# --- Debugger Schemas ---

class DebugIssue(BaseModel):
    severity: Literal["error", "warning", "logic", "improvement"] = "error"
    line: Optional[int] = None
    title: str
    cause: str
    suggestion: str


class DebugOutput(BaseModel):
    has_issues: bool = False
    summary: str = ""
    issues: List[DebugIssue] = Field(default_factory=list)
    original_code: str
    corrected_code: str
    changes_overview: List[str] = Field(default_factory=list)


# --- Review & Pipeline Response Schemas ---

class ReviewOutput(BaseModel):
    approved: bool = True
    mermaid_valid: bool = True
    checks_passed: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class AgentTraceItem(BaseModel):
    agent: str
    status: Literal["completed", "skipped", "fallback", "error"]
    summary: str


class PipelineResponse(BaseModel):
    request_id: str
    task: str
    language: SupportedLanguage
    robot_state: RobotState = "success"
    robot_message: str = "Analysis complete."
    ai_mode: Literal["live_ai", "deterministic_fallback"] = "live_ai"
    ai_notice: Optional[str] = None
    analysis: Optional[CodeAnalysisOutput] = None
    explanation: Optional[ExplanationOutput] = None
    execution: Optional[ExecutionOutput] = None
    flowchart: Optional[FlowchartOutput] = None
    debug: Optional[DebugOutput] = None
    review: Optional[ReviewOutput] = None
    agent_trace: List[AgentTraceItem] = Field(default_factory=list)


class HistoryEntry(BaseModel):
    id: int
    title: str
    language: SupportedLanguage
    code: str
    summary: str
    analysis_payload: Optional[Dict[str, Any]] = None
    created_at: str


class HealthResponse(BaseModel):
    status: str = "ok"
    ai_provider: str
    model: str
    api_key_configured: bool
    sandbox_available: bool
    supported_execution_languages: List[str]
    sqlite_ready: bool
    quota_note: str
