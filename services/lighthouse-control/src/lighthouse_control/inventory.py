"""Models and agents in one list, with what the registries and the cards say about each."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cards import CARDS, Card, fingerprint
from .db import AgentRegistry, ModelRegistry


@dataclass(frozen=True)
class Item:
    id: str
    kind: str  # model | agent
    name: str
    owner: str
    purpose: str
    risk_tier: int
    retired: bool
    card: Card | None

    @property
    def fingerprint(self) -> str:
        return fingerprint(self.card, self.owner, self.purpose, self.risk_tier)


def inventory(s: Session) -> dict[str, Item]:
    """Highest risk first, agents before models, retired ones last."""
    items = [
        Item(a.agent_id, "agent", a.name, a.owner, a.purpose, a.risk_tier, a.status == "retired", CARDS.get(a.agent_id))
        for a in s.scalars(select(AgentRegistry))
    ] + [
        Item(m.model_id, "model", m.model_id, m.owner, m.purpose, m.risk_tier, bool(card and card.retired_on), card)
        for m in s.scalars(select(ModelRegistry))
        for card in [CARDS.get(m.model_id)]
    ]
    items.sort(key=lambda i: (i.retired, i.kind, i.risk_tier, i.name))
    return {i.id: i for i in items}
