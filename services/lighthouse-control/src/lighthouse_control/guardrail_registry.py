"""The guardrail registry: guardrails as data, owned by Compliance (T-020).

The code defines a vetted default rule set (guardrails.DEFAULT_RULES). This module seeds those into the
`guardrail_rule` table and then serves the *enabled* rows to the live scanner, so a control can be turned
on or off without a code change or a deploy. Every change bumps the rule's version and records who made
it, and the inference path audits it.

Fail closed: if the table is empty or cannot be read, the registry serves the code defaults, so a missing
or unreachable registry never silently drops the guards.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from northstar_contracts.pii import mask_pii
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker

from .db import GuardrailRule as GuardrailRuleRow
from .guardrails import (
    DEFAULT_RULES,
    GuardrailResult,
    Rule,
    default_active,
    rule_to_catalog,
    scan_document,
    scan_input,
    scan_output,
)

logger = logging.getLogger("lighthouse.guardrails")


def seed_guardrails(session_factory: sessionmaker) -> None:
    """Load the code defaults into the registry. When a release changes a rule, its row is updated too and
    gets a new version. Whether it is on or off stays as Compliance left it."""
    row = GuardrailRuleRow
    for r in DEFAULT_RULES:
        rule = {
            "name": r.name,
            "stage": r.stage,
            "action": r.action,
            "patterns": json.dumps(r.patterns),
            "entities": json.dumps(list(r.entities)),
            "reason": r.reason,
        }
        stmt = pg_insert(row).values(key=r.key, enabled=r.on_by_default, version=1, **rule)
        stmt = stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={
                **rule,
                "version": row.version + 1,
                "updated_by": "a platform release",
                "updated_at": datetime.now(tz=UTC),
            },
            where=or_(*(getattr(row, name).is_distinct_from(value) for name, value in rule.items())),
        )
        with session_factory() as s:
            s.execute(stmt)
            s.commit()


def _row_to_rule(row: GuardrailRuleRow) -> Rule:
    return Rule(
        key=row.key,
        name=row.name,
        stage=row.stage,
        action=row.action,
        patterns=json.loads(row.patterns),
        reason=row.reason,
        entities=json.loads(row.entities or "[]"),
    )


def _row_to_dict(row: GuardrailRuleRow) -> dict:
    d = rule_to_catalog(_row_to_rule(row))
    d.update(
        enabled=row.enabled,
        version=row.version,
        updated_by=row.updated_by,
        updated_at=row.updated_at.isoformat() if row.updated_at else None,
        note=row.note,
    )
    return d


class GuardrailRegistry:
    """Holds the active (enabled) rule set in memory and reloads it when a rule changes, so the hot
    inference path never hits the database per request."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._sf = session_factory
        self._rows: list[GuardrailRuleRow] = []
        self._active: list[Rule] = default_active()
        self.reload()

    def reload(self) -> None:
        try:
            with self._sf() as s:
                rows = list(s.execute(select(GuardrailRuleRow)).scalars().all())
        except Exception:  # pragma: no cover - fail closed to the vetted defaults
            logger.exception("guardrail registry unreadable; falling back to code defaults")
            self._rows = []
            self._active = default_active()
            return
        self._rows = rows
        # Fail closed: an empty registry runs the full code default set, never zero guards.
        self._active = [_row_to_rule(r) for r in rows if r.enabled] if rows else default_active()

    def active(self) -> list[Rule]:
        return self._active

    def is_on(self, key: str) -> bool:
        return any(r.key == key for r in self._active)

    def scan_input(self, text: str, question: str | None = None) -> GuardrailResult:
        return scan_input(text, self._active, question)

    def scan_document(self, text: str) -> GuardrailResult:
        return scan_document(text, self._active)

    def mask(self, text: str) -> tuple[str, int]:
        """The text as a model may see it, and how many private values were replaced."""
        return mask_pii(text) if self.is_on("pii_input") else (text, 0)

    def scan_output(self, text: str) -> GuardrailResult:
        return scan_output(text, self._active)

    def list_rules(self) -> list[dict]:
        """Every rule with its status, for the admin panel and the catalog. Falls back to the code
        defaults (shown as enabled) when the registry is empty."""
        if not self._rows:
            return [
                {**rule_to_catalog(r), "enabled": r.on_by_default, "version": 1,
                 "updated_by": None, "updated_at": None, "note": None}
                for r in DEFAULT_RULES
            ]
        return [_row_to_dict(r) for r in self._rows]

    def get(self, key: str) -> dict | None:
        for d in self.list_rules():
            if d["key"] == key:
                return d
        return None

    def set_enabled(self, key: str, enabled: bool, actor: str, note: str | None) -> dict | None:
        """Enable or disable a guard. Bumps the version and stamps who changed it; returns the updated
        rule, or None if the key is unknown. Reloads the active set so the change takes effect at once."""
        with self._sf() as s:
            row = s.get(GuardrailRuleRow, key)
            if row is None:
                return None
            row.enabled = enabled
            row.version += 1
            row.updated_by = actor
            row.updated_at = datetime.now(tz=UTC)
            row.note = note
            s.commit()
        self.reload()
        return self.get(key)
