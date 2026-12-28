"""Durable state for paused agent runs.

A run waiting on a human can wait for days, so its paused graph lives in Postgres next to the run
record. It survives a restart and any worker can resume it.
"""

from __future__ import annotations

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy.orm import sessionmaker


def make_checkpointer(session_factory: sessionmaker) -> PostgresSaver:
    """Open a checkpointer on the same database as the session factory, creating its tables."""
    url = session_factory.kw["bind"].url.set(drivername="postgresql")
    pool = ConnectionPool(
        url.render_as_string(hide_password=False),
        min_size=0,
        max_size=5,
        check=ConnectionPool.check_connection,  # a dropped connection is replaced, not handed out
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        open=True,
    )
    saver = PostgresSaver(pool)
    saver.setup()
    return saver
