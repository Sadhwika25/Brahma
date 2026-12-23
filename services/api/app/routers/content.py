"""Content Intelligence router: YouTube (50-100 fresh <144h) → Jev → Blinded Gemini Validator → Gemini Brief."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.gemini_adapter import (
    generate_structured_brief,
    infer_persona_from_channel_metadata,
    validate_candidate_blind,
)
from app.connectors.registry import build_capability_registry
from app.connectors.youtube_collector import (
    collect_youtube_fresh_videos,
    fetch_youtube_channel_recent_videos,
)
from app.core.config import get_settings
from app.core.security import Permission
from app.db.models import (
    Membership,
    PersonaVersion,
    RecommendationItem,
    RecommendationSnapshot,
    Workspace,
)
from app.db.session import get_db
from app.domains.auth import ensure_permission, require_workspace_member
from app.domains.intelligence.freshness import check_reference_eligibility
from app.domains.intelligence.jev import (
    DecisionRequest,
    JevUnavailableError,
    TypeSafeJevAdapter,
    compute_shortlist_score,
)
from app.domains.intelligence.query_planner import build_youtube_query_plan
from app.domains.intelligence.validator import (
    ValidationOutcome,
    evaluate_candidate,
    select_diverse_top,
)

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["content"])


class PersonaApproveRequest(BaseModel):
    desired_positioning: str = Field(min_length=3, max_length=400)
    category: str = Field(default="", max_length=200)
    pillars: list[str] = Field(default_factory=list)
    audience: str = Field(default="", max_length=300)
    region: str = "IN"
    spoken_language: str = "en-IN"
    written_style: str = "English"
    script: str = "Latin"
    format_pref: str = "short_video"
    duration_range: str = "45-75s"
    exclusions: list[str] = Field(default_factory=list)
    search_seed: str = ""


class RunPipelineRequest(BaseModel):
    search_seed: str = ""
    fetch_limit: int = Field(default=50, ge=10, le=100)
    max_to_validate: int = Field(default=15, ge=5, le=40)


class ItemStatusRequest(BaseModel):
    status: str  # active, saved, dismissed, production


@router.get("/profiles/{profile_id}/persona")
def get_persona(
    profile_id: str,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.CONTENT_READ)
    pv = (
        db.query(PersonaVersion)
        .filter(PersonaVersion.workspace_id == ws.id, PersonaVersion.creator_profile_id == profile_id)
        .order_by(PersonaVersion.version.desc())
        .first()
    )
    if pv is None:
        raise HTTPException(status_code=404, detail="Persona not created yet")
    return {"creator_profile_id": profile_id, "version": pv.version, "approved_at": pv.approved_at.isoformat() if pv.approved_at else None, "config": pv.config_json}


@router.get("/profiles/{profile_id}/persona/versions")
def list_persona_versions(
    profile_id: str,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> list[dict]:
    ws, m = ctx
    ensure_permission(m, Permission.CONTENT_READ)
    rows = (
        db.query(PersonaVersion)
        .filter(PersonaVersion.workspace_id == ws.id, PersonaVersion.creator_profile_id == profile_id)
        .order_by(PersonaVersion.version.desc())
        .all()
    )
    return [
        {
            "version": r.version,
            "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "desired_positioning": (r.config_json or {}).get("desired_positioning", ""),
            "pillars": (r.config_json or {}).get("pillars", []),
        }
        for r in rows
    ]


class AnalyzeYouTubeRequest(BaseModel):
    handle_or_url: str = Field(min_length=2, max_length=255)


@router.post("/profiles/{profile_id}/analyze-youtube")
def analyze_youtube_channel(
    profile_id: str,
    req: AnalyzeYouTubeRequest,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
) -> dict:
    """Observe a creator's public YouTube channel and return an editable draft persona."""
    _, m = ctx
    ensure_permission(m, Permission.CONTENT_WRITE)
    settings = get_settings()
    ch_res = fetch_youtube_channel_recent_videos(
        api_key=settings.youtube_api_key,
        handle_or_url=req.handle_or_url,
        max_videos=20,
    )
    if not ch_res.get("ok"):
        raise HTTPException(status_code=400, detail=ch_res.get("error", "Channel lookup failed"))

    ch = ch_res["channel"]
    titles = [v["title"] for v in ch_res.get("recent_videos", []) if v.get("title")]
    inf = infer_persona_from_channel_metadata(
        api_key=settings.llm_api_key,
        model=settings.llm_writer_model,
        channel_title=ch["title"],
        channel_description=ch["description"],
        country=ch["country"],
        recent_titles=titles,
    )
    if not inf.get("ok"):
        raise HTTPException(status_code=502, detail=inf.get("error", "Persona inference failed"))

    return {
        "creator_profile_id": profile_id,
        "provenance": "observed_public_metadata",
        "channel": ch,
        "analyzed_video_count": len(titles),
        "inferred": inf["inferred"],
    }


