"""Strict rolling 144-hour UTC freshness & eligibility gate."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

FRESHNESS_HOURS = 144


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class ReferenceEligibility:
    eligible: bool
    reason: str
    expires_at: Optional[datetime] = None


def check_reference_eligibility(
    published_at: Optional[datetime],
    now_utc: datetime,
    *,
    source_available: bool = True,
    permission_valid: bool = True,
    window_hours: int = FRESHNESS_HOURS,
) -> ReferenceEligibility:
    now = ensure_utc(now_utc)
    assert now is not None
    if not source_available:
        return ReferenceEligibility(False, "source_unavailable")
    if not permission_valid:
        return ReferenceEligibility(False, "permission_invalid")
    pub = ensure_utc(published_at)
    if pub is None:
        return ReferenceEligibility(False, "unknown_published_at")
    if pub > now:
        return ReferenceEligibility(False, "future_published_at")
    if pub < now - timedelta(hours=window_hours):
        return ReferenceEligibility(False, "expired_outside_144h")
    return ReferenceEligibility(True, "eligible", expires_at=pub + timedelta(hours=window_hours))
