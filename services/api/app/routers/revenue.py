"""Brand Revenue CRUD router (brands, deals, integer-minor-unit invoices, append-only payments)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import Permission
from app.db.models import Agency, Brand, Contact, Deal, Invoice, Membership, PaymentEvent, ReminderOccurrence, Workspace
from app.db.session import get_db
from app.domains.auth import ensure_permission, require_workspace_member
from app.domains.revenue.email_adapter import build_deterministic_reminder_email, send_email_safe
from app.domains.revenue.ledger import (
    LedgerEvent,
    build_reminder_idempotency_key,
    compute_due_date,
    compute_invoice_totals,
    reconcile_invoice,
)

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["revenue"])


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website: Optional[str] = None


class ContactCreate(BaseModel):
    brand_id: Optional[str] = None
    agency_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=200)
    role: str = Field(default="Marketing Manager", max_length=120)
    email: str = Field(min_length=3, max_length=255)
    phone: Optional[str] = None
    preferred_channel: str = "email"
    verified: bool = False


class ReminderPreviewRequest(BaseModel):
    recipient: str
    local_due_slot: str = "due+7"


class DealCreate(BaseModel):
    creator_profile_id: str
    brand_id: str
    title: str = Field(min_length=1, max_length=255)
    currency: str = "INR"
    base_fee_minor: int = Field(ge=0)
    terms_days: int = Field(default=30, gt=0)


class InvoiceCreate(BaseModel):
    invoice_number: str = Field(min_length=1, max_length=64)
    tax_rate_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    anchor_date: Optional[str] = None
    terms_days: Optional[int] = Field(default=None, gt=0)


class PaymentCreate(BaseModel):
    event_type: str
    amount_minor: int
    bank_ref: Optional[str] = None
    verified: bool = True
    notes: Optional[str] = None


class ReminderCreate(BaseModel):
    recipient: str
    local_due_slot: str = "due+7"


def _serialize_invoice(db: Session, inv: Invoice, today_local: date) -> dict:
    evs = db.query(PaymentEvent).filter(PaymentEvent.invoice_id == inv.id).all()
    rec = reconcile_invoice(
        gross_minor=inv.gross_minor,
        events=[LedgerEvent(e.event_type, e.amount_minor, e.verified) for e in evs],
        disputed=(inv.status == "disputed"),
        today_local=today_local if inv.status != "draft" else None,
        due_date=inv.due_date,
    )
    deal = db.query(Deal).filter(Deal.id == inv.deal_id).first()
    brand = db.query(Brand).filter(Brand.id == deal.brand_id).first() if deal else None
    payer = db.query(Agency).filter(Agency.id == deal.payer_agency_id).first() if (deal and deal.payer_agency_id) else None
    return {
        "id": inv.id,
        "deal_id": inv.deal_id,
        "invoice_number": inv.invoice_number,
        "brand": brand.name if brand else "Brand",
        "payer": payer.legal_name if payer else (brand.name if brand else "Direct"),
        "currency": inv.currency,
        "base_minor": inv.base_minor,
        "tax_minor": inv.tax_minor,
        "gross_minor": inv.gross_minor,
        "cash_received_minor": rec.cash_received_minor,
        "accepted_tds_minor": rec.accepted_withholding_minor,
        "unverified_tds_minor": rec.unverified_withholding_minor,
        "open_receivable_minor": rec.open_receivable_minor,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "status": "draft" if inv.status == "draft" else rec.financial_status,
        "schedule_version": inv.schedule_version,
    }


@router.get("/brands")
def list_brands(ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> list[dict]:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_READ)
    return [{"id": b.id, "name": b.name, "website": b.website} for b in db.query(Brand).filter(Brand.workspace_id == ws.id).all()]


@router.post("/brands", status_code=status.HTTP_201_CREATED)
def create_brand(req: BrandCreate, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_WRITE)
    b = Brand(workspace_id=ws.id, name=req.name.strip(), website=req.website)
    db.add(b)
    db.commit()
    db.refresh(b)
    return {"id": b.id, "name": b.name, "website": b.website}


@router.post("/deals", status_code=status.HTTP_201_CREATED)
def create_deal(req: DealCreate, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_WRITE)
    d = Deal(
        workspace_id=ws.id,
        creator_profile_id=req.creator_profile_id,
        brand_id=req.brand_id,
        title=req.title.strip(),
        currency=req.currency.upper(),
        base_fee_minor=req.base_fee_minor,
        terms_days=req.terms_days,
    )
    db.add(d)
    db.commit()
    db.refresh(d)
    return {"id": d.id, "title": d.title, "base_fee_minor": d.base_fee_minor, "currency": d.currency}


@router.post("/deals/{deal_id}/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(deal_id: str, req: InvoiceCreate, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.INVOICE_ISSUE)
    deal = db.query(Deal).filter(Deal.id == deal_id, Deal.workspace_id == ws.id).first()
    if deal is None:
        raise HTTPException(status_code=404, detail="Deal not found")
    base_m, tax_m, round_m, gross_m = compute_invoice_totals(base_minor=deal.base_fee_minor, tax_rate_percent=req.tax_rate_percent)
    anchor = date.fromisoformat(req.anchor_date) if req.anchor_date else None
    terms = req.terms_days or deal.terms_days
    inv = Invoice(
        workspace_id=ws.id,
        deal_id=deal.id,
        invoice_number=req.invoice_number.strip(),
        currency=deal.currency,
        base_minor=base_m,
        tax_minor=tax_m,
        rounding_minor=round_m,
        gross_minor=gross_m,
        anchor_date=anchor,
        terms_days=terms,
        due_date=compute_due_date(anchor_date=anchor, terms_days=terms),
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return _serialize_invoice(db, inv, datetime.now(timezone.utc).date())


@router.post("/invoices/{invoice_id}/issue")
def issue_invoice(invoice_id: str, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.INVOICE_ISSUE)
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.workspace_id == ws.id).first()
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if inv.status != "draft":
        raise HTTPException(status_code=409, detail="Invoice already issued")
    inv.status = "issued"
    inv.issued_at = datetime.now(timezone.utc)
    if inv.anchor_date is None:
        inv.anchor_date = inv.issued_at.date()
    inv.due_date = compute_due_date(anchor_date=inv.anchor_date, terms_days=inv.terms_days)
    db.commit()
    return _serialize_invoice(db, inv, datetime.now(timezone.utc).date())


@router.post("/invoices/{invoice_id}/payments", status_code=status.HTTP_201_CREATED)
def record_payment(invoice_id: str, req: PaymentCreate, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.PAYMENT_RECORD)
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.workspace_id == ws.id).first()
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    db.add(PaymentEvent(workspace_id=ws.id, invoice_id=inv.id, event_type=req.event_type, amount_minor=req.amount_minor, currency=inv.currency, bank_ref=req.bank_ref, verified=req.verified, notes=req.notes))
    db.flush()
    summary = _serialize_invoice(db, inv, datetime.now(timezone.utc).date())
    if summary["open_receivable_minor"] == 0:
        inv.status = "settled"
        db.query(ReminderOccurrence).filter(ReminderOccurrence.invoice_id == inv.id, ReminderOccurrence.state.in_(["draft", "approved"])).update({"state": "cancelled"}, synchronize_session=False)
    db.commit()
    return summary


@router.post("/invoices/{invoice_id}/reminders", status_code=status.HTTP_201_CREATED)
def create_reminder(invoice_id: str, req: ReminderCreate, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REMINDER_APPROVE)
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.workspace_id == ws.id).first()
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    summary = _serialize_invoice(db, inv, datetime.now(timezone.utc).date())
    if summary["open_receivable_minor"] <= 0:
        raise HTTPException(status_code=409, detail="Invoice already settled")
    if summary["status"] == "disputed":
        raise HTTPException(status_code=409, detail="Invoice is disputed — reminders paused")
    key = build_reminder_idempotency_key(workspace_id=ws.id, invoice_id=inv.id, schedule_version=inv.schedule_version, reminder_kind="external_agency", channel="email", recipient=req.recipient, local_due_slot=req.local_due_slot)
    existing = db.query(ReminderOccurrence).filter(ReminderOccurrence.unique_key == key).first()
    if existing:
        return {"id": existing.id, "unique_key": existing.unique_key, "deduplicated": True, "state": existing.state, "subject": existing.subject, "body": existing.body}
    subject, body = build_deterministic_reminder_email(
        invoice_number=inv.invoice_number,
        brand_name=summary["brand"],
        open_receivable_minor=summary["open_receivable_minor"],
        currency=inv.currency,
        due_date=summary["due_date"],
        slot=req.local_due_slot,
        sender_name=ws.name,
    )
    rem = ReminderOccurrence(workspace_id=ws.id, invoice_id=inv.id, unique_key=key, recipient=req.recipient.strip().lower(), local_due_slot=req.local_due_slot, state="draft", subject=subject, body=body)
    db.add(rem)
    db.commit()
    return {"id": rem.id, "unique_key": rem.unique_key, "deduplicated": False, "state": rem.state, "subject": subject, "body": body}


@router.get("/contacts")
def list_contacts(ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> list[dict]:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_READ)
    rows = db.query(Contact).filter(Contact.workspace_id == ws.id).order_by(Contact.created_at.desc()).all()
    return [
        {
            "id": c.id,
            "brand_id": c.brand_id,
            "agency_id": c.agency_id,
            "name": c.name,
            "role": c.role,
            "email": c.email,
            "phone": c.phone,
            "preferred_channel": c.preferred_channel,
            "verified": c.verified,
        }
        for c in rows
    ]


@router.post("/contacts", status_code=status.HTTP_201_CREATED)
def create_contact(req: ContactCreate, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_WRITE)
    if req.brand_id:
        brand = db.query(Brand).filter(Brand.id == req.brand_id, Brand.workspace_id == ws.id).first()
        if brand is None:
            raise HTTPException(status_code=404, detail="Brand not found in workspace")
    c = Contact(
        workspace_id=ws.id,
        brand_id=req.brand_id,
        agency_id=req.agency_id,
        name=req.name.strip(),
        role=req.role.strip(),
        email=req.email.strip().lower(),
        phone=req.phone,
        preferred_channel=req.preferred_channel,
        verified=req.verified,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {"id": c.id, "brand_id": c.brand_id, "name": c.name, "role": c.role, "email": c.email, "phone": c.phone, "verified": c.verified}


@router.post("/invoices/{invoice_id}/reminders/preview")
def preview_reminder(invoice_id: str, req: ReminderPreviewRequest, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_READ)
    inv = db.query(Invoice).filter(Invoice.id == invoice_id, Invoice.workspace_id == ws.id).first()
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    summary = _serialize_invoice(db, inv, datetime.now(timezone.utc).date())
    subject, body = build_deterministic_reminder_email(
        invoice_number=inv.invoice_number,
        brand_name=summary["brand"],
        open_receivable_minor=summary["open_receivable_minor"],
        currency=inv.currency,
        due_date=summary["due_date"],
        slot=req.local_due_slot,
        sender_name=ws.name,
    )
    s = get_settings()
    return {
        "invoice_number": inv.invoice_number,
        "recipient": req.recipient.strip().lower(),
        "open_receivable_minor": summary["open_receivable_minor"],
        "due_date": summary["due_date"],
        "subject": subject,
        "body": body,
        "email_provider": s.email_provider,
        "will_send_live": (
            (s.email_provider == "brevo" and bool(s.email_api_key and s.email_from_address))
            or (s.email_provider == "resend" and bool(s.email_api_key and s.email_from_address))
            or (s.email_provider == "gmail_smtp" and bool(s.email_from_address and s.smtp_password))
        ),
    }


@router.post("/reminders/{reminder_id}/send")
def approve_and_send_reminder(reminder_id: str, ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REMINDER_APPROVE)
    rem = db.query(ReminderOccurrence).filter(ReminderOccurrence.id == reminder_id, ReminderOccurrence.workspace_id == ws.id).first()
    if rem is None:
        raise HTTPException(status_code=404, detail="Reminder not found")
    inv = db.query(Invoice).filter(Invoice.id == rem.invoice_id, Invoice.workspace_id == ws.id).first()
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    summary = _serialize_invoice(db, inv, datetime.now(timezone.utc).date())
    if summary["open_receivable_minor"] <= 0:
        rem.state = "cancelled"
        db.commit()
        raise HTTPException(status_code=409, detail="Invoice settled — reminder cancelled")
    if summary["status"] == "disputed":
        raise HTTPException(status_code=409, detail="Invoice disputed — reminder paused")

    s = get_settings()
    res = send_email_safe(
        provider=s.email_provider,
        api_key=s.email_api_key,
        from_address=s.email_from_address,
        to_email=rem.recipient,
        subject=rem.subject or f"Payment reminder: {inv.invoice_number}",
        body=rem.body or "",
        idempotency_key=rem.unique_key,
        smtp_password=s.smtp_password,
    )
    rem.state = res["state"]
    rem.provider_message_id = res.get("provider_message_id")
    db.commit()
    return {"id": rem.id, "state": rem.state, "provider_message_id": rem.provider_message_id, "note": res["note"]}


@router.get("/reminders")
def list_reminders(ctx: tuple[Workspace, Membership] = Depends(require_workspace_member), db: Session = Depends(get_db)) -> list[dict]:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_READ)
    rows = db.query(ReminderOccurrence).filter(ReminderOccurrence.workspace_id == ws.id).order_by(ReminderOccurrence.created_at.desc()).all()
    return [
        {"id": r.id, "invoice_id": r.invoice_id, "recipient": r.recipient, "local_due_slot": r.local_due_slot, "state": r.state, "subject": r.subject}
        for r in rows
    ]


@router.get("/reports/revenue")
def revenue_report(
    currency: str = Query(default="INR", max_length=3),
    ctx: tuple[Workspace, Membership] = Depends(require_workspace_member),
    db: Session = Depends(get_db),
) -> dict:
    ws, m = ctx
    ensure_permission(m, Permission.REVENUE_READ)
    cur = currency.upper()
    today_local = datetime.now(timezone.utc).date()
    deals = db.query(Deal).filter(Deal.workspace_id == ws.id, Deal.currency == cur).all()
    invs = db.query(Invoice).filter(Invoice.workspace_id == ws.id, Invoice.currency == cur).all()
    rows = [_serialize_invoice(db, inv, today_local) for inv in invs]
    return {
        "workspace_id": ws.id,
        "currency": cur,
        "summary": {
            "contracted_value_minor": sum(d.base_fee_minor for d in deals),
            "invoiced_taxable_minor": sum(r["base_minor"] for r in rows),
            "tax_collected_minor": sum(r["tax_minor"] for r in rows),
            "cash_received_minor": sum(r["cash_received_minor"] for r in rows),
            "accepted_tds_minor": sum(r["accepted_tds_minor"] for r in rows),
            "open_receivables_minor": sum(r["open_receivable_minor"] for r in rows),
            "overdue_minor": sum(r["open_receivable_minor"] for r in rows if r["status"] == "overdue"),
        },
        "deals": [{"id": d.id, "title": d.title, "base_fee_minor": d.base_fee_minor, "currency": d.currency, "pipeline_state": d.pipeline_state} for d in deals],
        "invoices": rows,
    }
