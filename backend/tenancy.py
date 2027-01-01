"""Multi-college database isolation manager for Quantum Scheduler SaaS.

Manages:
- quantum_master (colleges registry, users, password-change & onboarding state)
- quantum_mssu   (reuses existing DATABASE_URL / data/quantum_scheduler.db to preserve original data)
- quantum_<slug> (per-college live DB)
- quantum_<slug>_demo (per-college isolated demo DB, created lazily on first use)
"""

import os
import re
import threading
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple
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
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

from .db import (
    AdminAccount,
    AppSettings,
    Course,
    DATABASE_URL as LEGACY_MSSU_DATABASE_URL,
    Faculty,
    Lab,
    Room,
    Subject,
    TimetableAssignment,
    TimetableVersion,
    init_tenant_engine,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DATA_DIR = os.path.join(BASE_DIR, "data")
TENANTS_DIR = os.environ.get("TENANTS_DB_DIR", "").strip() or os.path.join(DEFAULT_DATA_DIR, "tenants")

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
VALID_MODES = ("live", "demo")
MSSU_SLUG = "mssu"

MasterBase = declarative_base()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class College(MasterBase):
    __tablename__ = "colleges"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    is_legacy_mssu = Column(Boolean, nullable=False, default=False)
    has_completed_welcome = Column(Boolean, nullable=False, default=False)
    onboarding_skipped = Column(Boolean, nullable=False, default=False)
    onboarding_settings_done = Column(Boolean, nullable=False, default=False)
    onboarding_availability_done = Column(Boolean, nullable=False, default=False)
    default_mode = Column(String(16), nullable=False, default="live")  # live | demo
    demo_initialized = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=_utc_now)

    users = relationship("TenantUser", back_populates="college", cascade="all, delete-orphan")