@router.post("/profiles/{profile_id}/persona/approve", status_code=status.HTTP_201_CREATED)
def approve_persona(
    profile_id: str,
    req: PersonaApproveRequest,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.PERSONA_APPROVE)
    latest = (
        db.query(PersonaVersion)
        .filter(PersonaVersion.workspace_id == ws.id, PersonaVersion.creator_profile_id == profile_id)
        .order_by(PersonaVersion.version.desc())
        .first()
    )
    next_ver = (latest.version + 1) if latest else 1
    now = datetime.now(timezone.utc)
    clean_pillars = [p.strip() for p in req.pillars if p.strip()]
    if not clean_pillars and req.category:
        clean_pillars = [c.strip() for c in req.category.split(",") if c.strip()]
    config = {
        "schema_version": 1,
        "creator_profile_id": profile_id,
        "persona_version": next_ver,
        "desired_positioning": req.desired_positioning.strip(),
        "category": req.category.strip(),
        "pillars": clean_pillars,
        "audience": {"description": req.audience.strip(), "region": req.region},
        "output": {
            "spoken_language": req.spoken_language,
            "written_style": req.written_style,
            "script": req.script,
            "format": req.format_pref,
            "duration_range": req.duration_range,
        },
        "exclusions": [e.strip() for e in req.exclusions if e.strip()],
        "search_seed": req.search_seed.strip(),
        "approved_at": now.isoformat(),
    }
    pv = PersonaVersion(
        workspace_id=ws.id,
        creator_profile_id=profile_id,
        version=next_ver,
        config_json=config,
        field_provenance={"desired_positioning": "creator_answer", "pillars": "creator_answer"},
        approved_at=now,
    )
    db.add(pv)
    db.commit()
    return {"creator_profile_id": profile_id, "version": next_ver, "approved_at": now.isoformat(), "config": config}


@router.get("/profiles/{profile_id}/connections")
def get_connections(
    profile_id: str,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
) -> dict:
    _, m = ctx
    ensure_permission(m, Permission.CONTENT_READ)
    return {"creator_profile_id": profile_id, "providers": [c.to_dict() for c in build_capability_registry(get_settings())]}


def _serialize_item(r: RecommendationItem) -> dict:
    return {
        "id": r.id,
        "rank": r.rank,
        "title": r.title,
        "pillar": r.pillar,
        "why_now": r.why_now,
        "angle": r.angle,
        "hook": r.hook,
        "jev_score": r.jev_score,
        "score": r.final_score,
        "reliability": r.reliability_score,
        "confidence": r.confidence,
        "status": r.status,
        "validator_dimensions": r.validator_dimensions_json or {},
        "brief": r.brief_json or {},
        "evidence": r.evidence_json or [],
        "limitations": r.limitations_json or [],
        "age_hours": r.age_hours,
        "published_at": r.published_at.isoformat() if r.published_at else None,
    }


@router.get("/profiles/{profile_id}/today")
def get_today(
    profile_id: str,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.CONTENT_READ)
    now = datetime.now(timezone.utc)
    snaps = (
        db.query(RecommendationSnapshot)
        .filter(RecommendationSnapshot.workspace_id == ws.id, RecommendationSnapshot.creator_profile_id == profile_id)
        .order_by(RecommendationSnapshot.generated_at.desc())
        .limit(7)
        .all()
    )
    if not snaps:
        return {
            "state": "no_snapshot_yet",
            "qualifying_count": 0,
            "target_count": 10,
            "items": [],
            "rejected_audit": [],
            "coverage": {},
            "history": [],
        }

    latest = snaps[0]
    rows = (
        db.query(RecommendationItem)
        .filter(RecommendationItem.snapshot_id == latest.id)
        .order_by(RecommendationItem.rank.asc())
        .all()
    )
    # Repeat deterministic 144h freshness check at read time
    eligible = []
    for r in rows:
        if r.published_at is not None and not check_reference_eligibility(r.published_at, now).eligible:
            continue
        eligible.append(_serialize_item(r))

    history = [
        {"date": s.generated_at.isoformat(), "qualifying_count": s.qualifying_count, "collected": (s.coverage_json or {}).get("collected_count", 0)}
        for s in reversed(snaps)
    ]

    return {
        "snapshot_id": latest.id,
        "persona_version": latest.persona_version,
        "generated_at": latest.generated_at.isoformat(),
        "timezone": ws.timezone,
        "freshness_window_hours": 144,
        "target_count": 10,
        "qualifying_count": len(eligible),
        "items": eligible,
        "rejected_audit": latest.rejected_audit_json or [],
        "coverage": latest.coverage_json or {},
        "query_plan": latest.query_plan_json or [],
        "history": history,
    }


