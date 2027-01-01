"""Multi-college database isolation manager for Quantum Scheduler SaaS.

Manages:
- quantum_master (colleges registry, super admins, college users, sessions, audit logs, platform settings)
- quantum_mssu   (reuses existing DATABASE_URL / data/quantum_scheduler.db to preserve original data)
- quantum_<slug> (per-college live DB)
- quantum_<slug>_demo (per-college isolated demo DB)
"""

import json
import os
import re
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse, urlunparse

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

from .db import (
    AdminAccount,
    Course,
    DATABASE_URL as LEGACY_MSSU_DATABASE_URL,
    init_tenant_engine,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(BASE_DIR, "data")
TENANTS_DIR = os.environ.get("TENANTS_DB_DIR", "").strip() or os.path.join(DEFAULT_DATA_DIR, "tenants")

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
USER_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,63}$")
VALID_MODES = ("live", "demo")
MSSU_SLUG = "mssu"
MSSU_FULL_NAME = "Maharashtra State Skills University"

MasterBase = declarative_base()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class SuperAdmin(MasterBase):
    __tablename__ = "super_admins"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(160), nullable=False, default="Platform Owner")
    email = Column(String(200), nullable=False, default="")
    password_hash = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class College(MasterBase):
    __tablename__ = "colleges"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    university_name = Column(String(200), nullable=False, default="")
    address = Column(Text, nullable=False, default="")
    city = Column(String(120), nullable=False, default="")
    state = Column(String(120), nullable=False, default="")
    email = Column(String(200), nullable=False, default="")
    mobile_number = Column(String(40), nullable=False, default="")
    contact_person = Column(String(160), nullable=False, default="")

    status = Column(String(24), nullable=False, default="Active")  # Active | Inactive
    provisioning_status = Column(String(24), nullable=False, default="Ready")  # Ready | Pending | Failed
    provisioning_error = Column(Text, nullable=True)
    db_name = Column(String(80), nullable=False, default="")
    db_role_name = Column(String(80), nullable=False, default="")
    demo_enabled = Column(Boolean, nullable=False, default=True)
    access_expiry_date = Column(String(32), nullable=True)  # ISO YYYY-MM-DD

    is_legacy_mssu = Column(Boolean, nullable=False, default=False)
    has_completed_welcome = Column(Boolean, nullable=False, default=False)
    onboarding_skipped = Column(Boolean, nullable=False, default=False)
    onboarding_settings_done = Column(Boolean, nullable=False, default=False)
    onboarding_availability_done = Column(Boolean, nullable=False, default=False)
    default_mode = Column(String(16), nullable=False, default="live")  # live | demo
    demo_initialized = Column(Boolean, nullable=False, default=False)

    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    users = relationship("TenantUser", back_populates="college", cascade="all, delete-orphan")


