"""Deterministic independent validator rubric, strict >5.0 gate & diversity caps."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Mapping

VALIDATOR_WEIGHTS: dict[str, Decimal] = {
    "factual_reliability": Decimal("0.25"),
    "persona_audience_fit": Decimal("0.20"),
    "current_relevance_momentum": Decimal("0.20"),
    "originality_local_opportunity": Decimal("0.15"),
    "story_hook_potential": Decimal("0.10"),
    "practicality_to_produce": Decimal("0.10"),
}

MIN_SCORE = Decimal("5.0")
MIN_RELIABILITY = Decimal("7.0")
MIN_CONFIDENCE = Decimal("0.70")


@dataclass(frozen=True)
class ValidationOutcome:
    candidate_id: str
    pillar: str
    event_cluster_id: str
    primary_account_id: str
    hard_gates_passed: bool
    dimensions: dict[str, Decimal]
    final_score: Decimal
    reliability: Decimal
    confidence: Decimal
    qualified: bool
    rejection_reasons: list[str] = field(default_factory=list)


def evaluate_candidate(
    *,
    candidate_id: str,
    pillar: str,
    event_cluster_id: str,
    primary_account_id: str,
    dimensions: Mapping[str, Decimal | float | str],
    confidence: Decimal | float | str,
    hard_gates_passed: bool,
    hard_gate_reasons: list[str] | None = None,
) -> ValidationOutcome:
    dec_dims: dict[str, Decimal] = {}
    for key in VALIDATOR_WEIGHTS:
        val = Decimal(str(dimensions[key]))
        if val < Decimal("0") or val > Decimal("10"):
            raise ValueError(f"{key} out of [0, 10]: {val}")
        dec_dims[key] = val

    final_score = sum((VALIDATOR_WEIGHTS[k] * dec_dims[k] for k in VALIDATOR_WEIGHTS), Decimal("0"))
    reliability = dec_dims["factual_reliability"]
    conf = Decimal(str(confidence))

    reasons = list(hard_gate_reasons or [])
    if not hard_gates_passed and not reasons:
        reasons.append("hard_gate_failed")
    if final_score <= MIN_SCORE:
        reasons.append(f"score_not_above_5:{final_score}")
    if reliability < MIN_RELIABILITY:
        reasons.append(f"reliability_below_7:{reliability}")
    if conf < MIN_CONFIDENCE:
        reasons.append(f"confidence_below_0_70:{conf}")

    qualified = hard_gates_passed and final_score > MIN_SCORE and reliability >= MIN_RELIABILITY and conf >= MIN_CONFIDENCE
    return ValidationOutcome(
        candidate_id=candidate_id,
        pillar=pillar,
        event_cluster_id=event_cluster_id,
        primary_account_id=primary_account_id,
        hard_gates_passed=hard_gates_passed,
        dimensions=dec_dims,
        final_score=final_score,
        reliability=reliability,
        confidence=conf,
        qualified=qualified,
        rejection_reasons=reasons,
    )


def select_diverse_top(
    candidates: list[ValidationOutcome],
    *,
    limit: int = 10,
    max_per_cluster: int = 1,
    max_per_pillar: int = 3,
    max_per_account: int = 3,
) -> tuple[list[ValidationOutcome], bool]:
    qualified = sorted((c for c in candidates if c.qualified), key=lambda c: c.final_score, reverse=True)
    selected: list[ValidationOutcome] = []
    deferred: list[ValidationOutcome] = []
    cluster_c: dict[str, int] = {}
    pillar_c: dict[str, int] = {}
    account_c: dict[str, int] = {}

    for c in qualified:
        if len(selected) >= limit:
            break
        if (
            cluster_c.get(c.event_cluster_id, 0) >= max_per_cluster
            or pillar_c.get(c.pillar, 0) >= max_per_pillar
            or account_c.get(c.primary_account_id, 0) >= max_per_account
        ):
            deferred.append(c)
            continue
        selected.append(c)
        cluster_c[c.event_cluster_id] = cluster_c.get(c.event_cluster_id, 0) + 1
        pillar_c[c.pillar] = pillar_c.get(c.pillar, 0) + 1
        account_c[c.primary_account_id] = account_c.get(c.primary_account_id, 0) + 1

    relaxed = False
    for c in deferred:
        if len(selected) >= limit:
            break
        if cluster_c.get(c.event_cluster_id, 0) >= 2:
            continue
        selected.append(c)
        cluster_c[c.event_cluster_id] = cluster_c.get(c.event_cluster_id, 0) + 1
        relaxed = True

    return selected, relaxed
