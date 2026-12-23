"""RBAC roles, permissions, password hashing, and session utilities."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from enum import StrEnum
from typing import FrozenSet


class Role(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    EDITOR = "editor"
    ACCOUNTANT = "accountant"
    VIEWER = "viewer"
    OPERATOR = "operator"


class Permission(StrEnum):
    CONTENT_READ = "content:read"
    CONTENT_WRITE = "content:write"
    PERSONA_APPROVE = "persona:approve"
    REVENUE_READ = "revenue:read"
    REVENUE_WRITE = "revenue:write"
    INVOICE_ISSUE = "invoice:issue"
    PAYMENT_RECORD = "payment:record"
    REMINDER_APPROVE = "reminder:approve"
    WORKSPACE_ADMIN = "workspace:admin"


ROLE_PERMISSIONS: dict[Role, FrozenSet[Permission]] = {
    Role.OWNER: frozenset(Permission),
    Role.MANAGER: frozenset({
        Permission.CONTENT_READ,
        Permission.CONTENT_WRITE,
        Permission.PERSONA_APPROVE,
        Permission.REVENUE_READ,
        Permission.REVENUE_WRITE,
    }),
    Role.EDITOR: frozenset({Permission.CONTENT_READ, Permission.CONTENT_WRITE}),
    Role.ACCOUNTANT: frozenset({
        Permission.REVENUE_READ,
        Permission.REVENUE_WRITE,
        Permission.INVOICE_ISSUE,
        Permission.PAYMENT_RECORD,
        Permission.REMINDER_APPROVE,
    }),
    Role.VIEWER: frozenset({Permission.CONTENT_READ}),
    Role.OPERATOR: frozenset({Permission.CONTENT_READ}),
}


def has_permission(role: Role, perm: Permission) -> bool:
    return perm in ROLE_PERMISSIONS.get(role, frozenset())


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt, hex_digest = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return hmac.compare_digest(dk.hex(), hex_digest)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)
