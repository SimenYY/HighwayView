import os

from sqlalchemy import text, event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from pathlib import Path
from HighwayView.settings import settings


async def create_database() -> None:
    """Create a database."""

async def drop_database() -> None:
    """Drop current database."""
    if settings.db_file.exists():
        Path(settings.db_file).unlink()


def configure_sqlite_for_performance(engine: AsyncEngine) -> None:
    """Configure SQLite for high-concurrency IoT workload.

    Optimizations:
    - WAL mode: allows concurrent reads while writing
    - NORMAL synchronous: balance between safety and speed
    - cache_size: 100MB cache for frequently accessed data
    - temp_store: memory for faster temp operations
    - mmap_size: 256MB memory-mapped I/O for large datasets

    These settings allow SQLite to handle 1000+ devices with:
    - ~10 batch writes/sec instead of 1000 individual writes/sec
    - Concurrent reads during writes (WAL mode)
    - Reduced disk I/O with larger cache
    """
    if "sqlite" not in str(engine.url):
        return

    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA cache_size=-100000")  # 100MB
        cursor.execute("PRAGMA temp_store=MEMORY")
        cursor.execute("PRAGMA mmap_size=268435456")  # 256MB
        cursor.execute("PRAGMA busy_timeout=5000")  # 5s wait for lock
        cursor.close()
