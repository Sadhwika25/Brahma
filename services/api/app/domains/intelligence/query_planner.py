"""70% Core / 20% Adjacent / 10% Exploratory YouTube query planner."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class PlannedQuery:
    query: str
    lane: str  # core (70%), adjacent (20%), exploratory (10%)
    budget_share: float
    max_results: int
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def build_youtube_query_plan(
    *,
    positioning: str,
    pillars: list[str],
    search_seed: str = "",
    total_target: int = 50,
) -> list[PlannedQuery]:
    """Allocate 70% core / 20% adjacent / 10% exploratory budget across pillars.

    Supports 50-100 total unique video targets cleanly within YouTube Data API v3's
    50-item-per-call cap.
    """
    target = max(10, min(100, total_target))
    clean_pillars = [p.strip() for p in pillars if p.strip()]
    base = (search_seed or (clean_pillars[0] if clean_pillars else positioning)).strip()

    core_budget = max(5, round(target * 0.70))
    adj_budget = max(3, round(target * 0.20))
    exp_budget = max(2, target - core_budget - adj_budget)

    core_terms = clean_pillars[:3] if clean_pillars else [base]
    per_core = max(1, core_budget // len(core_terms))

    plan: list[PlannedQuery] = []
    for term in core_terms:
        plan.append(
            PlannedQuery(
                query=term,
                lane="core",
                budget_share=round(0.70 / len(core_terms), 2),
                max_results=min(50, per_core),
                reason=f"Core creator pillar: {term}",
            )
        )

    plan.append(
        PlannedQuery(
            query=f"{base} tutorial OR explained OR review",
            lane="adjacent",
            budget_share=0.20,
            max_results=min(50, adj_budget),
            reason="Adjacent format/opportunity around core niche",
        )
    )
    plan.append(
        PlannedQuery(
            query=f"{base} news OR launch OR update",
            lane="exploratory",
            budget_share=0.10,
            max_results=min(50, exp_budget),
            reason="Exploratory fresh development signal",
        )
    )
    return plan
