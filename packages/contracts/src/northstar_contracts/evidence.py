"""What Harbour and Navigator tell Lighthouse for the OSFI E-23 evidence file.

Counts and log checks only. Names of clients, documents or pages never go into it, because the file is made to
be handed to someone outside.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from pydantic import BaseModel


class LogCheck(BaseModel):
    """One sealed log, read from start to end."""

    name: str
    intact: bool
    records: int
    problem: str | None = None


class EvidenceCount(BaseModel):
    label: str
    count: int


class PillarEvidence(BaseModel):
    logs: list[LogCheck]
    counts: list[EvidenceCount]


def whole_days(since: date, until: date) -> tuple[datetime, datetime]:
    """From the start of the first day up to, and not including, the day after the last one. In UTC."""
    return (
        datetime.combine(since, time.min, UTC),
        datetime.combine(until + timedelta(days=1), time.min, UTC),
    )
