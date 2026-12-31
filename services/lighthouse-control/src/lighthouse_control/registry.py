"""OSFI E-23 model registry helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker

from .cards import CARDS
from .db import ModelRegistry

_DEFAULTS = [
    ("gpt-6-luna", "lighthouse-platform", 2, "The cheap model. Does every job unless a setting says otherwise"),
    ("gpt-6.1-terra", "lighthouse-platform", 2, "The stronger model, for a job where the cheap one is not enough"),
    ("text-embedding-3-small", "harbour-platform", 3, "Turns text into numbers, so Harbour can search by meaning"),
]


def register_model(
    session_factory: sessionmaker, model_id: str, owner: str, risk_tier: int, purpose: str
) -> None:
    with session_factory() as s:
        stmt = (
            pg_insert(ModelRegistry)
            .values(model_id=model_id, owner=owner, risk_tier=risk_tier, purpose=purpose)
            .on_conflict_do_nothing(index_elements=["model_id"])
        )
        s.execute(stmt)
        s.commit()


def seed_defaults(session_factory: sessionmaker) -> None:
    for model in _DEFAULTS:
        register_model(session_factory, *model)


def list_models(session_factory: sessionmaker) -> list[dict]:
    """The models we can use now. The evidence file also names the retired ones."""
    with session_factory() as s:
        rows = s.execute(select(ModelRegistry)).scalars().all()
    return [
        {"model_id": r.model_id, "owner": r.owner, "risk_tier": r.risk_tier, "purpose": r.purpose}
        for r in rows
        if not ((card := CARDS.get(r.model_id)) and card.retired_on)
    ]