class TenantUser(MasterBase):
    __tablename__ = "tenant_users"
    __table_args__ = (UniqueConstraint("college_id", "username", name="uq_college_username"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    college_id = Column(Integer, ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True)
    username = Column(String(64), nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(String(32), nullable=False, default="admin")  # admin | super_admin
    must_change_password = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=_utc_now)
    updated_at = Column(DateTime(timezone=True), default=_utc_now, onupdate=_utc_now)

    college = relationship("College", back_populates="users")


def validate_college_slug(slug: str) -> str:
    cleaned = (slug or "").strip().lower()
    if not SLUG_RE.match(cleaned):
        raise ValueError(
            "College code must be 2–32 characters using lowercase letters, numbers, hyphens, or underscores."
        )
    return cleaned


def validate_env_mode(mode: str) -> str:
    cleaned = (mode or "").strip().lower()
    if cleaned not in VALID_MODES:
        raise ValueError("Environment mode must be 'live' or 'demo'.")
    return cleaned


def _attach_sqlite_pragmas(eng: Engine) -> None:
    @event.listens_for(eng, "connect")
    def _enable_pragmas(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def _create_engine_for_url(url: str) -> Engine:
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    if url.startswith("sqlite:///"):
        db_file = url.replace("sqlite:///", "", 1)
        db_dir = os.path.dirname(os.path.abspath(db_file))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        eng = create_engine(url, connect_args={"check_same_thread": False}, pool_pre_ping=True)
        _attach_sqlite_pragmas(eng)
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


def get_tenant_db_url(slug: str, mode: str) -> str:
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    db_name = f"quantum_{safe_slug}_demo" if safe_mode == "demo" else f"quantum_{safe_slug}"

    pg_base = os.environ.get("TENANT_DB_BASE_URL", "").strip()
    if pg_base.startswith(("postgres://", "postgresql://")):
        return _build_pg_db_url(pg_base, db_name)

    # Preserve existing MSSU live database path verbatim so zero data is lost
    if safe_slug == MSSU_SLUG and safe_mode == "live":
        return LEGACY_MSSU_DATABASE_URL

    return _safe_sqlite_url_in_tenants(f"{db_name}.db")


def get_tenant_db_label(slug: str, mode: str) -> str:
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    return f"quantum_{safe_slug}_demo" if safe_mode == "demo" else f"quantum_{safe_slug}"


# --- Thread-safe engine & sessionmaker registry ---
_registry_lock = threading.Lock()
_master_engine: Optional[Engine] = None
_master_sessionmaker: Optional[sessionmaker] = None
_tenant_engines: Dict[Tuple[str, str], Tuple[Engine, sessionmaker]] = {}


def get_master_engine() -> Engine:
    global _master_engine, _master_sessionmaker
    with _registry_lock:
        if _master_engine is None:
            _master_engine = _create_engine_for_url(get_master_db_url())
            MasterBase.metadata.create_all(bind=_master_engine)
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


def open_tenant_session(slug: str, mode: str) -> Session:
    """Open an isolated SQLAlchemy session for (college_slug, mode).

    Demo databases are created and seeded lazily on first use.
    """
    safe_slug = validate_college_slug(slug)
    safe_mode = validate_env_mode(mode)
    _eng, factory = _get_or_open_tenant_factory(safe_slug, safe_mode)

    if safe_mode == "demo":
        ensure_demo_seeded(safe_slug, factory)
    else:
        with factory() as db:
            from .data_utils import get_or_create_settings
            get_or_create_settings(db)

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


def ensure_demo_seeded(slug: str, factory: Optional[sessionmaker] = None) -> None:
    """Lazily initialize the college's independent demo DB on first access."""
    safe_slug = validate_college_slug(slug)
    with _registry_lock:
        should_seed = False
        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == safe_slug).first()
            if college is not None and not college.demo_initialized:
                should_seed = True

        if factory is None:
            _eng, factory = _tenant_engines.get((safe_slug, "demo")) or (None, None)
            if factory is None:
                url = get_tenant_db_url(safe_slug, "demo")
                eng = _create_engine_for_url(url)
                init_tenant_engine(eng)
                factory = sessionmaker(autocommit=False, autoflush=False, bind=eng)
                _tenant_engines[(safe_slug, "demo")] = (eng, factory)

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


def reset_college_demo_database(slug: str) -> Dict[str, object]:
    """Strictly resets ONLY the authenticated college's demo database.

    By design this function accepts NO mode argument and is hardcoded to 'demo',
    making it impossible for reset operations to touch any live database.
    """
    safe_slug = validate_college_slug(slug)
    _eng, factory = _get_or_open_tenant_factory(safe_slug, "demo")
    with _registry_lock:
        with factory() as db:
            from .demo_seed import seed_demo_database
            summary = seed_demo_database(db, clear_existing=True)
        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == safe_slug).first()
            if college:
                college.demo_initialized = True
                mdb.commit()
    return summary


def ensure_mssu_bootstrapped(data_dir: Optional[str] = None) -> College:
    """Ensure the existing MSSU college exists in master DB and keeps its original Live data."""
    target_data_dir = data_dir or DEFAULT_DATA_DIR
    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == MSSU_SLUG).first()
        if not college:
            college = College(
                slug=MSSU_SLUG,
                name="MSSU",
                is_legacy_mssu=True,
                has_completed_welcome=True,
                onboarding_skipped=False,
                onboarding_settings_done=True,
                default_mode="live",
                demo_initialized=False,  # Lazy: MSSU demo DB created only if admin clicks Demo Mode
            )
            mdb.add(college)
            mdb.commit()
            mdb.refresh(college)
        elif not college.is_legacy_mssu:
            college.is_legacy_mssu = True
            college.has_completed_welcome = True
            college.default_mode = "live"
            mdb.commit()
            mdb.refresh(college)

        # Ensure MSSU live DB is initialized & preserves existing data (only seeds from CSV if completely empty)
        _eng, factory = _get_or_open_tenant_factory(MSSU_SLUG, "live")
        with factory() as ldb:
            from .data_utils import seed_from_csv_if_empty
            seed_from_csv_if_empty(ldb, target_data_dir)
            # Migrate any existing single-admin password hash from MSSU live DB if master has no user yet
            has_user = mdb.query(TenantUser).filter(TenantUser.college_id == college.id).first()
            if not has_user:
                legacy_admin = ldb.query(AdminAccount).filter(AdminAccount.id == 1).first()
                if legacy_admin and legacy_admin.password_hash:
                    mdb.add(TenantUser(
                        college_id=college.id,
                        username=legacy_admin.username or "admin",
                        password_hash=legacy_admin.password_hash,
                        role="admin",
                        must_change_password=False,
                        is_active=True,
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
        if _master_engine is not None:
            _master_engine.dispose()
            _master_engine = None
            _master_sessionmaker = None
        if tenants_dir is not None:
            TENANTS_DIR = tenants_dir