class TenantUser(MasterBase):
    __tablename__ = "tenant_users"
    __table_args__ = (UniqueConstraint("college_id", "username", name="uq_college_username"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    college_id = Column(Integer, ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True)
    username = Column(String(64), nullable=False)
    full_name = Column(String(160), nullable=False, default="")
    email = Column(String(200), nullable=False, default="")
    mobile_number = Column(String(40), nullable=False, default="")
    password_hash = Column(Text, nullable=False)
    role = Column(String(32), nullable=False, default="admin")  # admin | college_admin | user
    must_change_password = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    is_locked = Column(Boolean, nullable=False, default=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    college = relationship("College", back_populates="users")


class AuthSession(MasterBase):
    __tablename__ = "auth_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    jti = Column(String(64), unique=True, nullable=False, index=True)
    subject_type = Column(String(24), nullable=False, index=True)  # super_admin | college_user
    subject_id = Column(Integer, nullable=True, index=True)
    user_label = Column(String(64), nullable=False, default="")
    college_slug = Column(String(40), nullable=True, index=True)
    role = Column(String(32), nullable=False, default="admin")
    mode = Column(String(16), nullable=False, default="live")
    ip_address = Column(String(64), nullable=False, default="")
    user_agent = Column(String(255), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utc_now)
    last_seen_at = Column(DateTime(timezone=True), default=utc_now)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)


class AuditLog(MasterBase):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor_type = Column(String(24), nullable=False, default="system")  # super_admin | college_user | system
    actor_id = Column(Integer, nullable=True)
    actor_label = Column(String(80), nullable=False, default="system")
    college_slug = Column(String(40), nullable=True, index=True)
    action = Column(String(80), nullable=False, index=True)
    target_type = Column(String(40), nullable=False, default="")
    target_id = Column(String(80), nullable=False, default="")
    status = Column(String(24), nullable=False, default="success")  # success | failed | warning
    details_json = Column(Text, nullable=False, default="{}")
    ip_address = Column(String(64), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)


class PlatformSetting(MasterBase):
    __tablename__ = "platform_settings"

    id = Column(Integer, primary_key=True)
    platform_name = Column(String(120), nullable=False, default="Quantum Scheduler")
    support_email = Column(String(200), nullable=False, default="")
    default_session_hours = Column(Integer, nullable=False, default=24)
    allow_demo_by_default = Column(Boolean, nullable=False, default=True)
    password_min_length = Column(Integer, nullable=False, default=8)
    max_failed_logins = Column(Integer, nullable=False, default=5)
    lockout_seconds = Column(Integer, nullable=False, default=60)
    maintenance_mode = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


def validate_college_slug(slug: str) -> str:
    cleaned = (slug or "").strip().lower()
    if not SLUG_RE.match(cleaned):
        raise ValueError(
            "College code must be 2–32 characters using lowercase letters, numbers, hyphens, or underscores."
        )
    return cleaned


def validate_user_id(user_id: str) -> str:
    cleaned = (user_id or "").strip().lower()
    if not USER_ID_RE.match(cleaned):
        raise ValueError(
            "User ID must be 2–64 characters using letters, numbers, dots, hyphens, or underscores."
        )
    return cleaned


def validate_env_mode(mode: str) -> str:
    cleaned = (mode or "").strip().lower()
    if cleaned not in VALID_MODES:
        raise ValueError("Environment mode must be 'live' or 'demo'.")
    return cleaned


def is_college_expired(college: College) -> bool:
    if not college.access_expiry_date:
        return False
    try:
        expiry_day = datetime.strptime(college.access_expiry_date.strip(), "%Y-%m-%d").date()
        return datetime.now(timezone.utc).date() > expiry_day
    except Exception:
        return False


def _attach_sqlite_pragmas(eng: Engine) -> None:
    @event.listens_for(eng, "connect")
    def _enable_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


def _create_engine_for_url(url: str) -> Engine:
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("sqlite:///"):
        db_file = url.replace("sqlite:///", "", 1)
        db_dir = os.path.dirname(os.path.abspath(db_file))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30},
            pool_pre_ping=False,
            pool_size=15,
            max_overflow=25,
            pool_timeout=10,
        )
        _attach_sqlite_pragmas(eng)
        # Set WAL mode once at engine creation instead of on every pooled connection
        try:
            with eng.begin() as conn:
                conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        return eng
    return create_engine(url, pool_pre_ping=True)


def _safe_sqlite_url_in_tenants(filename: str) -> str:
    os.makedirs(TENANTS_DIR, exist_ok=True)
    base_real = os.path.realpath(TENANTS_DIR)
    candidate = os.path.realpath(os.path.join(TENANTS_DIR, filename))
    if not candidate.startswith(base_real + os.sep):
        raise ValueError("Invalid tenant database path.")
    return f"sqlite:///{candidate}"


def _build_pg_db_url(base_url: str, db_name: str) -> str:
    parsed = urlparse(base_url.replace("postgres://", "postgresql://", 1))
    return urlunparse(parsed._replace(path=f"/{db_name}"))


def get_master_db_url() -> str:
    env_url = os.environ.get("MASTER_DATABASE_URL", "").strip()
    if env_url:
        return env_url.replace("postgres://", "postgresql://", 1)
    pg_base = os.environ.get("TENANT_DB_BASE_URL", "").strip()
    if pg_base.startswith(("postgres://", "postgresql://")):
        return _build_pg_db_url(pg_base, "quantum_master")
    return _safe_sqlite_url_in_tenants("quantum_master.db")


def is_postgres_mode() -> bool:
    base = os.environ.get("TENANT_DB_BASE_URL", "").strip()
    master = os.environ.get("MASTER_DATABASE_URL", "").strip()
    return base.startswith(("postgres://", "postgresql://")) or master.startswith(("postgres://", "postgresql://"))


def get_pg_safe_ident(raw: str, prefix: str) -> str:
    safe_slug = validate_college_slug(raw).replace("-", "_")
    ident = f"{prefix}{safe_slug}"
    if not re.match(r"^[a-z][a-z0-9_]{2,60}$", ident):
        raise ValueError("Invalid database identifier.")
    return ident


