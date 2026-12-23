"""Brahma v2 verification suite covering hard gates, 70/20/10 planner, ledger & isolation."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.domains.intelligence.freshness import check_reference_eligibility
from app.domains.intelligence.jev import compute_shortlist_score
from app.domains.intelligence.query_planner import build_youtube_query_plan
from app.domains.intelligence.validator import evaluate_candidate, select_diverse_top
from app.domains.revenue.ledger import (
    LedgerEvent,
    build_reminder_idempotency_key,
    compute_due_date,
    compute_invoice_totals,
    is_overdue,
    reconcile_invoice,
)
from app.main import app


def test_freshness_144h_boundaries():
    now = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
    assert check_reference_eligibility(now - timedelta(hours=143, minutes=59), now).eligible is True
    assert check_reference_eligibility(now - timedelta(hours=144, minutes=1), now).eligible is False
    assert check_reference_eligibility(None, now).reason == "unknown_published_at"
    assert check_reference_eligibility(now + timedelta(minutes=2), now).reason == "future_published_at"


def test_query_planner_50_and_100():
    p50 = build_youtube_query_plan(positioning="AI hardware", pillars=["AI chips", "AI tools", "Robotics"], total_target=50)
    assert sum(q.max_results for q in p50) <= 52
    assert any(q.lane == "core" for q in p50)
    assert any(q.lane == "adjacent" for q in p50)
    assert any(q.lane == "exploratory" for q in p50)

    p100 = build_youtube_query_plan(positioning="AI hardware", pillars=["AI chips", "AI tools"], total_target=100)
    assert all(q.max_results <= 50 for q in p100)
    assert sum(q.max_results for q in p100) >= 95


def test_validator_exact_5_fails_and_5_001_passes():
    exact_5 = evaluate_candidate(
        candidate_id="c1",
        pillar="Core",
        event_cluster_id="e1",
        primary_account_id="a1",
        dimensions={
            "factual_reliability": Decimal("7.0"),
            "persona_audience_fit": Decimal("5.0"),
            "current_relevance_momentum": Decimal("5.0"),
            "originality_local_opportunity": Decimal("5.0"),
            "story_hook_potential": Decimal("2.5"),
            "practicality_to_produce": Decimal("2.5"),
        },
        confidence=Decimal("0.80"),
        hard_gates_passed=True,
    )
    assert exact_5.final_score == Decimal("5.000")
    assert exact_5.qualified is False

    pass_5001 = evaluate_candidate(
        candidate_id="c2",
        pillar="Core",
        event_cluster_id="e2",
        primary_account_id="a2",
        dimensions={
            "factual_reliability": Decimal("7.0"),
            "persona_audience_fit": Decimal("5.0"),
            "current_relevance_momentum": Decimal("5.0"),
            "originality_local_opportunity": Decimal("5.0"),
            "story_hook_potential": Decimal("2.51"),
            "practicality_to_produce": Decimal("2.5"),
        },
        confidence=Decimal("0.80"),
        hard_gates_passed=True,
    )
    assert pass_5001.final_score == Decimal("5.001")
    assert pass_5001.qualified is True


def test_shortage_never_pads():
    pool = [
        evaluate_candidate(
            candidate_id=f"c-{i}",
            pillar=f"p-{i % 3}",
            event_cluster_id=f"cl-{i}",
            primary_account_id=f"acc-{i}",
            dimensions={k: Decimal("8.0") for k in ("factual_reliability", "persona_audience_fit", "current_relevance_momentum", "originality_local_opportunity", "story_hook_potential", "practicality_to_produce")},
            confidence=Decimal("0.85"),
            hard_gates_passed=(i < 4),
        )
        for i in range(10)
    ]
    sel, _ = select_diverse_top(pool, limit=10)
    assert len(sel) == 4


def test_jev_shortlist_weight_math():
    score = compute_shortlist_score({
        "persona_fit": 1.0,
        "observed_momentum": 0.8,
        "audience_usefulness": 0.8,
        "newness_differentiation": 0.9,
        "storytelling_potential": 0.7,
        "evidence_strength": 0.8,
        "production_feasibility": 0.9,
    })
    assert 8.0 < score <= 10.0


def test_ledger_net30_and_tds_reconciliation():
    due = compute_due_date(anchor_date=date(2026, 12, 10), terms_days=30)
    assert due == date(2027, 1, 9)
    assert is_overdue(due_date=due, today_local=date(2027, 1, 9), open_receivable_minor=1) is False
    assert is_overdue(due_date=due, today_local=date(2027, 1, 10), open_receivable_minor=1) is True
    assert compute_due_date(anchor_date=None, terms_days=30) is None

    _, tax, _, gross = compute_invoice_totals(base_minor=10000000, tax_rate_percent=Decimal("18"))
    assert (tax, gross) == (1800000, 11800000)

    rec = reconcile_invoice(
        gross_minor=gross,
        events=[LedgerEvent("withholding_credit", 1000000, verified=True), LedgerEvent("receipt", 10800000, verified=True)],
    )
    assert rec.open_receivable_minor == 0 and rec.financial_status == "settled"

    rec_unv = reconcile_invoice(
        gross_minor=gross,
        events=[LedgerEvent("withholding_credit", 1000000, verified=False), LedgerEvent("receipt", 10800000, verified=True)],
    )
    assert rec_unv.open_receivable_minor == 1000000

    k1 = build_reminder_idempotency_key(workspace_id="w", invoice_id="i", schedule_version=1, reminder_kind="ext", channel="email", recipient="AP@Co.com ", local_due_slot="due+7")
    k2 = build_reminder_idempotency_key(workspace_id="w", invoice_id="i", schedule_version=1, reminder_kind="ext", channel="email", recipient="ap@co.com", local_due_slot="due+7")
    assert k1 == k2


def test_api_auth_isolation_persona_and_revenue():
    rid = uuid.uuid4().hex[:8]
    with TestClient(app) as c1, TestClient(app) as c2:
        s1 = c1.post("/api/v1/auth/signup", json={"email": f"u1-{rid}@t.local", "full_name": "U1", "password": "Password123!", "workspace_name": f"WS1 {rid}"})
        s2 = c2.post("/api/v1/auth/signup", json={"email": f"u2-{rid}@t.local", "full_name": "U2", "password": "Password123!", "workspace_name": f"WS2 {rid}"})
        assert s1.status_code == 201 and s2.status_code == 201
        ws1 = s1.json()["workspaces"][0]["id"]
        prof1 = s1.json()["workspaces"][0]["profiles"][0]["id"]
        h1 = {"Authorization": f"Bearer {s1.json()['access_token']}"}
        h2 = {"Authorization": f"Bearer {s2.json()['access_token']}"}

        # Horizontal isolation
        assert c2.get(f"/api/v1/workspaces/{ws1}/brands", headers=h2).status_code == 404
        assert c2.get(f"/api/v1/workspaces/{ws1}/reports/revenue", headers=h2).status_code == 404

        # Persona initially absent (404 triggers onboarding wizard!)
        assert c1.get(f"/api/v1/workspaces/{ws1}/profiles/{prof1}/persona", headers=h1).status_code == 404
        pv = c1.post(f"/api/v1/workspaces/{ws1}/profiles/{prof1}/persona/approve", json={"desired_positioning": "AI chips", "pillars": ["AI chips"]}, headers=h1)
        assert pv.status_code == 201 and pv.json()["version"] == 1

        # Brand -> Contact (tenant-isolated) -> Deal -> Invoice -> Issue -> Preview/Draft/Send(draft_only) -> Settle -> Suppress
        b = c1.post(f"/api/v1/workspaces/{ws1}/brands", json={"name": "Acme"}, headers=h1)
        ct = c1.post(
            f"/api/v1/workspaces/{ws1}/contacts",
            json={"brand_id": b.json()["id"], "name": "Priya", "role": "Marketing Manager", "email": "priya@acme.com", "verified": True},
            headers=h1,
        )
        assert ct.status_code == 201 and ct.json()["email"] == "priya@acme.com"
        assert c2.get(f"/api/v1/workspaces/{ws1}/contacts", headers=h2).status_code == 404

        d = c1.post(f"/api/v1/workspaces/{ws1}/deals", json={"creator_profile_id": prof1, "brand_id": b.json()["id"], "title": "Reel", "base_fee_minor": 10000000, "terms_days": 30}, headers=h1)
        inv = c1.post(f"/api/v1/workspaces/{ws1}/deals/{d.json()['id']}/invoices", json={"invoice_number": f"BR-{rid}", "tax_rate_percent": 18, "anchor_date": "2026-12-10"}, headers=h1)
        inv_id = inv.json()["id"]
        assert inv.json()["gross_minor"] == 11800000 and inv.json()["due_date"] == "2027-01-09"
        assert c1.post(f"/api/v1/workspaces/{ws1}/invoices/{inv_id}/issue", headers=h1).status_code == 200

        prev = c1.post(f"/api/v1/workspaces/{ws1}/invoices/{inv_id}/reminders/preview", json={"recipient": "priya@acme.com", "local_due_slot": "due+7"}, headers=h1)
        assert prev.status_code == 200 and prev.json()["will_send_live"] is False
        rem1 = c1.post(f"/api/v1/workspaces/{ws1}/invoices/{inv_id}/reminders", json={"recipient": "priya@acme.com", "local_due_slot": "due+7"}, headers=h1)
        assert rem1.status_code == 201 and rem1.json()["deduplicated"] is False
        rem2 = c1.post(f"/api/v1/workspaces/{ws1}/invoices/{inv_id}/reminders", json={"recipient": "priya@acme.com", "local_due_slot": "due+7"}, headers=h1)
        assert rem2.status_code == 201 and rem2.json()["deduplicated"] is True
        snd = c1.post(f"/api/v1/workspaces/{ws1}/reminders/{rem1.json()['id']}/send", headers=h1)
        assert snd.status_code == 200 and snd.json()["state"] == "draft"

        pay = c1.post(f"/api/v1/workspaces/{ws1}/invoices/{inv_id}/payments", json={"event_type": "receipt", "amount_minor": 11800000, "verified": True}, headers=h1)
        assert pay.json()["open_receivable_minor"] == 0 and pay.json()["status"] == "settled"
        assert c1.post(f"/api/v1/workspaces/{ws1}/invoices/{inv_id}/reminders", json={"recipient": "priya@acme.com"}, headers=h1).status_code == 409
