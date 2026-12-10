"""FastAPI application entrypoint for CodeWalk AI."""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import get_settings
from database import check_db_ready, get_preferences, init_db
from routes.analyzer import router as analyzer_router
from routes.debugger import router as debugger_router
from routes.execution import router as execution_router
from routes.history import router as history_router
from routes.settings import router as settings_router
from schemas import HealthResponse
from services.execution import RUNNER_PATH


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


settings = get_settings()

app = FastAPI(
    title="CodeWalk AI API",
    description="Visual step-by-step AI coding tutor powered by FastAPI, LangGraph, and isolated Python sandboxing.",
    version="1.0.0",
    lifespan=lifespan,
)

@app.middleware("http")
async def catch_unhandled_errors(request: Request, call_next):
    """Turn unexpected errors into JSON *inside* the CORS layer.

    A plain `@app.exception_handler(Exception)` runs outside CORSMiddleware, so the browser
    drops the response (no CORS headers) and the UI misreports a server bug as
    "Cannot reach backend". Registering this first makes CORS the outer layer.
    """
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("codewalk").exception("Unhandled error on %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {exc.__class__.__name__}: {str(exc)[:200]}"},
        )


# Local dev tool with no cookies/credentials: allow any localhost/127.0.0.1 port (Live Server,
# Vite, etc.) plus file:// pages (Origin: null) so the UI can always reach the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["null"],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=HealthResponse, tags=["Health"])
async def health_check() -> HealthResponse:
    cfg = get_settings()
    prefs = get_preferences()
    provider = str(prefs.get("ai_provider") or cfg.ai_provider)
    model = str(prefs.get("model") or cfg.active_model_for(provider))
    return HealthResponse(
        status="ok",
        ai_provider=provider,
        model=model,
        api_key_configured=cfg.is_provider_configured(provider),
        sandbox_available=RUNNER_PATH.exists(),
        supported_execution_languages=["python"],
        sqlite_ready=check_db_ready(),
        quota_note="Free-tier Gemini usage is governed by Google AI Studio rate and daily quota limits.",
    )


app.include_router(analyzer_router)
app.include_router(execution_router)
app.include_router(debugger_router)
app.include_router(history_router)
app.include_router(settings_router)

FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=settings.host, port=settings.port, reload=True)
