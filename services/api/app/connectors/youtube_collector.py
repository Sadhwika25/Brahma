"""YouTube Data API v3 sole live collector (50-100 fresh <144h unique videos/run).

Uses `search.list` (`publishedAfter = now_utc - 144h`, up to 50/call) and batches
`videos.list` (50 IDs per 1-quota-unit call) for unmodified public counts & metadata.
Strict 144h check and exact deduplication enforced at collection time.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.domains.intelligence.freshness import check_reference_eligibility
from app.domains.intelligence.query_planner import PlannedQuery


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def collect_youtube_fresh_videos(
    *,
    api_key: str,
    query_plan: list[PlannedQuery],
    target_limit: int = 50,
    hours: int = 144,
    exclusions: list[str] | None = None,
    timeout: int = 25,
) -> dict[str, Any]:
    """Collect up to `target_limit` (max 100) unique fresh YouTube videos (<144h)."""
    if not api_key:
        return {"state": "not_configured", "items": [], "errors": ["Missing YOUTUBE_API_KEY"], "quota_search_calls": 0}

    cap = max(10, min(100, target_limit))
    now = datetime.now(timezone.utc)
    published_after = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    excl_lower = [e.strip().lower() for e in (exclusions or []) if e.strip()]

    seen_ids: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    search_calls = 0

    try:
        with httpx.Client(timeout=timeout) as client:
            for pq in query_plan:
                if len(seen_ids) >= cap:
                    break
                remaining = cap - len(seen_ids)
                per_call = min(50, max(pq.max_results, min(remaining, 25)))
                search_calls += 1
                resp = client.get(
                    "https://www.googleapis.com/youtube/v3/search",
                    params={
                        "part": "snippet",
                        "type": "video",
                        "order": "date",
                        "q": pq.query,
                        "publishedAfter": published_after,
                        "maxResults": per_call,
                        "relevanceLanguage": "en",
                        "key": api_key,
                    },
                )
                if resp.status_code != 200:
                    errors.append(f"search.list ({pq.query[:30]}) HTTP {resp.status_code}")
                    continue
                for hit in resp.json().get("items", []):
                    vid = (hit.get("id") or {}).get("videoId")
                    if not vid or vid in seen_ids:
                        continue
                    snip = hit.get("snippet") or {}
                    title = snip.get("title", "")
                    if any(ex in title.lower() for ex in excl_lower):
                        continue
                    seen_ids[vid] = {"lane": pq.lane, "matched_query": pq.query}

            # Batch videos.list calls (50 IDs per 1 quota unit)
            all_ids = list(seen_ids.keys())[:cap]
            videos_map: dict[str, dict[str, Any]] = {}
            for i in range(0, len(all_ids), 50):
                batch = all_ids[i : i + 50]
                v_resp = client.get(
                    "https://www.googleapis.com/youtube/v3/videos",
                    params={
                        "part": "snippet,statistics",
                        "id": ",".join(batch),
                        "key": api_key,
                    },
                )
                if v_resp.status_code == 200:
                    for v in v_resp.json().get("items", []):
                        videos_map[v["id"]] = v
                else:
                    errors.append(f"videos.list batch HTTP {v_resp.status_code}")
    except httpx.HTTPError as exc:
        return {"state": "error", "items": [], "errors": [str(exc)], "quota_search_calls": search_calls}

    items: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for vid in all_ids:
        v = videos_map.get(vid)
        if not v:
            continue
        snip = v.get("snippet") or {}
        stats = v.get("statistics") or {}
        title = (snip.get("title") or "").strip()
        norm_title = " ".join(title.lower().split())
        if not norm_title or norm_title in seen_titles:
            continue
        pub_dt = _parse_iso(snip.get("publishedAt"))
        elig = check_reference_eligibility(pub_dt, now, window_hours=hours)
        if not elig.eligible:
            continue
        seen_titles.add(norm_title)
        age_hours = max(1, int((now - pub_dt).total_seconds() // 3600))  # type: ignore[operator]
        items.append({
            "provider": "youtube",
            "native_id": vid,
            "canonical_url": f"https://www.youtube.com/watch?v={vid}",
            "author": snip.get("channelTitle", ""),
            "title": title,
            "excerpt": (snip.get("description") or "")[:360],
            "thumbnail_url": ((snip.get("thumbnails") or {}).get("medium") or {}).get("url", ""),
            "published_at": pub_dt.isoformat() if pub_dt else None,
            "observed_at": now.isoformat(),
            "age_hours": age_hours,
            "lane": seen_ids[vid]["lane"],
            "matched_query": seen_ids[vid]["matched_query"],
            "raw_metrics": {
                "view_count": int(stats["viewCount"]) if "viewCount" in stats else None,
                "like_count": int(stats["likeCount"]) if "likeCount" in stats else None,
                "comment_count": int(stats["commentCount"]) if "commentCount" in stats else None,
            },
        })

    return {
        "state": "active" if items else ("error" if errors else "empty"),
        "items": items,
        "collected_count": len(items),
        "quota_search_calls": search_calls,
        "errors": errors,
    }
