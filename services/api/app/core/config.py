"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Brahma"
    app_mode: Literal["demo", "production"] = "production"
    public_origin: str = "http://localhost:5173"
    timezone: str = "Asia/Kolkata"
    default_currency: str = "INR"

    database_url: str = "sqlite:///./brahma.db"
    migration_database_url: str = ""
    redis_url: str = "redis://localhost:6379/0"

    # YouTube Data API v3 (sole live discovery source in current build)
    youtube_api_key: str = ""
    youtube_allow_jev_pipeline: bool = True
    youtube_derived_analytics_approved: bool = False
    youtube_default_fetch_limit: int = Field(default=50, ge=10, le=100)
    youtube_max_fetch_limit: int = Field(default=100, ge=10, le=100)

    # Jev Decision Engine (System One endpoint)
    typesafe_api_key: str = ""
    typesafe_api_url: str = "https://opencode.ai/inference/systemone/v1/systemone"
    typesafe_model_version: str = "jev-1.13-free"
    jev_timeout_seconds: int = Field(default=30, ge=5, le=120)

    # Gemini (used in TWO strictly separated contexts: blinded Validator + Brief Writer)
    llm_provider: str = "gemini"
    llm_api_key: str = ""
    llm_writer_model: str = "gemini-3.5-flash-lite"
    llm_validator_model: str = "gemini-3.5-flash-lite"

    # Other connectors (honestly flagged pending/disabled until configured)
    instagram_app_id: str = ""
    instagram_app_secret: str = ""
    x_bearer_token: str = ""
    x_enabled: bool = False
    reddit_commercial_approved: bool = False
    tiktok_commercial_approved: bool = False

    # Email safety default ("draft_only", "resend", or "gmail_smtp")
    email_provider: str = "draft_only"
    email_api_key: str = ""
    email_from_address: str = ""
    smtp_password: str = ""

    # Non-negotiable discovery gates
    freshness_window_hours: int = 144
    max_shortlist_size: int = 100
    max_recommendations: int = 10
    min_validator_score: str = "5.0"
    min_reliability_score: float = 7.0
    min_validator_confidence: float = 0.70


@lru_cache
def get_settings() -> Settings:
    return Settings()
