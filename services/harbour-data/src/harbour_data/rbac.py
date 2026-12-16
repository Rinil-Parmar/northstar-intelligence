"""Row-level entitlement helpers (Wealth, Risk, Compliance)."""

from __future__ import annotations

ALLOWED_ROLES = {"Wealth", "Risk", "Compliance"}


def validate_entitlements(entitlements: list[str]) -> list[str]:
    invalid = [e for e in entitlements if e not in ALLOWED_ROLES]
    if invalid:
        raise ValueError(f"unknown entitlements: {invalid}")
    if not entitlements:
        raise ValueError("at least one entitlement is required")
    return entitlements


def can_access(caller_roles: list[str], required_roles: list[str]) -> bool:
    """Caller may access data if they hold at least one of its required roles."""
    return bool(set(caller_roles) & set(required_roles))
