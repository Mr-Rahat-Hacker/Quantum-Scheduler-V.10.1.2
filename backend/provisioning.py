"""Automatic isolated college database provisioning (PostgreSQL + SQLite support).

PostgreSQL mode (when POSTGRES_ADMIN_URL and/or TENANT_DB_BASE_URL are set):
- Creates independent database `quantum_<slug>` (and `quantum_<slug>_demo` if demo enabled)
- Creates restricted non-superuser role `qs_app_<slug>` (NOSUPERUSER, NOCREATEDB, NOCREATEROLE)
- Revokes PUBLIC access and grants scoped privileges only on that college's database
- Initializes all scheduler tables and verifies live connectivity

SQLite mode (local preview / zero-PostgreSQL environments):
- Creates isolated database file under data/tenants/quantum_<slug>.db
- Initializes empty live scheduler tables (and demo DB if selected)
- Verifies connectivity and table existence
"""

import os
import secrets
import string
from typing import Any, Dict, Tuple

from sqlalchemy import text

from .db import (
    Course,
    Faculty,
    Lab,
    Room,
    Subject,
    TimetableVersion,
)
from .tenancy import (
    get_pg_safe_ident,
    get_tenant_db_label,
    get_tenant_db_url,
    is_postgres_mode,
    open_readonly_tenant_session,
    open_tenant_session,
    validate_college_slug,
)

_PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*-_"


def generate_secure_password(length: int = 14) -> str:
    safe_len = max(12, min(int(length or 14), 32))
    # Guarantee character diversity while using CSPRNG
    required = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice("!@#$%^&*-_"),
    ]
    rest = [secrets.choice(_PASSWORD_ALPHABET) for _ in range(safe_len - len(required))]
    chars = required + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _provision_postgres_database(db_name: str, role_name: str) -> None:
    """Create PostgreSQL DB & restricted non-superuser role safely via psycopg2.sql."""
    admin_url = (
        os.environ.get("POSTGRES_ADMIN_URL", "").strip()
        or os.environ.get("TENANT_DB_BASE_URL", "").strip()
        or os.environ.get("MASTER_DATABASE_URL", "").strip()
    )
    if not admin_url.startswith(("postgres://", "postgresql://")):
        raise RuntimeError("POSTGRES_ADMIN_URL or TENANT_DB_BASE_URL must be configured for PostgreSQL provisioning.")

    import psycopg2
    from psycopg2 import sql

    norm_url = admin_url.replace("postgres://", "postgresql://", 1)
    conn = psycopg2.connect(norm_url)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            # Ensure restricted database role exists (never grants SUPERUSER/CREATEDB/CREATEROLE)
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
            if not cur.fetchone():
                role_secret = generate_secure_password(24)
                cur.execute(
                    sql.SQL(
                        "CREATE ROLE {} WITH LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT"
                    ).format(sql.Identifier(role_name)),
                    (role_secret,),
                )

            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
            if not cur.fetchone():
                cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))

            # Restrict database access away from PUBLIC and grant only CONNECT to restricted app role
            cur.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(db_name)))
            cur.execute(sql.SQL("GRANT CONNECT, TEMP ON DATABASE {} TO {}").format(
                sql.Identifier(db_name),
                sql.Identifier(role_name),
            ))
    finally:
        conn.close()


def _grant_postgres_schema_privileges(slug: str, mode: str, role_name: str) -> None:
    """Grant table/sequence CRUD only (no superuser) inside the provisioned database."""
    url = get_tenant_db_url(slug, mode)
    if not url.startswith(("postgres://", "postgresql://")):
        return
    import psycopg2
    from psycopg2 import sql

    conn = psycopg2.connect(url.replace("postgres://", "postgresql://", 1))
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role_name)))
            cur.execute(sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}"
            ).format(sql.Identifier(role_name)))
            cur.execute(sql.SQL(
                "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {}"
            ).format(sql.Identifier(role_name)))
            cur.execute(sql.SQL(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}"
            ).format(sql.Identifier(role_name)))
            cur.execute(sql.SQL(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}"
            ).format(sql.Identifier(role_name)))
    finally:
        conn.close()


