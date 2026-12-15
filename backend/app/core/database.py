import logging
from collections.abc import Generator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings

logger = logging.getLogger(__name__)


class DatabaseUnavailableError(RuntimeError):
    """Raised when the database is not configured or cannot be reached."""

# Deterministic PostgreSQL constraint and index names for Alembic migrations.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def is_sqlite_url(url: str) -> bool:
    """Return True if the SQLAlchemy URL targets a SQLite backend."""
    try:
        return make_url(url).get_backend_name() == "sqlite"
    except ArgumentError:
        return url.strip().lower().startswith("sqlite")


def _attach_sqlite_foreign_keys(engine: Engine) -> None:
    """Ensure SQLite connections enforce foreign-key constraints."""

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn: Any, _record: Any) -> None:
        cursor = dbapi_conn.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


def create_configured_engine(raw_url: str, *, app_env: str = "development") -> Engine:
    """Create a dialect-aware SQLAlchemy Engine while preserving PostgreSQL defaults."""
    if is_sqlite_url(raw_url):
        if app_env == "production":
            raise ValueError("SQLite DATABASE_URL is only permitted in development, not production")

        engine_kwargs: dict[str, Any] = {
            "pool_pre_ping": True,
            "connect_args": {"check_same_thread": False, "timeout": 3},
        }
        try:
            parsed = make_url(raw_url)
            if parsed.database in (None, "", ":memory:"):
                engine_kwargs["poolclass"] = StaticPool
        except ArgumentError:
            pass

        engine = create_engine(raw_url, **engine_kwargs)
        if isinstance(engine, Engine):
            _attach_sqlite_foreign_keys(engine)
        return engine

    return create_engine(
        raw_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine | None:
    """Create the engine on first use. Returns None when DATABASE_URL is not configured."""
    if settings.database_url is None:
        return None
    return create_configured_engine(
        settings.database_url.get_secret_value(),
        app_env=settings.app_env,
    )


def get_session_factory() -> sessionmaker[Session] | None:
    """Return a SQLAlchemy Session factory bound to the configured engine, or None."""
    engine = get_engine()
    if engine is None:
        return None
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    factory = get_session_factory()
    if factory is None:
        raise DatabaseUnavailableError("Database is not configured")
    with factory() as session:
        yield session


def database_is_up() -> bool:
    try:
        engine = get_engine()
        if engine is None:
            logger.warning("Database check skipped: DATABASE_URL is not set")
            return False
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError as exc:
        logger.warning("Database check failed: %s", type(exc).__name__)
        return False
