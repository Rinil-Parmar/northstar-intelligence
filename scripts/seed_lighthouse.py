"""Seed a handful of labelled sample inference rows into the Lighthouse audit log.

These give the control plane's Token Budget panel real-shaped numbers before a live model is wired.
Every row is an `allow` with a token count and is tagged `sample-...`, so it is easy to tell from real
traffic and easy to clear (re-running this script removes the old samples first). Once a real model
routes through Lighthouse, its own rows add on top and the panel shows true spend.

Run it against the same database your Lighthouse service uses, for example:

    PYTHONPATH=services/lighthouse-control/src \
        DATABASE_URL="postgresql+psycopg://northstar:northstar@localhost:55432/northstar" \
        uv run --project services/lighthouse-control python scripts/seed_lighthouse.py
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

from lighthouse_control.db import LhAuditLog, init_db, make_engine, make_session_factory
from sqlalchemy import delete

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg://northstar:northstar@localhost:55432/northstar"
)

# (agent_id, model_id, task, tokens, minutes_ago). Token counts are realistic per-request totals:
# cheap work on gpt-4o-mini, harder analysis on gpt-4o.
SAMPLES = [
    ("policy-expense", "gpt-4o-mini", "classification", 420, 2),
    ("policy-expense", "gpt-4o-mini", "extraction", 680, 7),
    ("credit-risk", "gpt-4o", "analysis", 2100, 12),
    ("notebook-assistant", "gpt-4o-mini", "summary", 540, 20),
    ("credit-risk", "gpt-4o", "discrepancy", 1850, 33),
    ("policy-expense", "gpt-4o-mini", "classification", 390, 41),
    ("notebook-assistant", "gpt-4o", "analysis", 2340, 55),
    ("policy-expense", "gpt-4o-mini", "extraction", 610, 68),
]


def main() -> None:
    engine = make_engine(DATABASE_URL)
    init_db(engine)
    session_factory = make_session_factory(engine)
    now = datetime.now(UTC)
    with session_factory() as s:
        # Idempotent: clear any previous samples so re-running does not pile up.
        s.execute(delete(LhAuditLog).where(LhAuditLog.trace_id.like("sample-%")))
        for agent, model, task, tokens, mins in SAMPLES:
            s.add(
                LhAuditLog(
                    trace_id=f"sample-{uuid.uuid4().hex}",
                    agent_id=agent,
                    model_id=model,
                    policy_decision="allow",
                    pii_redacted_count=0,
                    detail=f"sample inference (task={task})",
                    tokens=tokens,
                    created_at=now - timedelta(minutes=mins),
                )
            )
        s.commit()
    total = sum(t for _, _, _, t, _ in SAMPLES)
    print(f"Seeded {len(SAMPLES)} sample inference rows, {total} tokens. Re-run to refresh; they are tagged sample-*.")


if __name__ == "__main__":
    main()
