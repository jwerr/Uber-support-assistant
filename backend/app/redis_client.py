import json
from functools import lru_cache
from typing import Optional

import redis

from app.config import get_settings

settings = get_settings()


@lru_cache
def get_redis() -> redis.Redis:
    return redis.from_url(settings.redis_url, decode_responses=True)


def cache_get_json(key: str) -> Optional[dict]:
    r = get_redis()
    raw = r.get(key)
    return json.loads(raw) if raw else None


def cache_set_json(key: str, value: dict, ttl_seconds: Optional[int] = None) -> None:
    r = get_redis()
    r.set(key, json.dumps(value), ex=ttl_seconds or settings.trip_cache_ttl_seconds)


def cache_invalidate(key: str) -> None:
    get_redis().delete(key)
