"""Test setup.

Points the app at a throwaway SQLite file (instead of the real Postgres
container) BEFORE any `app.*` module is imported, since `app.config.Settings`
reads `DATABASE_URL` at class-definition time and `app.database` opens the
engine at import time. A file (not `:memory:`) is used so that every fresh
`SessionLocal()` call — which is how `app/agent/tools.py` opens connections —
sees the same data instead of a brand-new empty in-memory DB each time.
"""
import os
import sys
import tempfile

_TEST_DB_FD, _TEST_DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_TEST_DB_FD)
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ.setdefault("OPENAI_API_KEY", "")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest  # noqa: E402

from app.database import Base, engine, SessionLocal  # noqa: E402
from app import models  # noqa: E402,F401


@pytest.fixture(scope="session", autouse=True)
def _create_tables():
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    try:
        os.remove(_TEST_DB_PATH)
    except OSError:
        pass


@pytest.fixture()
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def _no_redis(monkeypatch):
    """Redis is a cache in front of get_trip_details/check_payment, not the
    thing under test, and there's no live Redis in the test environment —
    stub it out to a no-op cache (always a miss) rather than requiring a
    real Redis server just to exercise DB lookup logic. Mirrors how LLM
    calls get mocked out for tests that aren't about the LLM itself.

    app/agent/tools.py does `from app.redis_client import cache_get_json,
    cache_set_json`, which binds those names directly into tools.py's own
    namespace — patching app.redis_client's copies wouldn't affect that
    binding, so both modules' references are patched here.
    """
    import app.redis_client as redis_client
    import app.agent.tools as tools

    noop_get = lambda key: None
    noop_set = lambda key, value, ttl_seconds=None: None

    monkeypatch.setattr(redis_client, "cache_get_json", noop_get)
    monkeypatch.setattr(redis_client, "cache_set_json", noop_set)
    monkeypatch.setattr(tools, "cache_get_json", noop_get)
    monkeypatch.setattr(tools, "cache_set_json", noop_set)