def get_tenant_db_url(slug: str, mode: str) -> str:
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    db_name = f"quantum_{safe_slug}_demo" if safe_mode == "demo" else f"quantum_{safe_slug}"
    pg_ident = db_name.replace("-", "_")

    pg_base = os.environ.get("TENANT_DB_BASE_URL", "").strip()
    if pg_base.startswith(("postgres://", "postgresql://")):
        return _build_pg_db_url(pg_base, pg_ident)

    # Preserve existing MSSU live database path verbatim so zero data is lost
    if safe_slug == MSSU_SLUG and safe_mode == "live":
        return LEGACY_MSSU_DATABASE_URL

    return _safe_sqlite_url_in_tenants(f"{db_name}.db")


def get_tenant_db_label(slug: str, mode: str) -> str:
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    base = f"quantum_{safe_slug}_demo" if safe_mode == "demo" else f"quantum_{safe_slug}"
    return base.replace("-", "_") if is_postgres_mode() else base


def _run_additive_master_migrations(eng: Engine) -> None:
    """Safely add new columns to existing colleges/tenant_users tables without data loss."""
    insp = inspect(eng)
    dialect = eng.dialect.name
    bool_true = "TRUE" if dialect == "postgresql" else "1"
    bool_false = "FALSE" if dialect == "postgresql" else "0"
    ts_type = "TIMESTAMPTZ" if dialect == "postgresql" else "DATETIME"

    college_additions = [
        ("university_name", "VARCHAR(200) NOT NULL DEFAULT ''"),
        ("address", "TEXT NOT NULL DEFAULT ''"),
        ("city", "VARCHAR(120) NOT NULL DEFAULT ''"),
        ("state", "VARCHAR(120) NOT NULL DEFAULT ''"),
        ("email", "VARCHAR(200) NOT NULL DEFAULT ''"),
        ("mobile_number", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("contact_person", "VARCHAR(160) NOT NULL DEFAULT ''"),
        ("status", "VARCHAR(24) NOT NULL DEFAULT 'Active'"),
        ("provisioning_status", "VARCHAR(24) NOT NULL DEFAULT 'Ready'"),
        ("provisioning_error", "TEXT"),
        ("db_name", "VARCHAR(80) NOT NULL DEFAULT ''"),
        ("db_role_name", "VARCHAR(80) NOT NULL DEFAULT ''"),
        ("demo_enabled", f"BOOLEAN NOT NULL DEFAULT {bool_true}"),
        ("access_expiry_date", "VARCHAR(32)"),
        ("last_login_at", ts_type),
        ("updated_at", ts_type),
    ]
    user_additions = [
        ("full_name", "VARCHAR(160) NOT NULL DEFAULT ''"),
        ("email", "VARCHAR(200) NOT NULL DEFAULT ''"),
        ("mobile_number", "VARCHAR(40) NOT NULL DEFAULT ''"),
        ("is_locked", f"BOOLEAN NOT NULL DEFAULT {bool_false}"),
        ("last_login_at", ts_type),
        ("updated_at", ts_type),
    ]

    with eng.begin() as conn:
        if "colleges" in insp.get_table_names():
            existing_cols = {c["name"] for c in insp.get_columns("colleges")}
            for col_name, col_ddl in college_additions:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE colleges ADD COLUMN {col_name} {col_ddl}"))
        if "tenant_users" in insp.get_table_names():
            existing_cols = {c["name"] for c in insp.get_columns("tenant_users")}
            for col_name, col_ddl in user_additions:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE tenant_users ADD COLUMN {col_name} {col_ddl}"))


# --- Thread-safe engine & sessionmaker registry ---
_registry_lock = threading.RLock()
_demo_seed_lock = threading.RLock()
_master_engine: Optional[Engine] = None
_master_sessionmaker: Optional[sessionmaker] = None
_tenant_engines: Dict[Tuple[str, str], Tuple[Engine, sessionmaker]] = {}
_live_initialized: set = set()
_demo_verified: set = set()


def get_master_engine() -> Engine:
    global _master_engine, _master_sessionmaker
    with _registry_lock:
        if _master_engine is None:
            _master_engine = _create_engine_for_url(get_master_db_url())
            MasterBase.metadata.create_all(bind=_master_engine)
            _run_additive_master_migrations(_master_engine)
            _master_sessionmaker = sessionmaker(autocommit=False, autoflush=False, bind=_master_engine)
        return _master_engine


def open_master_session() -> Session:
    get_master_engine()
    assert _master_sessionmaker is not None
    return _master_sessionmaker()


def get_master_db():
    db = open_master_session()
    try:
        yield db
    finally:
        db.close()


def get_or_create_platform_settings(mdb: Session) -> PlatformSetting:
    settings = mdb.query(PlatformSetting).filter(PlatformSetting.id == 1).first()
    if not settings:
        settings = PlatformSetting(
            id=1,
            platform_name="Quantum Scheduler",
            support_email="",
            default_session_hours=24,
            allow_demo_by_default=True,
            password_min_length=8,
            max_failed_logins=5,
            lockout_seconds=60,
            maintenance_mode=False,
        )
        mdb.add(settings)
        mdb.commit()
        mdb.refresh(settings)
    return settings


def write_audit_log(
    action: str,
    *,
    actor_type: str = "system",
    actor_id: Optional[int] = None,
    actor_label: str = "system",
    college_slug: Optional[str] = None,
    target_type: str = "",
    target_id: str = "",
    status: str = "success",
    details: Optional[Dict[str, Any]] = None,
    ip_address: str = "",
    mdb: Optional[Session] = None,
) -> None:
    safe_details = dict(details or {})
    # Never persist plaintext password material in audit logs
    for forbidden_key in ("password", "temp_password", "new_password", "current_password", "password_hash"):
        safe_details.pop(forbidden_key, None)
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        actor_label=(actor_label or "system")[:80],
        college_slug=(college_slug or None),
        action=action[:80],
        target_type=target_type[:40],
        target_id=str(target_id)[:80],
        status=status[:24],
        details_json=json.dumps(safe_details, default=str),
        ip_address=(ip_address or "")[:64],
    )
    if mdb is not None:
        mdb.add(entry)
        mdb.commit()
    else:
        with open_master_session() as session:
            session.add(entry)
            session.commit()


