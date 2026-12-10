"""Execution trace route using the isolated sandbox workflow."""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from schemas import ExecuteRequest, PipelineResponse
from workflows.codewalk_graph import run_codewalk_workflow

router = APIRouter(prefix="/api", tags=["Execution"])


@router.post("/execute", response_model=PipelineResponse)
async def execute_code(request: ExecuteRequest) -> PipelineResponse:
    req_id = uuid.uuid4().hex[:12]
    result = await run_codewalk_workflow(
        {
            "request_id": req_id,
            "task": "execute",
            "code": request.code,
            "language": request.language,
            "max_steps": request.max_steps,
            "agent_trace": [],
        }
    )
    return PipelineResponse(
        request_id=req_id,
        task="execute",
        language=request.language,
        robot_state=result.get("robot_state", "success"),
        robot_message=result.get("robot_message", "Execution trace ready."),
        ai_mode=result.get("ai_mode", "deterministic_fallback"),
        ai_notice=result.get("ai_notice"),
        analysis=result.get("analysis"),
        execution=result.get("execution"),
        review=result.get("review"),
        agent_trace=result.get("agent_trace", []),
    )
