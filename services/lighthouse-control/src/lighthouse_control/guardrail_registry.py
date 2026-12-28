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

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import sessionmaker

from .db import GuardrailRule as GuardrailRuleRow
from .guardrails import DEFAULT_RULES, GuardrailResult, Rule, rule_to_catalog, scan_input, scan_output

logger = logging.getLogger("lighthouse.guardrails")


def seed_guardrails(session_factory: sessionmaker) -> None:
    """Idempotently load the code defaults into the registry. Existing rows (and their enabled state)
    are left untouched, so a toggle by Compliance is never overwritten on restart."""
    for r in DEFAULT_RULES:
        with session_factory() as s:
            stmt = (
                pg_insert(GuardrailRuleRow)
                .values(
                    key=r.key,
                    name=r.name,
                    stage=r.stage,
                    action=r.action,
                    patterns=json.dumps(r.patterns),
                    entities=json.dumps(list(r.entities)),
                    reason=r.reason,
                    enabled=True,
                    version=1,
                )
                .on_conflict_do_nothing(index_elements=["key"])
            )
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
        self._active: list[Rule] = list(DEFAULT_RULES)
        self.reload()

    def reload(self) -> None:
        try:
            with self._sf() as s:
                rows = list(s.execute(select(GuardrailRuleRow)).scalars().all())
        except Exception:  # pragma: no cover - fail closed to the vetted defaults
            logger.exception("guardrail registry unreadable; falling back to code defaults")
            self._rows = []
            self._active = list(DEFAULT_RULES)
            return
        self._rows = rows
        # Fail closed: an empty registry runs the full code default set, never zero guards.
        self._active = [_row_to_rule(r) for r in rows if r.enabled] if rows else list(DEFAULT_RULES)

    def active(self) -> list[Rule]:
        return self._active

    def scan_input(self, text: str) -> GuardrailResult:
        return scan_input(text, self._active)

    def scan_output(self, text: str) -> GuardrailResult:
        return scan_output(text, self._active)

    def list_rules(self) -> list[dict]:
        """Every rule with its status, for the admin panel and the catalog. Falls back to the code
        defaults (shown as enabled) when the registry is empty."""
        if not self._rows:
            return [
                {**rule_to_catalog(r), "enabled": True, "version": 1,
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