def _get_or_open_tenant_factory(slug: str, mode: str) -> Tuple[Engine, sessionmaker]:
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    key = (safe_slug, safe_mode)
    with _registry_lock:
        existing = _tenant_engines.get(key)
        if existing is not None:
            return existing
        url = get_tenant_db_url(safe_slug, safe_mode)
        eng = _create_engine_for_url(url)
        init_tenant_engine(eng)
        factory = sessionmaker(autocommit=False, autoflush=False, bind=eng)
        _tenant_engines[key] = (eng, factory)
        return eng, factory


def open_readonly_tenant_session(slug: str, mode: str) -> Session:
    """Open a lightweight tenant session WITHOUT triggering demo seeding or settings writes."""
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    _eng, factory = _get_or_open_tenant_factory(safe_slug, safe_mode)
    return factory()


def open_tenant_session(slug: str, mode: str) -> Session:
    """Open an isolated SQLAlchemy session for (college_slug, mode).

    Settings & lazy Demo seeding run ONCE per (college, mode) instead of every request.
    """
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    _eng, factory = _get_or_open_tenant_factory(safe_slug, safe_mode)

    if safe_mode == "demo":
        if safe_slug not in _demo_verified:
            ensure_demo_seeded(safe_slug, factory)
    else:
        if safe_slug not in _live_initialized:
            with factory() as db:
                from .data_utils import get_or_create_settings
                get_or_create_settings(db)
            with _registry_lock:
                _live_initialized.add(safe_slug)

    return factory()


def demo_db_exists(slug: str) -> bool:
    safe_slug = validate_college_slug(slug)
    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == safe_slug).first()
        if college and college.demo_initialized:
            return True
    url = get_tenant_db_url(safe_slug, "demo")
    if url.startswith("sqlite:///"):
        return os.path.exists(url.replace("sqlite:///", "", 1))
    return False


def live_db_exists(slug: str) -> bool:
    safe_slug = validate_college_slug(slug)
    url = get_tenant_db_url(safe_slug, "live")
    if url.startswith("sqlite:///"):
        return os.path.exists(url.replace("sqlite:///", "", 1))
    return True


