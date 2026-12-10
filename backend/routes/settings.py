"""Settings and AI provider status routes (never exposes secrets)."""

from __future__ import annotations

from typing import Any, Dict

import re

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from config import get_settings, save_env_value
from database import get_preferences, update_preferences
from schemas import SettingsUpdateRequest
from services.ai_provider import _COOLDOWN_UNTIL, AIProviderError, get_active_provider

router = APIRouter(prefix="/api", tags=["Settings"])

RECOMMENDED_MODELS = {
    "gemini": [
        "gemini-2.5-flash",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
    ],
    "openai_compatible": [
        "gpt-4o-mini",
        "gpt-4.1-mini",
    ],
}


@router.get("/settings")
async def read_settings() -> Dict[str, Any]:
    cfg = get_settings()
    prefs = get_preferences()
    active_provider = str(prefs.get("ai_provider") or cfg.ai_provider)
    return {
        "preferences": prefs,
        "provider_status": {
            "gemini_configured": cfg.is_provider_configured("gemini"),
            "openai_compatible_configured": cfg.is_provider_configured("openai_compatible"),
            "active_provider": active_provider,
            "active_provider_configured": cfg.is_provider_configured(active_provider),
            "gemini_key_hint": _key_hint(cfg.gemini_api_key),
            "openai_key_hint": _key_hint(cfg.openai_api_key),
            "quota_note": "Free-tier Gemini keys are subject to Google AI Studio rate and daily quota limits.",
        },
        "available_models": RECOMMENDED_MODELS,
    }


@router.post("/settings")
async def save_settings(payload: SettingsUpdateRequest) -> Dict[str, Any]:
    updates = payload.model_dump(exclude_none=True)
    updated = update_preferences(updates)
    return {"saved": True, "preferences": updated}


def _key_hint(key: str) -> str:
    key = (key or "").strip()
    return f"ends with ...{key[-4:]}" if len(key) >= 8 else ""


class ApiKeyRequest(BaseModel):
    provider: str = Field(default="gemini", pattern="^(gemini|openai_compatible)$")
    api_key: str = Field(default="", max_length=400)


@router.post("/settings/api-key")
async def save_api_key(payload: ApiKeyRequest, request: Request) -> Dict[str, Any]:
    """Store an API key in backend/.env so users never have to edit the file by hand.

    Only accepted from the local machine. The key is never returned by any endpoint.
    """
    client = request.client.host if request.client else ""
    if client not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="API keys can only be saved from the machine running the backend.")
    key = payload.api_key.strip().strip('"').strip("'")
    if key and not re.fullmatch(r"[A-Za-z0-9_\-\.]{8,400}", key):
        raise HTTPException(status_code=400, detail="That does not look like an API key (use only letters, numbers, - _ .). Copy it again without spaces.")
    env_name = "GEMINI_API_KEY" if payload.provider == "gemini" else "OPENAI_API_KEY"
    save_env_value(env_name, key)
    _COOLDOWN_UNTIL.clear()
    cfg = get_settings()
    return {"saved": True, "provider": payload.provider, "configured": cfg.is_provider_configured(payload.provider),
            "hint": _key_hint(key)}


class _Ping(BaseModel):
    ok: bool = True


@router.post("/settings/test-connection")
async def test_ai_connection() -> Dict[str, Any]:
    """Run a REAL tiny generation (not just a key check) so quota/model/format problems show up."""
    _COOLDOWN_UNTIL.clear()
    provider = get_active_provider()
    ok, message = await provider.check_connection()
    if ok:
        try:
            await provider.generate_structured(
                system_prompt="Reply with the JSON object {\"ok\": true}.",
                user_prompt="ping",
                schema=_Ping,
            )
            message = f"{message} A test request worked. You are ready to go!"
        except AIProviderError as exc:
            ok, message = False, f"Key is valid but a real request failed: {exc}"
    return {
        "connected": ok,
        "provider": provider.name,
        "model": getattr(provider, "model", ""),
        "message": message,
    }
