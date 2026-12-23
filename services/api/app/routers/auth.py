"""Auth & workspace management router (zero demo data injected)."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import hash_password, hash_token, verify_password
from app.db.models import AuthSession, CreatorProfile, Membership, User, Workspace
from app.db.session import get_db
from app.domains.auth import SESSION_COOKIE_NAME, create_auth_session, get_current_user

router = APIRouter(prefix="/api/v1", tags=["auth"])


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    workspace_name: str = Field(default="My Studio", min_length=2, max_length=200)
    timezone: str = "Asia/Kolkata"
    default_currency: str = "INR"


class LoginRequest(BaseModel):
    email: str
    password: str


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "workspace"


def _set_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        max_age=14 * 86400,
    )


def _session_payload(db: Session, user: User) -> dict:
    memberships = db.query(Membership).filter(Membership.user_id == user.id).all()
    workspaces = []
    for m in memberships:
        ws = db.query(Workspace).filter(Workspace.id == m.workspace_id).first()
        if ws is None:
            continue
        profiles = db.query(CreatorProfile).filter(CreatorProfile.workspace_id == ws.id).all()
        workspaces.append({
            "id": ws.id,
            "name": ws.name,
            "slug": ws.slug,
            "role": m.role,
            "timezone": ws.timezone,
            "default_currency": ws.default_currency,
            "profiles": [
                {
                    "id": p.id,
                    "display_name": p.display_name,
                    "handle": p.handle,
                    "primary_platform": p.primary_platform,
                    "timezone": p.timezone,
                    "state": p.state,
                }
                for p in profiles
            ],
        })
    return {
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
        "workspaces": workspaces,
    }


@router.post("/auth/signup", status_code=status.HTTP_201_CREATED)
def signup(req: SignupRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    email = req.email.strip().lower()
    if db.query(User).filter(User.email == email).first() is not None:
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(email=email, full_name=req.full_name.strip(), password_hash=hash_password(req.password))
    db.add(user)
    db.flush()

    base_slug = _slugify(req.workspace_name)
    slug, n = base_slug, 1
    while db.query(Workspace).filter(Workspace.slug == slug).first() is not None:
        n += 1
        slug = f"{base_slug}-{n}"
    ws = Workspace(name=req.workspace_name.strip(), slug=slug, timezone=req.timezone, default_currency=req.default_currency.upper())
    db.add(ws)
    db.flush()
    db.add(Membership(workspace_id=ws.id, user_id=user.id, role="owner"))
    db.add(CreatorProfile(workspace_id=ws.id, display_name=req.full_name.strip(), primary_platform="youtube", timezone=req.timezone, state="onboarding"))
    db.commit()

    raw_token, _ = create_auth_session(db, user.id, ws.id)
    _set_cookie(response, raw_token)
    data = _session_payload(db, user)
    data["access_token"] = raw_token
    return data


@router.post("/auth/login")
def login(req: LoginRequest, response: Response, db: Session = Depends(get_db)) -> dict:
    user = db.query(User).filter(User.email == req.email.strip().lower()).first()
    if user is None or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    raw_token, _ = create_auth_session(db, user.id)
    _set_cookie(response, raw_token)
    data = _session_payload(db, user)
    data["access_token"] = raw_token
    return data


@router.get("/auth/session")
def get_session(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return _session_payload(db, user)


@router.post("/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    raw = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            raw = auth[7:].strip()
    if raw:
        sess = db.query(AuthSession).filter(AuthSession.token_hash == hash_token(raw)).first()
        if sess is not None:
            sess.revoked_at = datetime.now(timezone.utc)
            db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"status": "logged_out"}
