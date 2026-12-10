"""Shared LangGraph state definition for the CodeWalk AI multi-agent workflow."""

from __future__ import annotations

from typing import List, Literal, Optional, TypedDict

from schemas import (
    AgentTraceItem,
    CodeAnalysisOutput,
    DebugOutput,
    ExecutionOutput,
    ExplanationOutput,
    FlowchartOutput,
    ReviewOutput,
    RobotState,
    SupportedLanguage,
)

TaskType = Literal["analyze", "explain", "execute", "flowchart", "debug"]


class CodeWalkState(TypedDict, total=False):
    request_id: str
    task: TaskType
    code: str
    language: SupportedLanguage
    filename: Optional[str]
    focus_line: Optional[int]
    user_question: Optional[str]
    max_steps: Optional[int]

    # Routing flags decided by Orchestrator Agent
    need_analysis: bool
    need_execution: bool
    need_explanation: bool
    need_flowchart: bool
    need_debug: bool

    # AI runtime metadata
    ai_mode: Literal["live_ai", "deterministic_fallback"]
    ai_notice: Optional[str]

    # Structured agent outputs
    analysis: Optional[CodeAnalysisOutput]
    execution: Optional[ExecutionOutput]
    explanation: Optional[ExplanationOutput]
    flowchart: Optional[FlowchartOutput]
    debug: Optional[DebugOutput]
    review: Optional[ReviewOutput]

    # Observability & mascot state
    agent_trace: List[AgentTraceItem]
    robot_state: RobotState
    robot_message: str
