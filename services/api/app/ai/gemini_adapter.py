"""Gemini API adapter running TWO strictly separated contexts:

1. `validate_candidate_blind()` — independent 6-dimension Validator (NEVER sees Jev's score/rationale).
2. `generate_structured_brief()` — original Brief Writer for winning validated topics only.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx


def _extract_json(raw: str) -> dict[str, Any]:
    match = re.search(r"\{[\s\S]*\}", raw.strip())
    if not match:
        raise ValueError("No JSON object in Gemini response")
    return json.loads(match.group(0))


def _call_gemini(*, api_key: str, model: str, system_prompt: str, user_prompt: str, timeout: int = 30) -> dict[str, Any]:
    if not api_key:
        return {"ok": False, "error": "Missing LLM_API_KEY"}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.15},
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, params={"key": api_key}, json=body)
    except httpx.HTTPError as exc:
        return {"ok": False, "error": str(exc)}
    if resp.status_code != 200:
        return {"ok": False, "status_code": resp.status_code, "error": resp.text[:260]}
    try:
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        return {"ok": False, "error": "Unexpected Gemini response shape"}
    return {"ok": True, "model": model, "text": text}


def validate_candidate_blind(
    *,
    api_key: str,
    model: str = "gemini-3.5-flash-lite",
    title: str,
    excerpt: str,
    channel: str,
    age_hours: int,
    raw_views: int | None,
    positioning: str,
    exclusions: list[str],
) -> dict[str, Any]:
    """Blinded independent 6-dim validator (explicitly NEVER receives Jev's score/rationale)."""
    sys_msg = (
        "You are an independent, skeptical factual validator for a creator intelligence OS. "
        "Judge strictly from the provided metadata. Never promise virality or invent missing facts. "
        "Return ONLY valid JSON."
    )
    user_msg = f"""Independently score this fresh YouTube reference for a creator.
Creator positioning: {positioning}
Creator exclusions: {", ".join(exclusions) if exclusions else "none"}

Candidate metadata:
- Title: {title}
- Channel: {channel}
- Age: {age_hours} hours old
- Public views (raw unmodified): {raw_views if raw_views is not None else "unavailable"}
- Description excerpt: {excerpt or "none"}

Return ONLY valid JSON:
{{
  "dimensions": {{
    "factual_reliability": <0-10>,
    "persona_audience_fit": <0-10>,
    "current_relevance_momentum": <0-10>,
    "originality_local_opportunity": <0-10>,
    "story_hook_potential": <0-10>,
    "practicality_to_produce": <0-10>
  }},
  "confidence": <0.0-1.0>,
  "hard_gates_passed": <true|false>,
  "hard_gate_reasons": [<strings if failed>],
  "limitations": [<1-2 concise facts to double-check before recording>]
}}"""

    res = _call_gemini(api_key=api_key, model=model, system_prompt=sys_msg, user_prompt=user_msg)
    if not res.get("ok"):
        return res
    try:
        parsed = _extract_json(res["text"])
        dims = parsed["dimensions"]
        req = (
            "factual_reliability",
            "persona_audience_fit",
            "current_relevance_momentum",
            "originality_local_opportunity",
            "story_hook_potential",
            "practicality_to_produce",
        )
        clean_dims = {k: round(float(dims[k]), 2) for k in req}
        conf = round(float(parsed["confidence"]), 3)
    except Exception as exc:
        return {"ok": False, "error": f"Validator JSON parse error: {exc}"}
    return {
        "ok": True,
        "model": res["model"],
        "dimensions": clean_dims,
        "confidence": conf,
        "hard_gates_passed": bool(parsed.get("hard_gates_passed", True)),
        "hard_gate_reasons": [str(x) for x in parsed.get("hard_gate_reasons", [])],
        "limitations": [str(x) for x in parsed.get("limitations", [])][:3],
    }


def generate_structured_brief(
    *,
    api_key: str,
    model: str = "gemini-3.5-flash-lite",
    title: str,
    excerpt: str,
    channel: str,
    positioning: str,
    spoken_language: str = "en-IN",
    written_style: str = "English",
    script: str = "Latin",
) -> dict[str, Any]:
    """Brief writer context: generates an original creator-specific video brief."""
    sys_msg = (
        "You are an original creator brief writer. Adapt concepts into the creator's exact voice "
        "and script. Never copy titles verbatim, invent metrics, or promise virality. Return ONLY valid JSON."
    )
    user_msg = f"""Write a concise original video brief inspired by this verified fresh reference.
Creator positioning: {positioning}
Spoken language: {spoken_language}
Written style: {written_style} ({script} script)
Reference: {title} (by {channel})
Excerpt: {excerpt or "none"}

Return ONLY valid JSON:
{{
  "original_title": "<fresh creator title>",
  "angle": "<1 sentence unique angle>",
  "hook_options": ["<hook 1 max 18 words>", "<hook 2 max 18 words>"],
  "outline_beats": [
    "0-5s: <hook beat>",
    "5-20s: <setup/problem>",
    "20-45s: <core insight>",
    "45-65s: <payoff>"
  ],
  "broll_ideas": ["<visual 1>", "<visual 2>", "<visual 3>"],
  "cta": "<honest 1-sentence CTA>",
  "claims_to_verify": ["<claim to verify before recording>"]
}}"""

    res = _call_gemini(api_key=api_key, model=model, system_prompt=sys_msg, user_prompt=user_msg)
    if not res.get("ok"):
        return res
    try:
        p = _extract_json(res["text"])
    except Exception as exc:
        return {"ok": False, "error": f"Brief JSON parse error: {exc}"}
    return {
        "ok": True,
        "model": res["model"],
        "brief": {
            "original_title": str(p.get("original_title", title)),
            "angle": str(p.get("angle", "")),
            "hook_options": [str(h) for h in p.get("hook_options", [])][:3],
            "outline_beats": [str(b) for b in p.get("outline_beats", [])][:5],
            "broll_ideas": [str(v) for v in p.get("broll_ideas", [])][:4],
            "cta": str(p.get("cta", "")),
            "claims_to_verify": [str(c) for c in p.get("claims_to_verify", [])][:3],
        },
    }


def infer_persona_from_channel_metadata(
    *,
    api_key: str,
    model: str = "gemini-3.5-flash-lite",
    channel_title: str,
    channel_description: str,
    country: str,
    recent_titles: list[str],
) -> dict[str, Any]:
    """Infer an editable OBSERVED persona from public YouTube titles & description.

    Honestly labeled `observed_public_metadata` — never claims private retention/CTR/revenue.
    """
    sys_msg = (
        "You analyze a creator's PUBLIC YouTube channel metadata to infer an editable draft persona. "
        "Never pretend you watched the videos or saw private retention/CTR/revenue analytics. "
        "Return ONLY valid JSON."
    )
    titles_block = "\n".join(f"- {t}" for t in recent_titles[:20])
    user_msg = f"""Analyze this public YouTube channel:
Channel title: {channel_title}
Country: {country or "unknown"}
Description: {channel_description or "none"}
Recent public video titles:
{titles_block}

Return ONLY valid JSON with these exact keys:
{{
  "observed_positioning": "<1 concise sentence describing what this channel covers today>",
  "pillars": ["<pillar 1>", "<pillar 2>", "<pillar 3>"],
  "audience_guess": "<1 concise sentence on likely target audience>",
  "language_guess": "<BCP-47 or short code like en-IN, en-US, hi-IN, te-IN>",
  "search_seed": "<2-3 word main search topic for fresh discovery>",
  "tone_summary": "<2-4 word tone summary>",
  "uncertainties": ["<1 concise note on what public metadata cannot reveal>"]
}}"""

    res = _call_gemini(api_key=api_key, model=model, system_prompt=sys_msg, user_prompt=user_msg)
    if not res.get("ok"):
        return res
    try:
        p = _extract_json(res["text"])
    except Exception as exc:
        return {"ok": False, "error": f"Persona inference JSON error: {exc}"}
    return {
        "ok": True,
        "provenance": "observed_public_metadata",
        "inferred": {
            "observed_positioning": str(p.get("observed_positioning", "")),
            "pillars": [str(x) for x in p.get("pillars", [])][:5],
            "audience_guess": str(p.get("audience_guess", "")),
            "language_guess": str(p.get("language_guess", "en-IN")),
            "search_seed": str(p.get("search_seed", "")),
            "tone_summary": str(p.get("tone_summary", "")),
            "uncertainties": [str(u) for u in p.get("uncertainties", [])][:3],
        },
    }