def provision_college_environment(slug: str, demo_enabled: bool = True) -> Tuple[str, str, Dict[str, Any]]:
    """Provision independent Live DB (and optional Demo DB) + restricted PG role + verify connectivity.

    Returns (db_label, role_name, verification_summary).
    """
    safe_slug = validate_college_slug(slug)
    live_label = get_tenant_db_label(safe_slug, "live")
    demo_label = get_tenant_db_label(safe_slug, "demo")
    role_name = get_pg_safe_ident(safe_slug, "qs_app_") if is_postgres_mode() else "sqlite_isolated"

    if is_postgres_mode():
        _provision_postgres_database(live_label, role_name)
        if demo_enabled:
            _provision_postgres_database(demo_label, role_name)

    # Initialize empty Live scheduler tables & verify connectivity
    with open_tenant_session(safe_slug, "live") as ldb:
        ldb.execute(text("SELECT 1"))
        live_courses = ldb.query(Course).count()

    if is_postgres_mode():
        _grant_postgres_schema_privileges(safe_slug, "live", role_name)

    demo_ready = False
    if demo_enabled:
        with open_tenant_session(safe_slug, "demo") as ddb:
            ddb.execute(text("SELECT 1"))
            demo_ready = ddb.query(Course).count() > 0
        if is_postgres_mode():
            _grant_postgres_schema_privileges(safe_slug, "demo", role_name)

    summary = {
        "engine": "postgresql" if is_postgres_mode() else "sqlite",
        "live_db": live_label,
        "demo_db": demo_label if demo_enabled else None,
        "db_role": role_name,
        "live_connected": True,
        "live_courses": live_courses,
        "demo_ready": demo_ready,
    }
    return live_label, role_name, summary


def inspect_college_database(slug: str, mode: str) -> Dict[str, Any]:
    """Run a live connectivity probe and gather table row counts for a college DB."""
    safe_slug = validate_college_slug(slug)
    safe_mode = "demo" if str(mode).lower() == "demo" else "live"
    url = get_tenant_db_url(safe_slug, safe_mode)
    db_label = get_tenant_db_label(safe_slug, safe_mode)
    file_size_kb = None
    exists = True

    if url.startswith("sqlite:///"):
        path = url.replace("sqlite:///", "", 1)
        exists = os.path.exists(path)
        if exists:
            file_size_kb = round(os.path.getsize(path) / 1024, 1)

    if not exists:
        return {
            "college_slug": safe_slug,
            "mode": safe_mode,
            "db_name": db_label,
            "engine": "sqlite",
            "status": "Not Initialized",
            "connected": False,
            "size_kb": 0,
            "counts": {},
        }

    try:
        with open_readonly_tenant_session(safe_slug, safe_mode) as db:
            db.execute(text("SELECT 1"))
            counts = {
                "courses": db.query(Course).count(),
                "subjects": db.query(Subject).count(),
                "faculty": db.query(Faculty).count(),
                "rooms": db.query(Room).count(),
                "labs": db.query(Lab).count(),
                "versions": db.query(TimetableVersion).count(),
            }
        return {
            "college_slug": safe_slug,
            "mode": safe_mode,
            "db_name": db_label,
            "engine": "postgresql" if is_postgres_mode() else "sqlite",
            "status": "Connected",
            "connected": True,
            "size_kb": file_size_kb,
            "counts": counts,
        }
    except Exception as exc:
        return {
            "college_slug": safe_slug,
            "mode": safe_mode,
            "db_name": db_label,
            "engine": "postgresql" if is_postgres_mode() else "sqlite",
            "status": "Error",
            "connected": False,
            "error": str(exc),
            "size_kb": file_size_kb,
            "counts": {},
        }


def ensure_default_databases() -> None:
    """Initialize MSSU live and demo in Compose, including pre-existing volumes."""
    base = os.environ.get("TENANT_DB_BASE_URL", "").strip()
    admin = os.environ.get("POSTGRES_ADMIN_URL", "").strip()
    if not base.startswith(("postgresql://", "postgres://")) or not admin:
        return
    import psycopg
    from psycopg import sql
    from .tenancy import MSSU_SLUG, get_tenant_db_label

    with psycopg.connect(admin, autocommit=True) as conn:
        # Serialize concurrent app starts. Closing the connection releases the lock.
        conn.execute("SELECT pg_advisory_lock(73620101)")
        for mode in ("live", "demo"):
            name = get_tenant_db_label(MSSU_SLUG, mode)
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
                conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
