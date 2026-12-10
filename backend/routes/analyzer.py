"""Routes for full analysis, line-by-line explanation, and flowchart generation."""

from __future__ import annotations

import uuid
from typing import Dict

from fastapi import APIRouter

from schemas import CodeRequest, PipelineResponse
from workflows.codewalk_graph import run_codewalk_workflow

router = APIRouter(prefix="/api", tags=["Analyzer"])


def _build_response(result: Dict, task: str, request: CodeRequest, request_id: str) -> PipelineResponse:
    return PipelineResponse(
        request_id=request_id,
        task=task,
        language=request.language,
        robot_state=result.get("robot_state", "success"),
        robot_message=result.get("robot_message", "Completed."),
        ai_mode=result.get("ai_mode", "deterministic_fallback"),
        ai_notice=result.get("ai_notice"),
        analysis=result.get("analysis"),
        explanation=result.get("explanation"),
        execution=result.get("execution"),
        flowchart=result.get("flowchart"),
        debug=result.get("debug"),
        review=result.get("review"),
        agent_trace=result.get("agent_trace", []),
    )


@router.post("/analyze", response_model=PipelineResponse)
async def analyze_code(request: CodeRequest) -> PipelineResponse:
    req_id = uuid.uuid4().hex[:12]
    result = await run_codewalk_workflow(
        {
            "request_id": req_id,
            "task": "analyze",
            "code": request.code,
            "language": request.language,
            "filename": request.filename,
            "focus_line": request.focus_line,
            "user_question": request.user_question,
            "agent_trace": [],
        }
    )
    return _build_response(result, "analyze", request, req_id)


@router.post("/explain", response_model=PipelineResponse)
async def explain_code(request: CodeRequest) -> PipelineResponse:
    req_id = uuid.uuid4().hex[:12]
    result = await run_codewalk_workflow(
        {
            "request_id": req_id,
            "task": "explain",
            "code": request.code,
            "language": request.language,
            "filename": request.filename,
            "focus_line": request.focus_line,
            "user_question": request.user_question,
            "agent_trace": [],
        }
    )
    return _build_response(result, "explain", request, req_id)


@router.post("/flowchart", response_model=PipelineResponse)
async def generate_flowchart(request: CodeRequest) -> PipelineResponse:
    req_id = uuid.uuid4().hex[:12]
    result = await run_codewalk_workflow(
        {
            "request_id": req_id,
            "task": "flowchart",
            "code": request.code,
            "language": request.language,
            "filename": request.filename,
            "agent_trace": [],
        }
    )
    return _build_response(result, "flowchart", request, req_id)
