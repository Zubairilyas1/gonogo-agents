"""Engine for the agentops database. One engine per process (same pattern as the gateway)."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

# Without this a connect to an unreachable host (or one a NetworkPolicy silently
# drops) can hang forever, freezing readiness probes.
CONNECT_TIMEOUT_S = 3


@lru_cache
def get_engine(database_url: str) -> Engine:
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_S},
    )


def ping(engine: Engine) -> bool:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return True
