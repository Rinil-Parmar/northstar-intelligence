"""Agent inventory: the governance registry for AI agents (caller identities).

This is the agentic twin of the E-23 model registry. It records who owns each agent, what it is for,
its risk tier and the entitlements it may use, so the platform can answer "what agents do we run and
who is accountable". Any agent id seen acting on the platform that is not registered here is surfaced
as unregistered, which is a governance finding in its own right.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker

from .db import AgentRegistry

# (agent_id, name, owner, purpose, risk_tier, entitlements). These ids match the names Navigator sends:
# an agent's key, credit-review and credit-memo for credit work, or notebook-assistant for questions.
_DEFAULTS = [
    (
        "policy-expense",
        "Policy & Expense",
        "Navigator Platform",
        "Checks an expense or policy question against bank policy. A person signs off on anything over "
        "the limit or that may break policy.",
        2,
        "Compliance, Wealth",
    ),
    (
        "credit-risk",
        "Credit Risk",
        "Navigator Platform",
        "Assesses a lending case against risk policy. A person signs off when the risk is elevated.",
        1,
        "Risk",
    ),
    (
        "credit-review",
        "Credit Review",
        "Navigator Platform",
        "Copies a business borrower's figures and loan limits out of its documents. Code checks them and does "
        "the maths, a person confirms them, and it never approves or declines a loan.",
        1,
        "Commercial Lending, Risk",
    ),
    (
        "credit-memo",
        "Credit Memo",
        "Navigator Platform",
        "Writes the first draft of a credit memo from a confirmed credit review. Code puts in the figures and "
        "leaves out a sentence without a source. A person writes the recommendation and a second one approves.",
        1,
        "Commercial Lending, Risk",
    ),
    (
        "notebook-assistant",
        "Notebook assistant",
        "Navigator Platform",
        "Answers notebook questions from the documents the user is allowed to see. It takes no decisions.",
        2,
        "",
    ),
]

# Shared names used before each agent had its own. Kept so old audit rows still have an owner.
_RETIRED = ("navigator-ui", "navigator-default")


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
    with session_factory() as s:
        s.execute(
            update(AgentRegistry).where(AgentRegistry.agent_id.in_(_RETIRED)).values(status="retired")
        )
        s.commit()


def list_registered(session_factory: sessionmaker) -> list[dict[str, Any]]:
    with session_factory() as s:
        rows = s.scalars(select(AgentRegistry).order_by(AgentRegistry.name)).all()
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
