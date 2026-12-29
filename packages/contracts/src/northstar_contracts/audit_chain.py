"""Makes an audit table show when someone has tampered with it. Harbour and Lighthouse each seal their own.

Every record carries a keyed hash of itself and of the record before it, so changing, adding or removing one
breaks every hash after it. A separate head row counts the records and signs the last hash, which is what
shows that records were cut from the end. The key lives outside the database, so write access to the
database alone is not enough to repair the chain.

What this cannot catch: someone who restores an older copy of the whole table together with its head, or who
also holds the key. Each new hash is written to the service log too, so there is a second copy to compare.

Needs SQLAlchemy, which every service that keeps an audit table already has.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DDL, func, insert, select, update
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.engine import Engine, Row
from sqlalchemy.orm import Session, sessionmaker

from .identity import secret_from_env

logger = logging.getLogger("northstar.audit")

_DEV_KEY = "dev-insecure-audit-key"
_HEAD_ID = 1

_PROTECT = (
    """
    CREATE OR REPLACE FUNCTION %(table)s_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'audit records cannot be changed or deleted'; END $$
    """,
    """
    CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON %(table)s
    FOR EACH ROW EXECUTE FUNCTION %(table)s_append_only()
    """,
)


def audit_key() -> str:
    return secret_from_env("NORTHSTAR_AUDIT_KEY", _DEV_KEY)


def _plain(value: Any) -> Any:
    """The same text for a value before it is saved and after it is read back."""
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat()
    if isinstance(value, int | float):
        return float(value)
    return value


class AuditChain:
    def __init__(self, record: type, head: type, fields: tuple[str, ...]) -> None:
        """`fields` is the fixed list of columns the hash covers. Never reorder it or add to it: that would
        make every existing record look altered."""
        self._record = record
        self._head = head
        self._fields = fields
        self._table = record.__tablename__

    def _hmac(self, *parts: Any) -> str:
        body = json.dumps([_plain(p) for p in parts]).encode()
        return hmac.new(audit_key().encode(), body, hashlib.sha256).hexdigest()

    def _hash(self, previous: str, row: Any) -> str:
        return self._hmac(previous, *(getattr(row, f) for f in self._fields))

    def _sign_head(self, rows: int, last_hash: str) -> str:
        return self._hmac(self._table, rows, last_hash)

    def _lock_table(self, s: Session) -> None:
        """For the rare moments without a head row to lock: the first start, and after someone removed it."""
        s.execute(select(func.pg_advisory_xact_lock(func.hashtext(self._table))))

    def _next(self, s: Session) -> Row | None:
        """Lock the head until commit, so records are written one at a time, and take the next record id.

        The id is drawn after the lock is held (hence the materialized step), so ids follow the chain.
        """
        head = select(self._head.rows, self._head.last_hash).where(self._head.id == _HEAD_ID).with_for_update()
        head = head.cte("head").prefix_with("MATERIALIZED")
        return s.execute(select(head.c.rows, head.c.last_hash, self._next_id().label("row_id"))).one_or_none()

    def _next_id(self) -> Any:
        return func.nextval(func.pg_get_serial_sequence(self._table, "id"))

    def append(self, s: Session, row: Any) -> None:
        """Seal the record and save it. The caller commits. Take any other locks before this one.

        Every writer waits for the lock, so this makes as few trips to the database as it can.
        """
        head = self._next(s)
        if head is None:
            self._lock_table(s)
            head = self._next(s)
        if head is not None:
            previous, row.id = head.last_hash, head.row_id
        else:  # someone removed the head. Keep recording; verify() reports it.
            previous = s.scalar(select(self._record.hash).order_by(self._record.id.desc()).limit(1)) or ""
            row.id = s.scalar(select(self._next_id()))
        row.created_at = datetime.now(UTC)
        row.hash = self._hash(previous, row)
        save = insert(self._record).values(hash=row.hash, **{f: getattr(row, f) for f in self._fields})
        if head is not None:
            rows = head.rows + 1
            seal = update(self._head).where(self._head.id == _HEAD_ID)
            seal = seal.values(rows=rows, last_hash=row.hash, signature=self._sign_head(rows, row.hash))
            save = save.add_cte(seal.cte("seal"))
        s.execute(save, execution_options={"synchronize_session": False})
        logger.info("audit record sealed: table=%s id=%s hash=%s", self._table, row.id, row.hash)

    def install(self, engine: Engine, note: Callable[[int], Any]) -> None:
        """Seal the records that existed before this feature, once, then let the database refuse changes.

        `note` builds the record that says so, given how many were sealed. It is on the log on purpose:
        wiping every hash and restarting would also land here, and it must not pass quietly.
        """
        audit_key()  # a default key stops a production service here, before it serves anything
        table = self._record.__table__
        with Session(engine) as s:
            self._lock_table(s)
            s.execute(DDL("ALTER TABLE %(table)s ADD COLUMN IF NOT EXISTS hash VARCHAR(64)").against(table))
            s.execute(DDL("DROP TRIGGER IF EXISTS append_only ON %(table)s").against(table))
            sealed = s.scalar(select(func.count()).where(self._record.hash.is_not(None)))
            if s.get(self._head, _HEAD_ID) is None and not sealed:
                rows, last = 0, ""
                for row in s.scalars(select(self._record).order_by(self._record.id)).all():
                    last = self._hash(last, row)
                    s.execute(update(self._record).where(self._record.id == row.id).values(hash=last))
                    rows += 1
                s.add(self._head(id=_HEAD_ID, rows=rows, last_hash=last, signature=self._sign_head(rows, last)))
                s.flush()
                if rows:
                    self.append(s, note(rows))
            for statement in _PROTECT:
                s.execute(DDL(statement).against(table))
            s.commit()

    def traces(self, session_factory: sessionmaker, limit: int = 500) -> list[dict[str, Any]]:
        """The newest requests on the log, one entry each, with every decision made along the way in order.
        For the audit tables, whose records carry a trace_id and a policy_decision."""
        r = self._record
        last = func.max(r.id)
        stmt = (
            select(
                r.trace_id,
                func.count().label("steps"),
                func.max(r.created_at).label("last_at"),
                func.array_agg(aggregate_order_by(r.policy_decision, r.id)).label("decisions"),
            )
            .group_by(r.trace_id)
            .order_by(last.desc())
            .limit(limit)
        )
        with session_factory() as s:
            return [
                {"trace_id": t, "steps": n, "last_at": at.isoformat(), "decisions": list(decisions)}
                for t, n, at, decisions in s.execute(stmt)
            ]

    def verify(self, session_factory: sessionmaker) -> dict[str, Any]:
        """Read the whole table and say whether it is intact, and if not, where it first goes wrong."""

        def result(rows: int, problem: str | None = None, row_id: int | None = None) -> dict[str, Any]:
            if problem:
                logger.error("audit check failed: table=%s id=%s %s", self._table, row_id, problem)
            return {"intact": problem is None, "records": rows, "problem": problem, "record_id": row_id}

        with session_factory() as s:
            # One snapshot, so records written while this runs are not mistaken for a problem.
            s.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            head = s.get(self._head, _HEAD_ID)
            previous, rows = "", 0
            stmt = select(self._record).order_by(self._record.id).execution_options(yield_per=1000)
            for row in s.scalars(stmt):
                if not hmac.compare_digest(row.hash or "", self._hash(previous, row)):
                    problem = f"Record {row.id} was changed, or a record just before it was added or removed."
                    return result(rows, problem, row.id)
                previous = row.hash
                rows += 1
            if head is None:
                return result(rows, "The seal on the log is missing.")
            if not hmac.compare_digest(head.signature, self._sign_head(head.rows, head.last_hash)):
                return result(rows, "The seal on the log was changed.")
            if (head.rows, head.last_hash) != (rows, previous):
                return result(rows, "Records were removed from the end of the log.")
            return result(rows)
