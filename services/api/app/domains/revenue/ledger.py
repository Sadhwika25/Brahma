"""Integer-minor-unit Brand Revenue ledger, anchor terms & reconciliation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional


def round_half_up_minor(val: Decimal) -> int:
    return int(val.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_invoice_totals(*, base_minor: int, tax_rate_percent: Decimal) -> tuple[int, int, int, int]:
    if base_minor < 0 or tax_rate_percent < 0:
        raise ValueError("base_minor and tax_rate_percent must be non-negative")
    tax_minor = round_half_up_minor(Decimal(base_minor) * (tax_rate_percent / Decimal("100")))
    return base_minor, tax_minor, 0, base_minor + tax_minor


def compute_due_date(*, anchor_date: Optional[date], terms_days: int) -> Optional[date]:
    if terms_days <= 0:
        raise ValueError("terms_days must be positive")
    if anchor_date is None:
        return None
    return anchor_date + timedelta(days=terms_days)


def is_overdue(*, due_date: Optional[date], today_local: date, open_receivable_minor: int) -> bool:
    return due_date is not None and open_receivable_minor > 0 and today_local > due_date


@dataclass(frozen=True)
class LedgerEvent:
    event_type: str  # receipt, withholding_credit, credit_note, adjustment, reversal
    amount_minor: int
    verified: bool = True


@dataclass(frozen=True)
class ReconciliationSummary:
    gross_minor: int
    credit_notes_minor: int
    accepted_withholding_minor: int
    unverified_withholding_minor: int
    cash_received_minor: int
    adjustments_minor: int
    open_receivable_minor: int
    overpayment_minor: int
    financial_status: str


def reconcile_invoice(
    *,
    gross_minor: int,
    events: Iterable[LedgerEvent],
    disputed: bool = False,
    today_local: Optional[date] = None,
    due_date: Optional[date] = None,
) -> ReconciliationSummary:
    credits = accepted_tds = unverified_tds = cash = adjustments = 0
    for ev in events:
        if ev.event_type == "credit_note":
            credits += ev.amount_minor
        elif ev.event_type == "withholding_credit":
            if ev.verified:
                accepted_tds += ev.amount_minor
            else:
                unverified_tds += ev.amount_minor
        elif ev.event_type in ("receipt", "reversal"):
            cash += ev.amount_minor
        elif ev.event_type == "adjustment":
            adjustments += ev.amount_minor
        else:
            raise ValueError(f"Unknown event_type: {ev.event_type}")

    raw_open = gross_minor - credits - accepted_tds - cash - adjustments
    open_rec = max(0, raw_open)
    overpay = max(0, -raw_open)
    if disputed:
        status = "disputed"
    elif open_rec == 0 and gross_minor > 0:
        status = "settled"
    elif today_local and is_overdue(due_date=due_date, today_local=today_local, open_receivable_minor=open_rec):
        status = "overdue"
    elif cash > 0 or accepted_tds > 0 or credits > 0 or adjustments > 0:
        status = "partially_settled"
    else:
        status = "issued"

    return ReconciliationSummary(
        gross_minor=gross_minor,
        credit_notes_minor=credits,
        accepted_withholding_minor=accepted_tds,
        unverified_withholding_minor=unverified_tds,
        cash_received_minor=cash,
        adjustments_minor=adjustments,
        open_receivable_minor=open_rec,
        overpayment_minor=overpay,
        financial_status=status,
    )


def build_reminder_idempotency_key(
    *,
    workspace_id: str,
    invoice_id: str,
    schedule_version: int,
    reminder_kind: str,
    channel: str,
    recipient: str,
    local_due_slot: str,
) -> str:
    return "|".join([
        workspace_id,
        invoice_id,
        f"v{schedule_version}",
        reminder_kind,
        channel,
        recipient.strip().lower(),
        local_due_slot,
    ])
