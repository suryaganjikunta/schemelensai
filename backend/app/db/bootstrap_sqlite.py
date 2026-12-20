"""Explicit, development-only SQLite bootstrap and idempotent seeding command.

Usage (from backend/):
    python -m app.db.bootstrap_sqlite
"""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import create_configured_engine
from app.db.seed import SeedSummary, seed_database
from app.models import Base

logger = logging.getLogger(__name__)

DEFAULT_SQLITE_PATH = Path(__file__).resolve().parents[2] / ".local_dev.db"
SQLITE_HEADER = b"SQLite format 3\x00"


def _ensure_sqlite_additive_columns(engine) -> None:
    """Safely add nullable R3 columns on pre-existing dev SQLite databases."""
    with engine.begin() as conn:
        table_exists = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='schemes'")
        ).fetchone()
        if table_exists is None:
            return
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(schemes)")).fetchall()}
        if "application_process" not in cols:
            conn.execute(text("ALTER TABLE schemes ADD COLUMN application_process JSON"))
        if "application_url" not in cols:
            conn.execute(text("ALTER TABLE schemes ADD COLUMN application_url VARCHAR(500)"))


@dataclass(frozen=True)
class BootstrapResult:
    """Summary returned by bootstrapping a local development SQLite database."""

    db_path: Path
    database_url: str
    existed: bool
    summary: SeedSummary


def sqlite_url_for_path(db_path: Path) -> str:
    """Build a SQLAlchemy sqlite+pysqlite URL for an absolute or relative filesystem path."""
    resolved = db_path.resolve()
    return f"sqlite+pysqlite:///{resolved.as_posix()}"


def bootstrap_sqlite_database(
    db_path: Path = DEFAULT_SQLITE_PATH,
    *,
    app_env: str | None = None,
) -> BootstrapResult:
    """Create missing tables and idempotently seed a local SQLite dev database.

    Never permitted when APP_ENV=production, and never overwrites non-SQLite files or
    existing user tables.
    """
    effective_env = app_env if app_env is not None else settings.app_env
    if effective_env == "production":
        raise RuntimeError("SQLite bootstrap is permitted in development only (APP_ENV=development).")

    resolved = db_path.resolve()
    if resolved.exists():
        if resolved.is_dir():
            raise ValueError(f"Refusing to overwrite directory: {resolved}")
        if resolved.stat().st_size > 0:
            with resolved.open("rb") as fh:
                header = fh.read(len(SQLITE_HEADER))
            if header != SQLITE_HEADER:
                raise ValueError("Existing file is not a valid SQLite 3 database; refusing to overwrite.")
        existed = True
    else:
        resolved.parent.mkdir(parents=True, exist_ok=True)
        existed = False

    db_url = sqlite_url_for_path(resolved)
    engine = create_configured_engine(db_url, app_env="development")
    try:
        _ensure_sqlite_additive_columns(engine)
        Base.metadata.create_all(engine, checkfirst=True)
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with factory() as session:
            summary = seed_database(session)
    finally:
        engine.dispose()

    return BootstrapResult(
        db_path=resolved,
        database_url=db_url,
        existed=existed,
        summary=summary,
    )


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Initialize and idempotently seed a development-only SQLite database."
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_SQLITE_PATH,
        help=f"Target SQLite database file path (default: {DEFAULT_SQLITE_PATH})",
    )
    args = parser.parse_args(argv)

    try:
        result = bootstrap_sqlite_database(args.db_path)
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc

    action = "Preserved existing database and ran idempotent seed" if result.existed else "Initialized and seeded"
    logger.info("%s at %s", action, result.db_path)
    logger.info(
        "Seed complete: %d categories, %d schemes, %d sources, %d rules, %d documents.",
        result.summary.categories,
        result.summary.schemes,
        result.summary.sources,
        result.summary.eligibility_rules,
        result.summary.required_documents,
    )
    logger.info(
        'PowerShell example:\n  $env:DATABASE_URL = "%s"\n  .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000',
        result.database_url,
    )


if __name__ == "__main__":
    main()
