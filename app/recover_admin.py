"""Owner-controlled CLI password recovery for Baripada Car Spa administrators.

Usage (from trusted server or local project shell):
    .venv/bin/python -m app.recover_admin
    .venv/bin/python -m app.recover_admin --email admin@example.com
"""

from __future__ import annotations

import argparse
import getpass
import sys
from typing import Callable, Optional
from urllib.parse import urlsplit

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, engine, ensure_schema_ready
from app.models import Administrator
from app.security import hash_password, validate_new_password_policy


class AdminRecoveryError(Exception):
    """Raised when CLI administrator recovery cannot safely proceed."""


def sanitize_database_target(database_url: str) -> str:
    """Return a safe, credential-free summary of the configured database target."""
    if database_url.startswith("sqlite:///"):
        db_path = database_url.replace("sqlite:///", "", 1)
        return f"sqlite (file: {db_path})"
    parsed = urlsplit(database_url)
    scheme = parsed.scheme or "unknown"
    host = parsed.hostname or "unknown-host"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = parsed.path.lstrip("/") or "unknown-db"
    return f"{scheme} ({host}{port}/{db_name})"


def find_existing_admin(db: Session, email: str) -> Administrator:
    """Locate an existing administrator by email; never create a new account."""
    normalized = (email or "").lower().strip()
    if not normalized:
        raise AdminRecoveryError("Administrator email is required.")
    admin = db.query(Administrator).filter(Administrator.email == normalized).first()
    if not admin:
        raise AdminRecoveryError(
            f"No existing administrator account found for '{normalized}'. "
            "Recovery aborted; no account was created."
        )
    return admin


def recover_admin_password_in_db(
    db: Session,
    email: str,
    new_password: str,
    confirm_password: str,
) -> Administrator:
    """Validate policy and update only password_hash + session_version for existing admin."""
    try:
        validated_pw = validate_new_password_policy(new_password, confirm_password)
    except ValueError as exc:
        raise AdminRecoveryError(str(exc)) from exc

    admin = find_existing_admin(db, email)
    admin.password_hash = hash_password(validated_pw)
    admin.session_version += 1
    db.commit()
    db.refresh(admin)
    return admin


def run_interactive_recovery(
    email_arg: Optional[str] = None,
    input_fn: Callable[[str], str] = input,
    secret_input_fn: Callable[[str], str] = getpass.getpass,
    db_session_factory=SessionLocal,
    target_engine=engine,
) -> int:
    """Interactive terminal flow with hidden password input and explicit confirmation."""
    settings = get_settings()
    target_summary = sanitize_database_target(settings.database_url)

    print("=== Baripada Car Spa — Owner Password Recovery ===")
    print(f"Environment : {settings.app_env}")
    print(f"Database    : {target_summary}")

    inspector = inspect(target_engine)
    if "administrators" not in inspector.get_table_names():
        print(
            "Error: 'administrators' table does not exist in the target database. "
            "Recovery aborted; no database changes were made.",
            file=sys.stderr,
        )
        return 1

    # Ensure additive columns (such as session_version) exist without touching data.
    ensure_schema_ready(target_engine)

    default_email = settings.admin_initial_email.lower().strip()
    if email_arg:
        email = email_arg.lower().strip()
    else:
        entered = input_fn(f"Administrator email [{default_email}]: ").strip()
        email = (entered or default_email).lower()

    db = db_session_factory()
    try:
        admin = find_existing_admin(db, email)
        print(
            f"Matched admin: id={admin.id}, email={admin.email}, "
            f"active={admin.is_active}, current_session_version={admin.session_version}"
        )

        new_password = secret_input_fn("Enter new password (min 12 chars): ")
        confirm_password = secret_input_fn("Confirm new password: ")
        try:
            validate_new_password_policy(new_password, confirm_password)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        confirm_prompt = (
            f"Type 'RESET' to update the password for {admin.email} (id={admin.id}): "
        )
        confirmation = input_fn(confirm_prompt).strip()
        if confirmation != "RESET":
            print("Recovery cancelled. No database changes were made.")
            return 1

        updated = recover_admin_password_in_db(db, admin.email, new_password, confirm_password)
        print(
            f"Success: Password updated for {updated.email} (id={updated.id}). "
            f"Previous sessions invalidated (session_version={updated.session_version})."
        )
        return 0
    except AdminRecoveryError as exc:
        db.rollback()
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reset password for an existing Baripada Car Spa administrator."
    )
    parser.add_argument(
        "--email",
        default=None,
        help="Existing administrator email (defaults to ADMIN_INITIAL_EMAIL).",
    )
    args = parser.parse_args(argv)
    return run_interactive_recovery(email_arg=args.email)


if __name__ == "__main__":
    raise SystemExit(main())
