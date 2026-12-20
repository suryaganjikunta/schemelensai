r"""Safe CLI setup command to create an initial ADMIN user from environment variables.

Usage (from backend/):
    $env:INITIAL_ADMIN_USERNAME="scheme_admin"
    $env:INITIAL_ADMIN_EMAIL="admin@example.gov.in"
    $env:INITIAL_ADMIN_PASSWORD="..."
    .\.venv\Scripts\python.exe -m app.db.create_admin
"""

from __future__ import annotations

import argparse
import getpass
import os
import re
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.database import create_configured_engine
from app.db.bootstrap_sqlite import sqlite_url_for_path
from app.models import Base, User, UserRole
from app.security.audit import record_security_audit
from app.security.passwords import hash_password, validate_password_strength

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")


def create_initial_admin(
    session: Session,
    *,
    username: str,
    email: str,
    password: str,
    full_name: str | None = None,
) -> User:
    """Validate and insert an ADMIN user cleanly without hardcoding credentials."""
    clean_username = username.strip().lower()
    clean_email = email.strip().lower()

    if not _USERNAME_RE.fullmatch(clean_username):
        raise ValueError("Admin username must be 3–32 characters (letters, digits, ., _, -).")
    if not _EMAIL_RE.fullmatch(clean_email):
        raise ValueError("Admin email address format is invalid.")
    validate_password_strength(password)

    existing = session.scalar(
        select(User).where(or_(User.username == clean_username, User.email == clean_email))
    )
    if existing is not None:
        raise ValueError("An account with that username or email already exists.")

    admin = User(
        username=clean_username,
        email=clean_email,
        full_name=" ".join(full_name.split()) if full_name else None,
        password_hash=hash_password(password),
        role=UserRole.ADMIN,
        is_active=True,
    )
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return admin


def promote_user_to_admin(session: Session, identifier: str) -> User:
    """Promote an existing local account (by username or email) to active ADMIN with audit logging."""
    clean_id = identifier.strip().lower()
    if not clean_id:
        raise ValueError("Please provide a non-empty username or email to promote.")

    user = session.scalar(
        select(User).where(or_(User.username == clean_id, User.email == clean_id))
    )
    if user is None:
        raise LookupError(f"No user account found matching '{clean_id}'.")

    previous_role = user.role.value
    user.role = UserRole.ADMIN
    user.is_active = True
    record_security_audit(
        session,
        action="CLI_PROMOTE_ADMIN",
        target_resource=f"user:{user.id}",
        success=True,
        actor_id=user.id,
        actor_role="ADMIN",
        metadata={"previous_role": previous_role, "new_role": "ADMIN"},
    )
    session.commit()
    session.refresh(user)
    return user


def _resolve_db_url(sqlite_path: Path | None) -> str:
    db_url: str | None = None
    if sqlite_path is not None:
        if settings.app_env == "production":
            raise SystemExit("SQLite paths are disallowed in production.")
        db_url = sqlite_url_for_path(sqlite_path)
    elif settings.database_url is not None:
        db_url = settings.database_url.get_secret_value()

    if not db_url:
        raise SystemExit(
            "DATABASE_URL is not configured (or pass --sqlite-path in development)."
        )
    return db_url


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Create, list, or promote ADMIN accounts safely (no hardcoded passwords)."
    )
    parser.add_argument("--username", default=os.environ.get("INITIAL_ADMIN_USERNAME", ""))
    parser.add_argument("--email", default=os.environ.get("INITIAL_ADMIN_EMAIL", ""))
    parser.add_argument("--full-name", default=os.environ.get("INITIAL_ADMIN_FULL_NAME"))
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=None,
        help="Optional local development SQLite path when DATABASE_URL is not set.",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Development-only interactive prompt for username, email, and hidden password.",
    )
    parser.add_argument(
        "--list-admins",
        action="store_true",
        help="List existing ADMIN accounts (username, email, is_active — never hashes).",
    )
    parser.add_argument(
        "--promote",
        default=None,
        help="Development-only: promote an existing local user (by username or email) to ADMIN.",
    )
    args = parser.parse_args(argv)

    if args.list_admins:
        db_url = _resolve_db_url(args.sqlite_path)
        engine = create_configured_engine(db_url, app_env=settings.app_env)
        try:
            Base.metadata.create_all(engine, checkfirst=True)
            factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
            with factory() as session:
                admins = list(
                    session.scalars(
                        select(User).where(User.role == UserRole.ADMIN).order_by(User.username.asc())
                    ).all()
                )
                if not admins:
                    print("No ADMIN accounts exist in this database.")
                else:
                    print(f"Found {len(admins)} ADMIN account(s):")
                    for admin in admins:
                        print(f"  - {admin.username} ({admin.email}) active={admin.is_active}")
        finally:
            engine.dispose()
        return

    if args.promote is not None:
        if settings.app_env == "production":
            raise SystemExit("CLI admin promotion is refused when APP_ENV=production.")
        db_url = _resolve_db_url(args.sqlite_path)
        engine = create_configured_engine(db_url, app_env=settings.app_env)
        try:
            Base.metadata.create_all(engine, checkfirst=True)
            factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
            with factory() as session:
                try:
                    promoted = promote_user_to_admin(session, args.promote)
                except (LookupError, ValueError) as exc:
                    raise SystemExit(str(exc)) from exc
                print(
                    f"Promoted account '{promoted.username}' ({promoted.email}) to ADMIN (active={promoted.is_active})"
                )
        finally:
            engine.dispose()
        return

    username = args.username
    email = args.email
    password = os.environ.get("INITIAL_ADMIN_PASSWORD", "")

    if args.interactive:
        if settings.app_env == "production":
            raise SystemExit("Interactive admin bootstrap is refused when APP_ENV=production.")
        if not username:
            username = input("Admin username: ").strip()
        if not email:
            email = input("Admin email: ").strip()
        if not password:
            pw1 = getpass.getpass("Admin password (hidden, min 10 chars with upper/lower/digit): ")
            pw2 = getpass.getpass("Confirm admin password: ")
            if pw1 != pw2:
                raise SystemExit("Passwords do not match. Aborting without creating account.")
            password = pw1

    if not username or not email or not password:
        raise SystemExit(
            "Missing required credentials: set INITIAL_ADMIN_USERNAME, INITIAL_ADMIN_EMAIL, "
            "and INITIAL_ADMIN_PASSWORD in the environment (or use --interactive in development)."
        )

    db_url = _resolve_db_url(args.sqlite_path)

    engine = create_configured_engine(db_url, app_env=settings.app_env)
    try:
        Base.metadata.create_all(engine, checkfirst=True)
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with factory() as session:
            admin = create_initial_admin(
                session,
                username=username,
                email=email,
                password=password,
                full_name=args.full_name,
            )
            print(f"Created ADMIN account '{admin.username}' ({admin.email}) id={admin.id}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
