"""Brahma — Creator Intelligence & Revenue OS FastAPI entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db.models import Base
from app.db.session import engine
from app.routers import auth, content, revenue

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Brahma — Creator Intelligence & Revenue OS",
    version="2.0.0",
    description="YouTube-Only (<144h, 50-100 videos) → Jev → Blinded Gemini Validator → Gemini Brief Writer + Brand Revenue Ledger.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.public_origin, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(content.router)
app.include_router(revenue.router)


@app.get("/api/v1/health/live")
def health_live() -> dict:
    return {
        "status": "ok",
        "app": settings.app_name,
        "mode": "real_time_youtube_only",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/v1/health/ready")
def health_ready() -> dict:
    return {
        "status": "ready",
        "youtube_configured": bool(settings.youtube_api_key),
        "jev_configured": bool(settings.typesafe_api_key and settings.typesafe_model_version),
        "gemini_configured": bool(settings.llm_api_key),
        "youtube_fetch_limit_default": settings.youtube_default_fetch_limit,
        "youtube_fetch_limit_max": settings.youtube_max_fetch_limit,
    }