@router.patch("/items/{item_id}/status")
def update_item_status(
    item_id: str,
    req: ItemStatusRequest,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.CONTENT_WRITE)
    if req.status not in {"active", "saved", "dismissed", "production"}:
        raise HTTPException(status_code=400, detail="Invalid status")
    row = db.query(RecommendationItem).filter(RecommendationItem.id == item_id, RecommendationItem.workspace_id == ws.id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Topic item not found")
    row.status = req.status
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/profiles/{profile_id}/run-pipeline")
def run_youtube_jev_gemini_pipeline(
    profile_id: str,
    req: RunPipelineRequest,
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> dict:
    """Execute the full YouTube-Only -> Jev -> Blinded Gemini Validator -> Gemini Brief pipeline."""
    ws, m = ctx
    ensure_permission(m, Permission.CONTENT_WRITE)
    settings = get_settings()
    now = datetime.now(timezone.utc)

    pv = (
        db.query(PersonaVersion)
        .filter(PersonaVersion.workspace_id == ws.id, PersonaVersion.creator_profile_id == profile_id)
        .order_by(PersonaVersion.version.desc())
        .first()
    )
    if pv is None:
        raise HTTPException(status_code=400, detail="Complete persona onboarding before running discovery.")

    cfg = pv.config_json or {}
    positioning = cfg.get("desired_positioning", "")
    pillars = list(cfg.get("pillars", []))
    exclusions = list(cfg.get("exclusions", []))
    out_cfg = cfg.get("output", {})
    seed = (req.search_seed or cfg.get("search_seed") or (pillars[0] if pillars else positioning)).strip()

    # 1. Build 70% core / 20% adjacent / 10% exploratory query plan
    plan = build_youtube_query_plan(
        positioning=positioning,
        pillars=pillars,
        search_seed=seed,
        total_target=req.fetch_limit,
    )

    # 2. Collect up to 50-100 unique fresh (<144h) YouTube videos
    yt_res = collect_youtube_fresh_videos(
        api_key=settings.youtube_api_key,
        query_plan=plan,
        target_limit=req.fetch_limit,
        hours=144,
        exclusions=exclusions,
    )
    collected = yt_res.get("items", [])

    # 3. Jev 7-dimension shortlist scoring
    jev = TypeSafeJevAdapter(
        api_key=settings.typesafe_api_key,
        api_url=settings.typesafe_api_url,
        model_version=settings.typesafe_model_version,
        timeout_seconds=settings.jev_timeout_seconds,
    )

    scored: list[tuple[float, dict]] = []
    errors: list[str] = list(yt_res.get("errors", []))
    for vid in collected:
        try:
            j_res = jev.evaluate(
                DecisionRequest(
                    candidate_id=f"yt:{vid['native_id']}",
                    persona_version=pv.version,
                    evidence_refs=[vid["canonical_url"]],
                    allowed_features={
                        "title": vid["title"],
                        "excerpt": vid["excerpt"],
                        "channel": vid["author"],
                        "age_hours": vid["age_hours"],
                        "raw_views": vid["raw_metrics"].get("view_count"),
                        "positioning": positioning,
                    },
                    idempotency_key=f"jev-{ws.id}-{vid['native_id']}-{int(now.timestamp())}",
                )
            )
            j_score = compute_shortlist_score(j_res.normalized_dimensions)
            scored.append((j_score, vid))
        except (JevUnavailableError, ValueError) as exc:
            errors.append(f"Jev skipped {vid['title'][:30]}: {exc}")

    # Shortlist top candidates by Jev score (bounded to stay fast inside HTTP)
    scored.sort(key=lambda x: x[0], reverse=True)
    shortlist = scored[: req.max_to_validate]

    # 4. Blinded Independent Validator (Gemini, separate prompt — NEVER sees Jev score!)
    outcomes: list[ValidationOutcome] = []
    meta_map: dict[str, dict] = {}
    rejected_audit: list[dict] = []

    for j_score, vid in shortlist:
        cid = f"yt:{vid['native_id']}"
        v_res = validate_candidate_blind(
            api_key=settings.llm_api_key,
            model=settings.llm_validator_model,
            title=vid["title"],
            excerpt=vid["excerpt"],
            channel=vid["author"],
            age_hours=vid["age_hours"],
            raw_views=vid["raw_metrics"].get("view_count"),
            positioning=positioning,
            exclusions=exclusions,
        )
        if not v_res.get("ok"):
            errors.append(f"Validator error on {vid['title'][:30]}: {v_res.get('error')}")
            continue

        outcome = evaluate_candidate(
            candidate_id=cid,
            pillar=vid["lane"].title(),
            event_cluster_id=cid,
            primary_account_id=vid["author"] or "youtube",
            dimensions=v_res["dimensions"],
            confidence=v_res["confidence"],
            hard_gates_passed=v_res["hard_gates_passed"],
            hard_gate_reasons=v_res["hard_gate_reasons"],
        )
        outcomes.append(outcome)
        meta_map[cid] = {
            "vid": vid,
            "jev_score": round(j_score, 2),
            "validator_dimensions": v_res["dimensions"],
            "limitations": v_res["limitations"],
        }
        if not outcome.qualified:
            rejected_audit.append({
                "title": vid["title"],
                "channel": vid["author"],
                "url": vid["canonical_url"],
                "jev_score": round(j_score, 2),
                "validator_score": float(outcome.final_score),
                "reliability": float(outcome.reliability),
                "confidence": float(outcome.confidence),
                "reasons": outcome.rejection_reasons,
            })

    # 5. Diversity top 10 (hard gates & >5.0 NEVER relax)
    selected, soft_relaxed = select_diverse_top(outcomes, limit=10)

    # 6. Persist atomic snapshot + Gemini structured briefs for winners ONLY
    snap = RecommendationSnapshot(
        workspace_id=ws.id,
        creator_profile_id=profile_id,
        persona_version=pv.version,
        state="published",
        qualifying_count=len(selected),
        rejected_audit_json=rejected_audit,
        coverage_json={
            "source": "youtube_only",
            "collected_count": len(collected),
            "jev_scored_count": len(scored),
            "shortlisted_for_validator": len(shortlist),
            "rejected_count": len(rejected_audit),
            "quota_search_calls": yt_res.get("quota_search_calls", 0),
            "soft_caps_relaxed": soft_relaxed,
            "errors": errors[:10],
        },
        query_plan_json=[p.to_dict() for p in plan],
        lease_fence=f"yt-{uuid.uuid4().hex[:8]}",
        generated_at=now,
    )
    db.add(snap)
    db.flush()

    created_items: list[dict] = []
    for rank, out in enumerate(selected, start=1):
        meta = meta_map[out.candidate_id]
        vid = meta["vid"]
        brief_res = generate_structured_brief(
            api_key=settings.llm_api_key,
            model=settings.llm_writer_model,
            title=vid["title"],
            excerpt=vid["excerpt"],
            channel=vid["author"],
            positioning=positioning,
            spoken_language=out_cfg.get("spoken_language", "en-IN"),
            written_style=out_cfg.get("written_style", "English"),
            script=out_cfg.get("script", "Latin"),
        )
        brief = brief_res.get("brief") if brief_res.get("ok") else {}
        hooks = (brief or {}).get("hook_options") or [vid["title"]]
        pub_dt = datetime.fromisoformat(vid["published_at"]) if vid.get("published_at") else None

        row = RecommendationItem(
            workspace_id=ws.id,
            snapshot_id=snap.id,
            rank=rank,
            title=(brief or {}).get("original_title") or vid["title"],
            pillar=out.pillar,
            why_now=f"Published {vid['age_hours']}h ago on YouTube · {vid['author']}",
            angle=(brief or {}).get("angle") or f"Original angle inspired by {vid['author']}.",
            hook=hooks[0],
            jev_score=meta["jev_score"],
            final_score=round(float(out.final_score), 3),
            reliability_score=float(out.reliability),
            confidence=float(out.confidence),
            status="active",
            validator_dimensions_json=meta["validator_dimensions"],
            brief_json=brief or {},
            evidence_json=[{
                "platform": "youtube",
                "url": vid["canonical_url"],
                "author": vid["author"],
                "thumbnail_url": vid.get("thumbnail_url", ""),
                "raw_metrics": vid["raw_metrics"],
                "observed_at": vid["observed_at"],
            }],
            limitations_json=meta["limitations"],
            published_at=pub_dt,
            age_hours=vid["age_hours"],
        )
        db.add(row)
        db.flush()
        created_items.append(_serialize_item(row))

    db.commit()
    return {
        "snapshot_id": snap.id,
        "qualifying_count": len(created_items),
        "items": created_items,
        "rejected_audit": rejected_audit,
        "coverage": snap.coverage_json,
        "query_plan": snap.query_plan_json,
    }
