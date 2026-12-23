"""Honest provider capability matrix (YouTube-only active right now)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from app.core.config import Settings


@dataclass(frozen=True)
class ProviderCapability:
    provider: str
    display_name: str
    state: str
    role: str
    can_search: bool = False
    can_read_public_metrics: bool = False
    can_send_to_model: bool = False
    can_derive_metrics: bool = False
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def build_capability_registry(settings: Settings) -> list[ProviderCapability]:
    yt_on = bool(settings.youtube_api_key)
    return [
        ProviderCapability(
            provider="youtube",
            display_name="YouTube Data API v3",
            state="active" if (yt_on and settings.youtube_allow_jev_pipeline) else ("limited" if yt_on else "not_configured"),
            role="Primary live discovery source (50–100 fresh <144h videos/run)",
            can_search=yt_on,
            can_read_public_metrics=yt_on,
            can_send_to_model=settings.youtube_allow_jev_pipeline,
            can_derive_metrics=settings.youtube_derived_analytics_approved,
            notes="Owner-enabled YouTube → Jev → Gemini pipeline. Raw counts shown unmodified; no derived velocity math.",
        ),
        ProviderCapability(
            provider="instagram",
            display_name="Instagram (Owned & Discovery)",
            state="pending_approval",
            role="Creator insights & watchlist (planned later)",
            notes="Requires Meta Developer App & OAuth approval.",
        ),
        ProviderCapability(
            provider="x",
            display_name="X (Recent Search)",
            state="disabled",
            role="Emerging narratives (disabled)",
            notes="Requires paid official X API recent-search access.",
        ),
        ProviderCapability(
            provider="reddit",
            display_name="Reddit Data API",
            state="pending_approval",
            role="Audience questions & objections",
            notes="Pending commercial API agreement.",
        ),
        ProviderCapability(
            provider="tiktok",
            display_name="TikTok Commercial / Display API",
            state="pending_approval",
            role="Short-form topic signals",
            notes="Research API excluded for commercial products.",
        ),
    ]
