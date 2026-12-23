"""SQLAlchemy 2 models for Brahma (multi-tenant, integer-minor-unit finance, full audit)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


# --- Identity & Tenancy ---


class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=new_uuid)
    email = Column(String(255), nullable=False, unique=True, index=True)
    full_name = Column(String(200), nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id = Column(String(36), primary_key=True, default=new_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Workspace(Base):
    __tablename__ = "workspaces"
    id = Column(String(36), primary_key=True, default=new_uuid)
    name = Column(String(200), nullable=False)
    slug = Column(String(100), nullable=False, unique=True, index=True)
    timezone = Column(String(64), nullable=False, default="Asia/Kolkata")
    default_currency = Column(String(3), nullable=False, default="INR")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Membership(Base):
    __tablename__ = "memberships"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False, default="owner")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_ws_user"),)


class CreatorProfile(Base):
    __tablename__ = "creator_profiles"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    display_name = Column(String(200), nullable=False)
    handle = Column(String(120), nullable=False, default="")
    primary_platform = Column(String(40), nullable=False, default="youtube")
    timezone = Column(String(64), nullable=False, default="Asia/Kolkata")
    state = Column(String(32), nullable=False, default="onboarding")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


# --- Persona & Snapshots ---


class PersonaVersion(Base):
    __tablename__ = "persona_versions"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    creator_profile_id = Column(String(36), ForeignKey("creator_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    version = Column(Integer, nullable=False)
    config_json = Column(JSON, nullable=False)
    field_provenance = Column(JSON, nullable=False, default=dict)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    __table_args__ = (UniqueConstraint("creator_profile_id", "version", name="uq_profile_persona_ver"),)


class RecommendationSnapshot(Base):
    __tablename__ = "recommendation_snapshots"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    creator_profile_id = Column(String(36), ForeignKey("creator_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    persona_version = Column(Integer, nullable=False)
    state = Column(String(32), nullable=False, default="published")
    qualifying_count = Column(Integer, nullable=False, default=0)
    rejected_audit_json = Column(JSON, nullable=False, default=list)
    coverage_json = Column(JSON, nullable=False, default=dict)
    query_plan_json = Column(JSON, nullable=False, default=list)
    lease_fence = Column(String(128), nullable=False, default="")
    generated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class RecommendationItem(Base):
    __tablename__ = "recommendation_items"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    snapshot_id = Column(String(36), ForeignKey("recommendation_snapshots.id", ondelete="CASCADE"), nullable=False, index=True)
    rank = Column(Integer, nullable=False)
    title = Column(Text, nullable=False)
    pillar = Column(String(64), nullable=False)
    why_now = Column(Text, nullable=False)
    angle = Column(Text, nullable=False)
    hook = Column(Text, nullable=False)
    jev_score = Column(Float, nullable=True)
    final_score = Column(Float, nullable=False)
    reliability_score = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    status = Column(String(32), nullable=False, default="active")  # active, saved, dismissed, production
    validator_dimensions_json = Column(JSON, nullable=False, default=dict)
    brief_json = Column(JSON, nullable=False, default=dict)
    evidence_json = Column(JSON, nullable=False, default=list)
    limitations_json = Column(JSON, nullable=False, default=list)
    published_at = Column(DateTime(timezone=True), nullable=True)
    age_hours = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    __table_args__ = (
        UniqueConstraint("snapshot_id", "rank", name="uq_snap_rank"),
        CheckConstraint("final_score >= 0 AND final_score <= 10", name="ck_score_0_10"),
    )


# --- Brand Revenue CRM & Immutable Ledger ---


class Brand(Base):
    __tablename__ = "brands"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    website = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Agency(Base):
    __tablename__ = "agencies"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    legal_name = Column(String(255), nullable=False)
    tax_id = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Contact(Base):
    __tablename__ = "contacts"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    brand_id = Column(String(36), ForeignKey("brands.id", ondelete="CASCADE"), nullable=True, index=True)
    agency_id = Column(String(36), ForeignKey("agencies.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    role = Column(String(120), nullable=False, default="Marketing Manager")
    email = Column(String(255), nullable=False)
    phone = Column(String(40), nullable=True)
    preferred_channel = Column(String(32), nullable=False, default="email")
    verified = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Deal(Base):
    __tablename__ = "deals"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    creator_profile_id = Column(String(36), ForeignKey("creator_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    brand_id = Column(String(36), ForeignKey("brands.id", ondelete="RESTRICT"), nullable=False)
    payer_agency_id = Column(String(36), ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    currency = Column(String(3), nullable=False, default="INR")
    base_fee_minor = Column(BigInteger, nullable=False, default=0)
    pipeline_state = Column(String(32), nullable=False, default="lead")
    financial_state = Column(String(32), nullable=False, default="not_invoiced")
    terms_anchor_type = Column(String(40), nullable=False, default="invoice_issue")
    terms_days = Column(Integer, nullable=False, default=30)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Invoice(Base):
    __tablename__ = "invoices"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    deal_id = Column(String(36), ForeignKey("deals.id", ondelete="RESTRICT"), nullable=False)
    invoice_number = Column(String(64), nullable=False)
    financial_year = Column(String(16), nullable=False, default="FY2026-27")
    status = Column(String(32), nullable=False, default="draft")
    currency = Column(String(3), nullable=False, default="INR")
    base_minor = Column(BigInteger, nullable=False)
    tax_minor = Column(BigInteger, nullable=False, default=0)
    rounding_minor = Column(BigInteger, nullable=False, default=0)
    gross_minor = Column(BigInteger, nullable=False)
    anchor_date = Column(Date, nullable=True)
    terms_days = Column(Integer, nullable=False, default=30)
    due_date = Column(Date, nullable=True)
    schedule_version = Column(Integer, nullable=False, default=1)
    issued_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    __table_args__ = (
        UniqueConstraint("workspace_id", "invoice_number", "financial_year", name="uq_inv_num_fy"),
        Index("ix_inv_ws_status_due", "workspace_id", "status", "due_date"),
    )


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="RESTRICT"), nullable=False, index=True)
    event_type = Column(String(32), nullable=False)  # receipt, withholding_credit, credit_note, adjustment, reversal
    amount_minor = Column(BigInteger, nullable=False)
    currency = Column(String(3), nullable=False, default="INR")
    bank_ref = Column(String(120), nullable=True)
    verified = Column(Boolean, nullable=False, default=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class ReminderOccurrence(Base):
    __tablename__ = "reminder_occurrences"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    unique_key = Column(String(255), nullable=False, unique=True)
    reminder_kind = Column(String(40), nullable=False, default="external_agency")
    channel = Column(String(32), nullable=False, default="email")
    recipient = Column(String(255), nullable=False)
    local_due_slot = Column(String(64), nullable=False)
    state = Column(String(32), nullable=False, default="draft")  # draft, approved, sent, delivery_unknown, failed, cancelled
    subject = Column(String(255), nullable=True)
    body = Column(Text, nullable=True)
    provider_message_id = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class ScheduledJob(Base):
    __tablename__ = "scheduled_jobs"
    id = Column(String(36), primary_key=True, default=new_uuid)
    workspace_id = Column(String(36), nullable=True, index=True)
    job_type = Column(String(80), nullable=False)
    idempotency_key = Column(String(255), nullable=False, unique=True)
    state = Column(String(32), nullable=False, default="pending")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
