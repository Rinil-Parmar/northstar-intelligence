"""A rate limit per minute, for an agent or a person, backed by a Redis counter.

Operational throttle, not a governance decision: it is logged, not written to the audit log, and if
Redis is unreachable it fails open so a limiter outage never takes the platform down. The hard spend
cap (the token budget) is enforced separately in Postgres and fails closed.
"""

from __future__ import annotations

import logging
import time

from redis.exceptions import RedisError

logger = logging.getLogger("lighthouse.ratelimit")


def within_rate(redis_client, caller: str, limit_per_min: int) -> bool:
    """True if this request is allowed. `caller` is what is counted, like "agent:credit-risk".

    A minute-bucketed INCR with a 60s expiry.
    """
    if limit_per_min <= 0:
        return True
    bucket = int(time.time() // 60)
    key = f"ratelimit:{caller}:{bucket}"
    try:
        count = redis_client.incr(key)
        if count == 1:
            redis_client.expire(key, 60)
        return int(count) <= limit_per_min
    except RedisError:
        logger.warning("rate limiter unavailable; allowing request for %s", caller)
        return True
