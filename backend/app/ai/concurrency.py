"""Per-model concurrency limit shared by all worker processes (ai-models.md §6).

A Valkey sorted set holds one member per in-flight call, scored by its lease expiry, so a crashed
worker can't hold a slot forever. Local models (Ollama) serve one request at a time; without this
limit several workers would queue requests inside Ollama and time out.
"""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

import redis

from app.logs import get_logger
from app.settings import get_settings

log = get_logger(__name__)

_ACQUIRE = """
local key, now, limit, lease, member = KEYS[1], tonumber(ARGV[1]), tonumber(ARGV[2]), tonumber(ARGV[3]), ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, '-inf', now)
if redis.call('ZCARD', key) < limit then
  redis.call('ZADD', key, now + lease, member)
  redis.call('EXPIRE', key, math.ceil(lease) + 60)
  return 1
end
return 0
"""


@lru_cache
def _client() -> redis.Redis:
    return redis.Redis.from_url(get_settings().valkey_url, socket_timeout=2, socket_connect_timeout=2)


@contextmanager
def model_slot(model_key: str, limit: int, lease_s: float, wait_s: float = 3600) -> Iterator[None]:
    """Hold one of `limit` slots for `model_key` while the block runs."""
    key, member = f"rfpw:ai-slot:{model_key}", uuid.uuid4().hex
    try:
        acquire = _client().register_script(_ACQUIRE)
        deadline = time.monotonic() + wait_s
        while not acquire(keys=[key], args=[time.time(), limit, lease_s, member]):
            if time.monotonic() > deadline:
                raise TimeoutError(f"Waited {wait_s:.0f}s for a free slot on model '{model_key}'")
            time.sleep(0.5)
        held = True
    except redis.RedisError as exc:  # broker down: run without the cross-process limit rather than fail
        log.warning("ai.slot_unavailable", model=model_key, error=str(exc))
        held = False
    try:
        yield
    finally:
        if held:
            try:
                _client().zrem(key, member)
            except redis.RedisError:
                pass