def ensure_demo_seeded(slug: str, factory: Optional[sessionmaker] = None) -> None:
    """Lazily initialize the college's independent demo DB once (never deadlocks global registry)."""
    safe_slug = validate_college_slug(slug)
    if safe_slug in _demo_verified:
        return
    with _demo_seed_lock:
        if safe_slug in _demo_verified:
            return
        should_seed = False
        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == safe_slug).first()
            if college is not None and not college.demo_initialized:
                should_seed = True

        if factory is None:
            _eng, factory = _get_or_open_tenant_factory(safe_slug, "demo")

        with factory() as db:
            is_empty = db.query(Course).count() == 0
            if should_seed or is_empty:
                from .demo_seed import seed_demo_database
                seed_demo_database(db, clear_existing=False)

        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == safe_slug).first()
            if college and not college.demo_initialized:
                college.demo_initialized = True
                mdb.commit()

        _demo_verified.add(safe_slug)


def reset_college_demo_database(slug: str) -> Dict[str, object]:
    """Strictly resets ONLY the authenticated college's demo database.

    By design this function accepts NO mode argument and is hardcoded to 'demo',
    making it impossible for reset operations to touch any live database.
    """
    safe_slug = validate_college_slug(slug)
    _eng, factory = _get_or_open_tenant_factory(safe_slug, "demo")
    with _demo_seed_lock:
        _demo_verified.discard(safe_slug)
        with factory() as db:
            from .demo_seed import seed_demo_database
            summary = seed_demo_database(db, clear_existing=True)
        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == safe_slug).first()
            if college:
                college.demo_initialized = True
                mdb.commit()
        _demo_verified.add(safe_slug)
    return summary


def ensure_mssu_bootstrapped(data_dir: Optional[str] = None) -> College:
    """Ensure the existing MSSU college exists in master DB and keeps its original Live data."""
    target_data_dir = data_dir or DEFAULT_DATA_DIR
    with open_master_session() as mdb:
        get_or_create_platform_settings(mdb)
        college = mdb.query(College).filter(College.slug == MSSU_SLUG).first()
        db_label = get_tenant_db_label(MSSU_SLUG, "live")
        if not college:
            college = College(
                slug=MSSU_SLUG,
                name=MSSU_FULL_NAME,
                university_name=MSSU_FULL_NAME,
                status="Active",
                provisioning_status="Ready",
                db_name=db_label,
                demo_enabled=True,
                is_legacy_mssu=True,
                has_completed_welcome=True,
                onboarding_skipped=False,
                onboarding_settings_done=True,
                default_mode="live",
                demo_initialized=False,
            )
            mdb.add(college)
            mdb.commit()
            mdb.refresh(college)
        else:
            changed = False
            if not college.is_legacy_mssu:
                college.is_legacy_mssu = True
                changed = True
            if not college.has_completed_welcome:
                college.has_completed_welcome = True
                changed = True
            if college.name in ("", "MSSU"):
                college.name = MSSU_FULL_NAME
                college.university_name = MSSU_FULL_NAME
                changed = True
            if not college.db_name:
                college.db_name = db_label
                changed = True
            if not college.status:
                college.status = "Active"
                changed = True
            if not college.provisioning_status:
                college.provisioning_status = "Ready"
                changed = True
            if changed:
                mdb.commit()
                mdb.refresh(college)

        # Ensure MSSU live DB is initialized & preserves existing data (only seeds from CSV if completely empty)
        _eng, factory = _get_or_open_tenant_factory(MSSU_SLUG, "live")
        with factory() as ldb:
            from .data_utils import seed_from_csv_if_empty
            seed_from_csv_if_empty(ldb, target_data_dir)
            has_user = mdb.query(TenantUser).filter(TenantUser.college_id == college.id).first()
            if not has_user:
                legacy_admin = ldb.query(AdminAccount).filter(AdminAccount.id == 1).first()
                if legacy_admin and legacy_admin.password_hash:
                    mdb.add(TenantUser(
                        college_id=college.id,
                        username=legacy_admin.username or "admin",
                        full_name="MSSU Administrator",
                        password_hash=legacy_admin.password_hash,
                        role="admin",
                        must_change_password=False,
                        is_active=True,
                        is_locked=False,
                    ))
                    mdb.commit()

        return college


def reset_all_caches_for_tests(tenants_dir: Optional[str] = None) -> None:
    """Dispose cached SQLAlchemy engines (used by pytest fixtures & restart tests)."""
    global _master_engine, _master_sessionmaker, TENANTS_DIR
    with _registry_lock:
        for eng, _fac in _tenant_engines.values():
            eng.dispose()
        _tenant_engines.clear()
        _live_initialized.clear()
        _demo_verified.clear()
        if _master_engine is not None:
            _master_engine.dispose()
            _master_engine = None
            _master_sessionmaker = None
        if tenants_dir is not None:
            TENANTS_DIR = tenants_dir
