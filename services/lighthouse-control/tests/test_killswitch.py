from __future__ import annotations

from lighthouse_control.killswitch import KillSwitch


def test_trip_reset_cycle(redis_client):
    ks = KillSwitch(redis_client)
    assert not ks.is_tripped("agent-1")
    ks.trip("agent-1", "runaway loop")
    assert ks.is_tripped("agent-1")
    assert ks.reason("agent-1") == "runaway loop"
    ks.reset("agent-1")
    assert not ks.is_tripped("agent-1")
