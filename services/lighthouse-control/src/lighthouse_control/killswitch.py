"""Redis-backed agent kill switch.

The halt state lives in Redis because it must be shared across workers and
checked in sub-millisecond time, before any inference or tool call runs.
"""

from __future__ import annotations


class KillSwitch:
    def __init__(self, redis_client) -> None:
        self._r = redis_client

    @staticmethod
    def _key(agent_id: str) -> str:
        return f"killswitch:{agent_id}"

    def trip(self, agent_id: str, reason: str = "tripped") -> None:
        self._r.set(self._key(agent_id), reason or "tripped")

    def reset(self, agent_id: str) -> None:
        self._r.delete(self._key(agent_id))

    def is_tripped(self, agent_id: str) -> bool:
        return bool(self._r.exists(self._key(agent_id)))

    def reason(self, agent_id: str) -> str | None:
        return self._r.get(self._key(agent_id))
