"""PostgreSQL session advisory locks for singleton background processes."""
from contextlib import contextmanager
from hashlib import sha256
import logging
import time

from sqlalchemy import create_engine, text

from app.core.config import get_settings

log = logging.getLogger(__name__)


def _lock_key(name: str) -> int:
    """Stable signed 64-bit key, independent of Python randomized hash()."""
    return int.from_bytes(sha256(name.encode("utf-8")).digest()[:8], "big", signed=True)


@contextmanager
def process_lock(name: str):
    """Hold a PostgreSQL advisory lock; callers must keep checking the connection."""
    url = get_settings().database_url.get_secret_value()
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    engine = create_engine(url, pool_pre_ping=True, pool_size=1, max_overflow=0)
    connection = None
    acquired = False
    key = _lock_key(name)
    try:
        while True:
            connection = engine.connect()
            acquired = bool(connection.scalar(
                text("SELECT pg_try_advisory_lock(:lock_key)"), {"lock_key": key}
            ))
            if acquired:
                break
            connection.close()
            connection = None
            log.info("Process %s is waiting for the previous replica to release its lock", name)
            time.sleep(3)
        log.info("Acquired singleton process lock: %s", name)
        yield connection
    finally:
        if connection is not None:
            if acquired:
                try:
                    connection.execute(
                        text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": key}
                    )
                except Exception:
                    log.warning("Could not release process lock %s; connection may be lost", name)
            connection.close()
        engine.dispose(close=True)
