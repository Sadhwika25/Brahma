"""Jev typed decision adapter (System One wire schema) & code-enforced 7-dim weights."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol

import httpx

SHORTLIST_WEIGHTS: dict[str, float] = {
    "persona_fit": 0.25,
    "observed_momentum": 0.20,
    "audience_usefulness": 0.15,
    "newness_differentiation": 0.15,
    "storytelling_potential": 0.10,
    "evidence_strength": 0.10,
    "production_feasibility": 0.05,
}


@dataclass(frozen=True)
class DecisionRequest:
    candidate_id: str
    persona_version: int
    evidence_refs: list[str]
    allowed_features: Mapping[str, Any]
    idempotency_key: str = ""


@dataclass(frozen=True)
class DecisionResult:
    normalized_dimensions: dict[str, float]
    per_dimension_confidence: dict[str, float]
    decision_model: str
    usage: dict[str, Any] = field(default_factory=dict)
    raw_response_hash: str = ""


class JevUnavailableError(RuntimeError):
    """Raised when Jev is unconfigured, unreachable, or returns invalid schema."""


class DecisionEngine(Protocol):
    def evaluate(self, request: DecisionRequest) -> DecisionResult: ...


def compute_shortlist_score(normalized_dimensions: Mapping[str, float]) -> float:
    total = 0.0
    for dim, weight in SHORTLIST_WEIGHTS.items():
        val = float(normalized_dimensions[dim])
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"Dimension {dim} out of [0, 1]: {val}")
        total += weight * val
    return round(10.0 * total, 4)


class TypeSafeJevAdapter:
    """System One Jev client supporting both first-party TypeSafe & OpenCode Zen URL."""

    def __init__(self, *, api_key: str, api_url: str, model_version: str, timeout_seconds: int = 30) -> None:
        self._api_key = api_key
        self._api_url = api_url
        self._model_version = model_version
        self._timeout = timeout_seconds

    def evaluate(self, request: DecisionRequest) -> DecisionResult:
        if not (self._api_key and self._model_version):
            raise JevUnavailableError("Missing TYPESAFE_API_KEY or TYPESAFE_MODEL_VERSION")

        questions = {
            dim: {
                "type": "score",
                "prompt": f"Rate {dim.replace('_', ' ')} for this creator candidate based only on provided metadata.",
                "criteria": ["Very weak", "Weak", "Moderate", "Strong", "Exceptional"],
            }
            for dim in SHORTLIST_WEIGHTS
        }
        payload = {
            "model": self._model_version,
            "state": json.dumps(dict(request.allowed_features), ensure_ascii=False),
            "questions": questions,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Idempotency-Key": request.idempotency_key or request.candidate_id,
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(self._api_url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise JevUnavailableError(f"Jev transport error: {exc}") from exc

        if resp.status_code >= 400:
            raise JevUnavailableError(f"Jev HTTP {resp.status_code}")

        raw = resp.text
        try:
            data = resp.json()
            answers = data["answers"]
        except Exception as exc:
            raise JevUnavailableError(f"Jev schema mismatch: {exc}") from exc

        norm_dims: dict[str, float] = {}
        norm_confs: dict[str, float] = {}
        for dim in SHORTLIST_WEIGHTS:
            ans = answers.get(dim)
            if not isinstance(ans, dict) or "score" not in ans:
                raise JevUnavailableError(f"Missing Jev dimension: {dim}")
            pos = float(ans["score"])
            if not (0.0 <= pos <= 4.0):
                raise JevUnavailableError(f"Jev score out of [0, 4]: {pos}")
            norm_dims[dim] = pos / 4.0
            if isinstance(ans.get("confidence"), (int, float)):
                norm_confs[dim] = float(ans["confidence"])

        return DecisionResult(
            normalized_dimensions=norm_dims,
            per_dimension_confidence=norm_confs,
            decision_model=data.get("model", self._model_version),
            usage=data.get("usage", {}),
            raw_response_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        )
