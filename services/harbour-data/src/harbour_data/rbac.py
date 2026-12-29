"""Row-level entitlement helpers.

ALLOWED_ROLES is the bank's RBAC vocabulary: lines of business and control functions. It must match
the web vocabulary in apps/web/lib/entitlements.ts so a document's tags and a user's roles share one
namespace. A document is visible when a caller holds at least one of its entitlements.
"""

from __future__ import annotations

from collections.abc import Iterable

ALLOWED_ROLES = {
    "Retail Banking",
    "Commercial Lending",
    "Wealth",
    "Treasury & Markets",
    "Finance",
    "Operations",
    "Risk",
    "Compliance",
    "Fraud & AML",
    "Internal Audit",
}


def validate_entitlements(entitlements: list[str]) -> list[str]:
    invalid = [e for e in entitlements if e not in ALLOWED_ROLES]
    if invalid:
        raise ValueError(f"unknown entitlements: {invalid}")
    if not entitlements:
        raise ValueError("at least one entitlement is required")
    return entitlements


def can_access(caller_roles: Iterable[str], required_roles: Iterable[str]) -> bool:
    """Caller may access data if they hold at least one of its required roles."""
    return bool(set(caller_roles) & set(required_roles))
