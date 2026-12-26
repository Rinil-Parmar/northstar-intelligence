"""Agent inventory: the governance registry for AI agents (caller identities).

This is the agentic twin of the E-23 model registry. It records who owns each agent, what it is for,
its risk tier and the entitlements it may use, so the platform can answer "what agents do we run and
who is accountable". Any agent id seen acting on the platform that is not registered here is surfaced
as unregistered, which is a governance finding in its own right.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker

from .db import AgentRegistry

# (agent_id, name, owner, purpose, risk_tier, entitlements). navigator-ui runs the Credit Risk agent,
# and credit decisioning is high-risk, so it is Tier 1.
_DEFAULTS = [
    (
        "navigator-ui",
        "Knowledge Agents workspace",
        "Navigator Platform",
        "Runs the governed Knowledge Agents (Policy & Expense, Credit Risk) for employees, grounded in "
        "Harbour with human sign-off on consequential decisions.",
        1,
        "Risk, Compliance, Wealth",
    ),
    (
        "navigator-default",
        "Navigator default",
        "Navigator Platform",
        "Fallback caller identity for Navigator inference that does not name a specific agent.",
        2,
        "",
    ),
]


def register_agent(
    session_factory: sessionmaker,
    agent_id: str,
    name: str,
    owner: str,
    purpose: str,
    risk_tier: int,
    entitlements: str,
) -> None:
    with session_factory() as s:
        stmt = (
            pg_insert(AgentRegistry)
            .values(
                agent_id=agent_id,
                name=name,
                owner=owner,
                purpose=purpose,
                risk_tier=risk_tier,
                entitlements=entitlements,
            )
            .on_conflict_do_nothing(index_elements=["agent_id"])
        )
        s.execute(stmt)
        s.commit()


def seed_agents(session_factory: sessionmaker) -> None:
    for agent in _DEFAULTS:
        register_agent(session_factory, *agent)


def list_registered(session_factory: sessionmaker) -> list[dict[str, Any]]:
    with session_factory() as s:
        rows = s.execute(select(AgentRegistry)).scalars().all()
    return [
        {
            "agent_id": r.agent_id,
            "name": r.name,
            "owner": r.owner,
            "purpose": r.purpose,
            "risk_tier": r.risk_tier,
            "entitlements": [e.strip() for e in r.entitlements.split(",") if e.strip()],
            "status": r.status,
        }
        for r in rows
    ]
