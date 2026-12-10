"""SQLite history CRUD routes."""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException, Query

from database import create_history_entry, delete_history_entry, list_history_entries
from schemas import HistoryCreateRequest, HistoryEntry

router = APIRouter(prefix="/api", tags=["History"])


@router.post("/history", response_model=HistoryEntry, status_code=201)
async def save_history(request: HistoryCreateRequest) -> HistoryEntry:
    return create_history_entry(
        language=request.language,
        code=request.code,
        summary=request.summary,
        title=request.title,
        analysis_payload=request.analysis_payload,
    )


@router.get("/history", response_model=List[HistoryEntry])
async def get_history(limit: int = Query(default=50, ge=1, le=200)) -> List[HistoryEntry]:
    return list_history_entries(limit=limit)


@router.delete("/history/{entry_id}")
async def remove_history(entry_id: int) -> dict:
    deleted = delete_history_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"History entry {entry_id} not found.")
    return {"deleted": True, "id": entry_id}
