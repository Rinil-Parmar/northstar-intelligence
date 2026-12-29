"""The agent kill switch: Postgres holds the record, Redis is a fast copy of the stops.

Redis can only ever say "stopped". A miss there is always checked against Postgres, so an empty or
restarted Redis never brings a stopped agent back. If neither can answer, the agent counts as stopped.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from redis.exceptions import RedisError
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .audit import add_audit
from .db import ControlChange, KillSwitchState

logger = logging.getLogger("lighthouse.killswitch")

_UNREADABLE = "the kill switch state could not be read, so the agent is treated as stopped"


class KillSwitch:
    def __init__(self, redis_client, session_factory: sessionmaker) -> None:
        self._r = redis_client
        self._sf = session_factory

    @staticmethod
    def _key(agent_id: str) -> str:
        return f"killswitch:{agent_id}"

    def _save(
        self, s: Session, agent_id: str, tripped: bool, actor: str, reason: str, trace_id: str
    ) -> None:
        """Write the state and its audit row in one transaction, holding the agent's row until commit
        so a stop and a restart at the same moment cannot leave Redis and Postgres disagreeing."""
        values = {
            "tripped": tripped,
            "reason": reason,
            "changed_by": actor,
            "changed_at": datetime.now(UTC),
        }
        s.execute(
            insert(KillSwitchState)
            .values(agent_id=agent_id, **values)
            .on_conflict_do_update(index_elements=["agent_id"], set_=values)
        )
        verb = "stopped" if tripped else "restarted"
        add_audit(
            s,
            trace_id=trace_id,
            agent_id="control-plane",
            policy_decision="policy-change",
            detail=f"agent '{agent_id}' {verb} by {actor}: {reason}",
        )

    def trip(self, agent_id: str, *, actor: str, reason: str, trace_id: str) -> None:
        """Stop an agent now. A restart someone asked for earlier no longer counts: it was for the old stop."""
        with self._sf() as s:
            s.execute(
                update(ControlChange)
                .where(
                    ControlChange.kind == "agent",
                    ControlChange.target == agent_id,
                    ControlChange.status == "pending",
                )
                .values(status="rejected", decided_by=actor, decided_at=datetime.now(UTC))
            )
            self._save(s, agent_id, True, actor, reason, trace_id)
            try:
                self._r.set(self._key(agent_id), reason)
            except RedisError:
                # The stop still holds: every check falls through to Postgres.
                logger.warning("redis unavailable while stopping %s", agent_id)
            s.commit()

    def restart(self, s: Session, agent_id: str, *, actor: str, reason: str, trace_id: str) -> None:
        """Let a stopped agent run again. The caller commits. Only an approved change gets here (changes.py)."""
        self._save(s, agent_id, False, actor, reason, trace_id)
        # If this fails the change rolls back, so the agent stays stopped and the log says so.
        self._r.delete(self._key(agent_id))

    def is_tripped(self, agent_id: str) -> bool:
        try:
            if self._r.exists(self._key(agent_id)):
                return True
        except RedisError:
            logger.warning("redis unavailable, reading the kill switch from postgres")
        return self.state(agent_id)["tripped"]

    def state(self, agent_id: str) -> dict[str, Any]:
        try:
            cached = self._r.get(self._key(agent_id))
        except RedisError:
            cached = None
        try:
            with self._sf() as s:
                row = s.get(KillSwitchState, agent_id)
        except SQLAlchemyError:
            logger.exception("kill switch state unreadable for %s", agent_id)
            return self._state(agent_id, True, cached or _UNREADABLE)
        if row is not None and (row.tripped or cached is None):
            return self._state(agent_id, row.tripped, row.reason, row.changed_by, row.changed_at)
        return self._state(agent_id, cached is not None, cached)

    @staticmethod
    def _state(
        agent_id: str,
        tripped: bool,
        reason: str | None,
        changed_by: str | None = None,
        changed_at: datetime | None = None,
    ) -> dict[str, Any]:
        return {
            "agent_id": agent_id,
            "tripped": tripped,
            "reason": reason,
            "changed_by": changed_by,
            "changed_at": changed_at.isoformat() if changed_at else None,
        }
