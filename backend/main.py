import asyncio
import hmac
import json
import os
import queue
import threading
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import browser_session
from .auth import (
    check_login_rate_limit,
    clear_login_failures,
    create_session_token,
    create_tracked_session,
    extract_bearer_token,
    get_env_admin_password,
    hash_password,
    is_admin_configured,
    is_auth_enabled,
    record_login_failure,
    require_admin,
    revoke_session_by_jti,
    verify_active_session,
    verify_password,
    verify_session_token,
)
from .data_utils import (
    ALLOWED_TABLES,
    compute_active_days,
    compute_invalid_2h_starts,
    format_slot_label,
    get_or_create_settings,
    is_faculty_slot_available,
    load_entities_dict,
    parse_and_validate_csv,
    parse_faculty_availability,
    run_precheck,
    split_csv_list,
)
from .db import (
    AdminAccount,
    Course,
    Faculty,
    Lab,
    Room,
    Subject,
    TimetableAssignment,
    TimetableVersion,
    init_db,
)
from .excel_export import build_row_timeline, generate_excel_bytes
from .solver import solve_timetable_ortools
from .super_admin_routes import router as super_admin_router
from .tenancy import (
    College,
    MSSU_SLUG,
    TenantUser,
    ensure_mssu_bootstrapped,
    get_tenant_db_label,
    is_college_expired,
    open_master_session,
    open_readonly_tenant_session,
    open_tenant_session,
    reset_college_demo_database,
    utc_now,
    validate_college_slug,
    validate_env_mode,
    validate_user_id,
    write_audit_log,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
SAMPLES_DIR = os.path.join(DATA_DIR, "samples")
DIST_DIR = os.path.join(BASE_DIR, "dist")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


# --- Tenant- & Mode-Scoped DB Dependency ---
def get_tenant_db(ctx: dict = Depends(require_admin)):
    """Resolve isolated SQLAlchemy session strictly from verified server-side token."""
    try:
        slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
        mode = validate_env_mode(ctx.get("mode", "live"))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    db = open_tenant_session(slug, mode)
    try:
        yield db
    finally:
        db.close()


# --- In-memory solver job registry (strictly isolated per college_slug + mode) ---
class SolverJob:
    def __init__(self, job_id: str, college_slug: str, env_mode: str, mode: str, label: str):
        self.job_id = job_id
        self.college_slug = college_slug
        self.env_mode = env_mode  # "live" | "demo"
        self.mode = mode  # "compact" | "flexible"
        self.label = label
        self.cancel_event = threading.Event()
        self.accept_best_event = threading.Event()
        self.log_queue: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue()
        self.logs: List[str] = []
        self.status = "running"  # running | completed | failed | cancelled
        self.version_id: Optional[int] = None
        self.error: str = ""

    def emit_log(self, msg: str) -> None:
        self.logs.append(msg)
        self.log_queue.put({"type": "log", "message": msg})

    def emit_progress(self, solutions: int, objective: int, elapsed: float) -> None:
        self.log_queue.put({
            "type": "progress",
            "solutions": solutions,
            "objective": objective,
            "elapsed": round(elapsed, 1),
        })

    def finish(
        self,
        status_val: str,
        version_id: Optional[int] = None,
        error: str = "",
        metrics: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.status = status_val
        self.version_id = version_id
        self.error = error
        self.log_queue.put({
            "type": "done",
            "status": status_val,
            "version_id": version_id,
            "error": error,
            "metrics": metrics or {},
        })
        self.log_queue.put(None)


_jobs_lock = threading.Lock()
_active_jobs: Dict[str, SolverJob] = {}


def _get_scoped_job(job_id: str, ctx: dict) -> SolverJob:
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    env_mode = validate_env_mode(ctx.get("mode", "live"))
    with _jobs_lock:
        job = _active_jobs.get(job_id)
    if not job or job.college_slug != slug or job.env_mode != env_mode:
        raise HTTPException(404, "Solver job not found.")
    return job


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from .provisioning import ensure_default_databases
    ensure_default_databases()
    init_db()
    ensure_mssu_bootstrapped(DATA_DIR)
    yield


app = FastAPI(title="Quantum Scheduler API", version="6.1.0", lifespan=lifespan)

raw_origins = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:8000,http://127.0.0.1:3000")
allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(super_admin_router)
app.post("/api/auth/browser-session")(browser_session.restore)


# --- Pydantic Schemas ---
class AuthPasswordPayload(BaseModel):
    password: str = Field(..., min_length=4, max_length=128)
    college_slug: Optional[str] = Field(None, max_length=40)
    username: Optional[str] = Field(None, max_length=64)


class RegisterCollegePayload(BaseModel):
    college_name: str = Field(..., min_length=2, max_length=200)
    college_slug: str = Field(..., min_length=2, max_length=32)
    username: str = Field("admin", min_length=2, max_length=64)
    temp_password: str = Field(..., min_length=6, max_length=128)


class ChangePasswordPayload(BaseModel):
    current_password: Optional[str] = Field(None, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


class SwitchModePayload(BaseModel):
    mode: str = Field(..., pattern="^(live|demo)$")
    mark_welcome_done: bool = False


class SkipOnboardingPayload(BaseModel):
    skipped: bool = True


class SlotItem(BaseModel):
    start: str = Field(..., min_length=4, max_length=5)
    end: str = Field(..., min_length=4, max_length=5)
    label: Optional[str] = None


class BreakItem(BaseModel):
    after_slot: int = Field(..., ge=0, le=20)
    name: str = Field(..., min_length=1, max_length=60)
    start: str = Field(..., min_length=4, max_length=5)
    end: str = Field(..., min_length=4, max_length=5)
    label: Optional[str] = None


class SettingsPayload(BaseModel):
    working_days: List[str] = Field(..., min_length=1)
    saturday_mode: str = Field(..., pattern="^(Off|Half Day|Full Day)$")
    slots: List[SlotItem] = Field(..., min_length=1, max_length=14)
    breaks: List[BreakItem] = Field(default_factory=list, max_length=8)
    solver_time_limit: int = Field(120, ge=10, le=600)
    max_classes_per_day_faculty: int = Field(5, ge=1, le=12)
    max_classes_per_week_faculty: int = Field(25, ge=1, le=60)
    max_lab_hours_per_day_course: int = Field(3, ge=0, le=10)
    max_daily_lectures_per_subject: int = Field(1, ge=1, le=6)
    max_gap_hours_per_day_course: int = Field(1, ge=0, le=6)
    min_classes_per_day_course: int = Field(1, ge=0, le=6)


class SolverStartPayload(BaseModel):
    mode: str = Field("compact", pattern="^(compact|flexible)$")
    label: Optional[str] = Field(None, max_length=160)


class VersionUpdatePayload(BaseModel):
    label: Optional[str] = Field(None, min_length=1, max_length=200)
    status: Optional[str] = Field(None, pattern="^(Draft|Published)$")


class FacultyAvailabilityPayload(BaseModel):
    mode: str = Field("default", pattern="^(default|custom)$")
    faculty_type: str = Field("Regular", pattern="^(Regular|Visiting)$")
    earliest_slot: int = Field(0, ge=0, le=20)
    latest_slot: Optional[int] = Field(None, ge=0, le=20)
    unavailable_days: List[str] = Field(default_factory=list)
    unavailable_slots: Dict[str, List[int]] = Field(default_factory=dict)


class MovePreviewPayload(BaseModel):
    assignment_id: int
    target_day: int = Field(..., ge=0, le=6)
    target_slot: int = Field(..., ge=0, le=20)
    view_kind: str = Field("course", pattern="^(course|faculty|lab)$")
    entity_id: str = Field(..., min_length=1, max_length=100)


class MoveExecutePayload(MovePreviewPayload):
    force: bool = False


# --- Helpers ---
def _build_auth_response_for_context(
    payload: Optional[dict],
    authenticated: bool,
    configured: bool,
    mdb: Optional[Session] = None,
) -> Dict[str, Any]:
    enabled = is_auth_enabled()
    slug = (payload or {}).get("cid") or MSSU_SLUG
    mode = (payload or {}).get("mode") or "live"
    username = (payload or {}).get("sub") if authenticated else None
    user_id = (payload or {}).get("uid")
    role = (payload or {}).get("role") or "admin"

    college_name = "MSSU" if slug == MSSU_SLUG else slug.upper()
    is_legacy_mssu = slug == MSSU_SLUG
    must_change_password = False
    has_completed_welcome = is_legacy_mssu
    onboarding_skipped = False
    demo_initialized = False
    demo_enabled = True

    def _populate(session: Session) -> None:
        nonlocal college_name, is_legacy_mssu, has_completed_welcome, onboarding_skipped
        nonlocal demo_initialized, demo_enabled, must_change_password, role
        college = session.query(College).filter(College.slug == slug).first()
        if college:
            college_name = college.name
            is_legacy_mssu = bool(college.is_legacy_mssu)
            has_completed_welcome = bool(college.has_completed_welcome)
            onboarding_skipped = bool(college.onboarding_skipped)
            demo_initialized = bool(college.demo_initialized)
            demo_enabled = bool(college.demo_enabled)
            if authenticated and user_id is not None:
                user = session.query(TenantUser).filter(TenantUser.id == user_id, TenantUser.college_id == college.id).first()
                if user:
                    must_change_password = bool(user.must_change_password)
                    role = user.role or role

    if mdb is not None:
        _populate(mdb)
    else:
        with open_master_session() as session:
            _populate(session)

    return {
        "auth_enabled": enabled,
        "configured": configured,
        "env_managed": bool(get_env_admin_password()),
        "authenticated": authenticated,
        "username": username,
        "college_slug": slug,
        "college_name": college_name,
        "is_legacy_mssu": is_legacy_mssu,
        "role": role,
        "mode": mode,
        "db_label": get_tenant_db_label(slug, mode),
        "must_change_password": must_change_password,
        "has_completed_welcome": has_completed_welcome,
        "onboarding_skipped": onboarding_skipped,
        "demo_initialized": demo_initialized,
        "demo_enabled": demo_enabled,
    }


def _compute_onboarding_status(slug: str) -> Dict[str, Any]:
    """Compute real 9-step Live Mode checklist strictly from the college's Live DB."""
    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        settings_done = bool(college.onboarding_settings_done) if college else False
        avail_reviewed = bool(college.onboarding_availability_done) if college else False
        skipped = bool(college.onboarding_skipped) if college else False
        has_completed_welcome = bool(college.has_completed_welcome) if college else False
        is_legacy_mssu = bool(college.is_legacy_mssu) if college else (slug == MSSU_SLUG)

    with open_tenant_session(slug, "live") as ldb:
        entities = load_entities_dict(ldb)
        settings = get_or_create_settings(ldb).to_dict()
        precheck = run_precheck(entities, settings)
        versions_count = ldb.query(TimetableVersion).count()

    has_custom_avail = any(
        (f.get("availability") or {}).get("mode") == "custom" for f in entities["faculty"]
    )
    has_faculty = len(entities["faculty"]) > 0
    has_courses = len(entities["courses"]) > 0
    has_subjects = len(entities["subjects"]) > 0
    has_rooms = len(entities["rooms"]) > 0
    has_labs = len(entities["labs"]) > 0
    data_ready = bool(precheck["ready"]) and has_courses and has_subjects and has_faculty and has_rooms

    steps = [
        {
            "step": 1,
            "id": "settings",
            "title": "Configure College Settings",
            "tooltip": "Set working days (Mon–Sat), Saturday mode, daily slot timings, breaks, and workload caps.",
            "completed": settings_done,
            "target_section": "settings",
            "csv_table": None,
        },
        {
            "step": 2,
            "id": "courses",
            "title": "Add Courses",
            "tooltip": "Define departments, programs, and student divisions that need weekly schedules.",
            "completed": has_courses,
            "target_section": "data",
            "target_tab": "courses",
            "csv_table": "courses",
        },
        {
            "step": 3,
            "id": "faculty",
            "title": "Add Faculty",
            "tooltip": "Add teaching staff and list the subject IDs each faculty member is eligible to teach.",
            "completed": has_faculty,
            "target_section": "data",
            "target_tab": "faculty",
            "csv_table": "faculty",
        },
        {
            "step": 4,
            "id": "subjects",
            "title": "Add Subjects",
            "tooltip": "Enter theory lecture hours, practical lab hours, and core morning priorities per course.",
            "completed": has_subjects,
            "target_section": "data",
            "target_tab": "subjects",
            "csv_table": "subjects",
        },
        {
            "step": 5,
            "id": "rooms",
            "title": "Add Classrooms",
            "tooltip": "Add dedicated or shared lecture rooms with seating capacities.",
            "completed": has_rooms,
            "target_section": "data",
            "target_tab": "rooms",
            "csv_table": "rooms",
        },
        {
            "step": 6,
            "id": "labs",
            "title": "Add Laboratories",
            "tooltip": "Map computer and engineering laboratories to practical subject IDs.",
            "completed": has_labs,
            "target_section": "data",
            "target_tab": "labs",
            "csv_table": "labs",
        },
        {
            "step": 7,
            "id": "availability",
            "title": "Configure Faculty Availability",
            "tooltip": "Set visiting or commuter arrival/departure windows and unavailable days, or confirm all faculty are full-time.",
            "completed": has_custom_avail or (avail_reviewed and has_faculty),
            "target_section": "data",
            "target_tab": "faculty",
            "csv_table": None,
        },
        {
            "step": 8,
            "id": "validate",
            "title": "Validate Data",
            "tooltip": "Confirm there are zero missing faculty mappings, missing labs, or capacity deficits.",
            "completed": data_ready,
            "target_section": "overview",
            "csv_table": None,
        },
        {
            "step": 9,
            "id": "generate",
            "title": "Generate First Timetable",
            "tooltip": "Run the OR-Tools CP-SAT solver to create and save your first clash-free schedule.",
            "completed": versions_count > 0,
            "target_section": "generator",
            "csv_table": None,
        },
    ]

    completed_count = sum(1 for s in steps if s["completed"])
    progress_pct = round((completed_count / len(steps)) * 100)
    return {
        "college_slug": slug,
        "is_legacy_mssu": is_legacy_mssu,
        "has_completed_welcome": has_completed_welcome,
        "skipped": skipped,
        "completed_count": completed_count,
        "total_steps": len(steps),
        "progress_pct": progress_pct,
        "all_completed": completed_count == len(steps),
        "steps": steps,
    }


# --- Public Health & College Directory ---
@app.get("/api/health")
def health_check():
    return {"status": "ok", "version": "6.1.0"}


@app.get("/api/workspace/colleges")
def list_colleges():
    """Return minimal non-sensitive active college directory (slug + name) for login selection."""
    with open_master_session() as mdb:
        rows = (
            mdb.query(College)
            .filter(College.status == "Active")
            .order_by(College.is_legacy_mssu.desc(), College.name.asc())
            .all()
        )
        return [
            {
                "slug": c.slug,
                "name": c.name,
                "is_legacy_mssu": bool(c.is_legacy_mssu),
            }
            for c in rows
            if not is_college_expired(c)
        ]


# --- Auth Routes ---
@app.get("/api/auth/status")
def auth_status(request: Request):
    enabled = is_auth_enabled()
    token = extract_bearer_token(request)
    payload = verify_active_session(token or "") if token else None
    if payload and payload.get("stype") == "super_admin":
        payload = None

    with open_readonly_tenant_session(MSSU_SLUG, "live") as ldb:
        mssu_configured = is_admin_configured(ldb)

    with open_master_session() as mdb:
        master_has_user = mdb.query(TenantUser).first() is not None
        configured = mssu_configured or master_has_user

        if payload is not None:
            return _build_auth_response_for_context(payload, authenticated=True, configured=configured, mdb=mdb)

        if not enabled and not token:
            # Testing fallback opens existing MSSU directly in Live Mode when no token is attached
            return _build_auth_response_for_context(
                {"sub": "admin", "cid": MSSU_SLUG, "mode": "live", "uid": None, "role": "admin"},
                authenticated=True,
                configured=configured,
                mdb=mdb,
            )

        return _build_auth_response_for_context(None, authenticated=False, configured=configured, mdb=mdb)


@app.post("/api/auth/setup")
def auth_setup(body: AuthPasswordPayload, request: Request, response: Response):
    with open_tenant_session(MSSU_SLUG, "live") as ldb:
        if is_admin_configured(ldb):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Admin password is already configured.",
            )
        pw_hash = hash_password(body.password)
        ldb.add(AdminAccount(id=1, username="admin", password_hash=pw_hash))
        ldb.commit()

    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == MSSU_SLUG).first()
        user_id = None
        if college:
            existing_user = mdb.query(TenantUser).filter(
                TenantUser.college_id == college.id, TenantUser.username == "admin"
            ).first()
            if not existing_user:
                new_user = TenantUser(
                    college_id=college.id,
                    username="admin",
                    password_hash=pw_hash,
                    role="admin",
                    must_change_password=False,
                    is_active=True,
                )
                mdb.add(new_user)
                mdb.commit()
                mdb.refresh(new_user)
                user_id = new_user.id
            else:
                existing_user.password_hash = pw_hash
                existing_user.must_change_password = False
                mdb.commit()
                user_id = existing_user.id

    token = create_tracked_session(
        username="admin",
        subject_type="college_user",
        user_id=user_id,
        role="admin",
        college_slug=MSSU_SLUG,
        mode="live",
    )
    return {
        "token": browser_session.issue(request, response, token),
        "username": "admin",
        "college_slug": MSSU_SLUG,
        "mode": "live",
        "must_change_password": False,
        "has_completed_welcome": True,
    }


@app.post("/api/auth/register-college")
def register_college(_body: RegisterCollegePayload):
    """Public college self-registration is disabled. Only the platform Super Admin can provision colleges."""
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Public college registration is disabled. Contact the platform Super Admin to create your college workspace.",
    )


@app.post("/api/auth/login")
def auth_login(body: AuthPasswordPayload, request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    check_login_rate_limit(f"col:{client_ip}")

    try:
        slug = validate_college_slug(body.college_slug or MSSU_SLUG)
        username = validate_user_id(body.username or "admin")
    except ValueError:
        record_login_failure(f"col:{client_ip}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid college code, User ID, or password.")

    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        if not college:
            record_login_failure(f"col:{client_ip}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid college code, User ID, or password.",
            )

        if (college.status or "Active") != "Active":
            write_audit_log(
                "college_user.login_blocked_inactive",
                actor_type="college_user",
                actor_label=username,
                college_slug=slug,
                status="warning",
                details={"reason": "college_inactive"},
                ip_address=client_ip,
                mdb=mdb,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This college account is currently inactive. Please contact the platform Super Admin.",
            )

        if is_college_expired(college):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This college's access period has expired. Please contact the platform Super Admin.",
            )

        if (college.provisioning_status or "Ready") != "Ready":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="This college workspace is still being provisioned. Please try again shortly.",
            )

        user = (
            mdb.query(TenantUser)
            .filter(
                TenantUser.college_id == college.id,
                TenantUser.username == username,
            )
            .first()
        )

        if user and user.is_locked:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is locked. Please contact the platform Super Admin.",
            )
        if user and not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account has been deactivated. Please contact the platform Super Admin.",
            )

        valid = False
        must_change_pw = False
        has_completed_welcome = bool(college.has_completed_welcome)
        user_id = user.id if user else None
        role = user.role if user else "admin"

        env_pw = get_env_admin_password()
        if slug == MSSU_SLUG and env_pw and hmac.compare_digest(body.password.encode("utf-8"), env_pw.encode("utf-8")):
            valid = True
        elif user and verify_password(body.password, user.password_hash):
            valid = True
            must_change_pw = bool(user.must_change_password)
        elif slug == MSSU_SLUG and user is None:
            with open_readonly_tenant_session(MSSU_SLUG, "live") as ldb:
                account = ldb.query(AdminAccount).filter(AdminAccount.id == 1).first()
                if account and verify_password(body.password, account.password_hash):
                    valid = True

        if not valid:
            record_login_failure(f"col:{client_ip}")
            write_audit_log(
                "college_user.login_failed",
                actor_type="college_user",
                actor_label=username,
                college_slug=slug,
                status="failed",
                details={"reason": "invalid_credentials"},
                ip_address=client_ip,
                mdb=mdb,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid college code, User ID, or password.",
            )

        now = utc_now()
        college.last_login_at = now
        if user:
            user.last_login_at = now

        # MSSU always opens directly in Live Mode with original data preserved
        initial_mode = "live"
        clear_login_failures(f"col:{client_ip}")
        token = create_tracked_session(
            username=username,
            subject_type="college_user",
            user_id=user_id,
            role=role,
            college_slug=slug,
            mode=initial_mode,
            ip_address=client_ip,
            user_agent=request.headers.get("User-Agent", ""),
            mdb=mdb,
        )
        write_audit_log(
            "college_user.login_success",
            actor_type="college_user",
            actor_id=user_id,
            actor_label=username,
            college_slug=slug,
            target_type="college",
            target_id=slug,
            details={"role": role},
            ip_address=client_ip,
            mdb=mdb,
        )
        return {
            "token": browser_session.issue(request, response, token),
            "username": username,
            "college_slug": slug,
            "college_name": college.name,
            "is_legacy_mssu": bool(college.is_legacy_mssu),
            "mode": initial_mode,
            "demo_enabled": bool(college.demo_enabled),
            "must_change_password": must_change_pw,
            "has_completed_welcome": has_completed_welcome,
        }


@app.post("/api/auth/change-password")
def change_password(body: ChangePasswordPayload, request: Request, response: Response, ctx: dict = Depends(require_admin)):
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    uid = ctx.get("uid")
    username = ctx.get("sub", "admin")
    mode = validate_env_mode(ctx.get("mode", "live"))

    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        if not college:
            raise HTTPException(404, "College not found.")
        user = (
            mdb.query(TenantUser).filter(TenantUser.id == uid, TenantUser.college_id == college.id).first()
            if uid is not None
            else mdb.query(TenantUser).filter(TenantUser.college_id == college.id, TenantUser.username == username).first()
        )
        if not user:
            raise HTTPException(404, "Admin user record not found.")

        if not user.must_change_password:
            if not body.current_password or not verify_password(body.current_password, user.password_hash):
                raise HTTPException(status_code=400, detail="Current password is incorrect.")

        user.password_hash = hash_password(body.new_password)
        user.must_change_password = False
        mdb.commit()
        user_id = user.id
        role = user.role or "admin"
        has_completed_welcome = bool(college.has_completed_welcome)
        write_audit_log(
            "college_user.password_changed",
            actor_type="college_user",
            actor_id=user_id,
            actor_label=username,
            college_slug=slug,
            target_type="user",
            target_id=str(user_id),
            ip_address=request.client.host if request.client else "",
            mdb=mdb,
        )

    revoke_session_by_jti(ctx.get("jti"))
    token = create_tracked_session(
        username=username,
        subject_type="college_user",
        user_id=user_id,
        role=role,
        college_slug=slug,
        mode=mode,
        ip_address=request.client.host if request.client else "",
        user_agent=request.headers.get("User-Agent", ""),
    )
    return {
        "ok": True,
        "token": browser_session.issue(request, response, token),
        "must_change_password": False,
        "has_completed_welcome": has_completed_welcome,
    }


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    browser_session.clear(request, response)
    token = extract_bearer_token(request)
    if token:
        payload = verify_session_token(token)
        if payload and payload.get("jti"):
            with open_master_session() as mdb:
                revoke_session_by_jti(payload["jti"], mdb=mdb)
                write_audit_log(
                    "college_user.logout",
                    actor_type="college_user",
                    actor_id=payload.get("uid"),
                    actor_label=payload.get("sub", ""),
                    college_slug=payload.get("cid"),
                    ip_address=request.client.host if request.client else "",
                    mdb=mdb,
                )
    return {"ok": True}


# --- Workspace Environment Mode, Demo Reset & Live Onboarding Routes ---
@app.post("/api/workspace/mode")
def switch_workspace_mode(body: SwitchModePayload, request: Request, response: Response, ctx: dict = Depends(require_admin)):
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    target_mode = validate_env_mode(body.mode)
    username = ctx.get("sub", "admin")
    uid = ctx.get("uid")
    role = ctx.get("role", "admin")

    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        if not college:
            raise HTTPException(404, "College not found.")
        if target_mode == "demo" and not college.demo_enabled:
            raise HTTPException(403, "Demo Mode is disabled for this college by the platform Super Admin.")

    # Lazily create & seed demo DB when entering demo mode for the first time
    if target_mode == "demo":
        with open_tenant_session(slug, "demo") as _ddb:
            pass
    else:
        with open_tenant_session(slug, "live") as _ldb:
            pass

    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        if not college:
            raise HTTPException(404, "College not found.")
        if body.mark_welcome_done and not college.has_completed_welcome:
            college.has_completed_welcome = True
            mdb.commit()
            mdb.refresh(college)
        college_name = college.name
        is_legacy_mssu = bool(college.is_legacy_mssu)
        has_completed_welcome = bool(college.has_completed_welcome)
        onboarding_skipped = bool(college.onboarding_skipped)
        demo_initialized = bool(college.demo_initialized)

    revoke_session_by_jti(ctx.get("jti"))
    new_token = create_tracked_session(
        username=username,
        subject_type="college_user",
        user_id=uid,
        role=role,
        college_slug=slug,
        mode=target_mode,
        ip_address=request.client.host if request.client else "",
        user_agent=request.headers.get("User-Agent", ""),
    )
    return {
        "ok": True,
        "token": browser_session.issue(request, response, new_token),
        "college_slug": slug,
        "college_name": college_name,
        "is_legacy_mssu": is_legacy_mssu,
        "mode": target_mode,
        "db_label": get_tenant_db_label(slug, target_mode),
        "has_completed_welcome": has_completed_welcome,
        "onboarding_skipped": onboarding_skipped,
        "demo_initialized": demo_initialized,
    }


@app.post("/api/workspace/demo/reset")
def reset_demo_data(ctx: dict = Depends(require_admin)):
    """Reset ONLY the authenticated college's isolated demo database."""
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    summary = reset_college_demo_database(slug)
    return {
        "ok": True,
        "college_slug": slug,
        "mode": "demo",
        "summary": summary,
        "message": "Demo data reset to the original fictional engineering college dataset.",
    }


@app.get("/api/workspace/onboarding")
def get_onboarding_checklist(ctx: dict = Depends(require_admin)):
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    return _compute_onboarding_status(slug)


@app.post("/api/workspace/onboarding/skip")
def set_onboarding_skipped(body: SkipOnboardingPayload, ctx: dict = Depends(require_admin)):
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        if not college:
            raise HTTPException(404, "College not found.")
        college.onboarding_skipped = bool(body.skipped)
        college.has_completed_welcome = True
        mdb.commit()
    return _compute_onboarding_status(slug)


@app.post("/api/workspace/onboarding/review-availability")
def mark_availability_reviewed(ctx: dict = Depends(require_admin)):
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == slug).first()
        if not college:
            raise HTTPException(404, "College not found.")
        college.onboarding_availability_done = True
        mdb.commit()
    return _compute_onboarding_status(slug)


# --- Entity Data & CRUD Routes ---
def _validate_table_name(table_name: str) -> str:
    if table_name not in ALLOWED_TABLES:
        raise HTTPException(status_code=400, detail=f"Invalid table '{table_name}'.")
    return table_name


@app.get("/api/data/{table_name}", dependencies=[Depends(require_admin)])
def get_table_data(table_name: str, db: Session = Depends(get_tenant_db)):
    table = _validate_table_name(table_name)
    return load_entities_dict(db)[table]


@app.post("/api/data/{table_name}", dependencies=[Depends(require_admin)])
def create_row(table_name: str, payload: Dict[str, Any], db: Session = Depends(get_tenant_db)):
    table = _validate_table_name(table_name)
    try:
        if table == "courses":
            cid = str(payload.get("course_id", "")).strip()
            cname = str(payload.get("course_name", "")).strip()
            if not cid or not cname:
                raise HTTPException(400, "course_id and course_name are required.")
            if db.query(Course).filter(Course.course_id == cid).first():
                raise HTTPException(409, f"Course '{cid}' already exists.")
            db.add(Course(course_id=cid, course_name=cname))

        elif table == "subjects":
            cid = str(payload.get("course_id", "")).strip()
            sid = str(payload.get("subject_id", "")).strip()
            sname = str(payload.get("subject_name", "")).strip()
            if not cid or not sid or not sname:
                raise HTTPException(400, "course_id, subject_id, and subject_name are required.")
            if not db.query(Course).filter(Course.course_id == cid).first():
                raise HTTPException(400, f"Course '{cid}' does not exist.")
            if db.query(Subject).filter(Subject.course_id == cid, Subject.subject_id == sid).first():
                raise HTTPException(409, f"Subject '{sid}' already exists for course '{cid}'.")
            db.add(Subject(
                course_id=cid,
                subject_id=sid,
                subject_name=sname,
                lecture_hours=max(0, int(payload.get("lecture_hours", 0))),
                lab_hours=max(0, int(payload.get("lab_hours", 0))),
                is_elective=str(payload.get("is_elective", "N")).strip().upper() or "N",
                elective_group=str(payload.get("elective_group", "")).strip(),
                is_core="Y" if str(payload.get("is_core", "N")).strip().upper() == "Y" else "N",
            ))

        elif table == "faculty":
            fid = str(payload.get("faculty_id", "")).strip()
            fname = str(payload.get("faculty_name", "")).strip()
            subs = ", ".join(split_csv_list(payload.get("subjects", "")))
            if not fid or not fname:
                raise HTTPException(400, "faculty_id and faculty_name are required.")
            if db.query(Faculty).filter(Faculty.faculty_id == fid).first():
                raise HTTPException(409, f"Faculty '{fid}' already exists.")
            db.add(Faculty(faculty_id=fid, faculty_name=fname, subjects=subs))

        elif table == "rooms":
            rid = str(payload.get("room_id", "")).strip()
            if not rid:
                raise HTTPException(400, "room_id is required.")
            if db.query(Room).filter(Room.room_id == rid).first():
                raise HTTPException(409, f"Room '{rid}' already exists.")
            db.add(Room(
                room_id=rid,
                capacity=max(1, int(payload.get("capacity", 40))),
                course_id=str(payload.get("course_id", "")).strip(),
            ))

        elif table == "labs":
            lid = str(payload.get("lab_id", "")).strip()
            if not lid:
                raise HTTPException(400, "lab_id is required.")
            if db.query(Lab).filter(Lab.lab_id == lid).first():
                raise HTTPException(409, f"Lab '{lid}' already exists.")
            db.add(Lab(
                lab_id=lid,
                subject_id=", ".join(split_csv_list(payload.get("subject_id", ""))),
                capacity=max(1, int(payload.get("capacity", 40))),
            ))

        db.commit()
        return {"ok": True, "rows": load_entities_dict(db)[table]}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not create record: {exc}")


@app.put("/api/data/{table_name}", dependencies=[Depends(require_admin)])
def update_row(table_name: str, payload: Dict[str, Any], db: Session = Depends(get_tenant_db)):
    table = _validate_table_name(table_name)
    try:
        if table == "courses":
            cid = str(payload.get("course_id", "")).strip()
            row = db.query(Course).filter(Course.course_id == cid).first()
            if not row:
                raise HTTPException(404, f"Course '{cid}' not found.")
            row.course_name = str(payload.get("course_name", row.course_name)).strip()

        elif table == "subjects":
            cid = str(payload.get("course_id", "")).strip()
            sid = str(payload.get("subject_id", "")).strip()
            row = db.query(Subject).filter(Subject.course_id == cid, Subject.subject_id == sid).first()
            if not row:
                raise HTTPException(404, f"Subject '{sid}' in '{cid}' not found.")
            row.subject_name = str(payload.get("subject_name", row.subject_name)).strip()
            row.lecture_hours = max(0, int(payload.get("lecture_hours", row.lecture_hours)))
            row.lab_hours = max(0, int(payload.get("lab_hours", row.lab_hours)))
            row.is_elective = str(payload.get("is_elective", row.is_elective)).strip().upper() or "N"
            row.elective_group = str(payload.get("elective_group", row.elective_group)).strip()
            row.is_core = "Y" if str(payload.get("is_core", getattr(row, "is_core", "N"))).strip().upper() == "Y" else "N"

        elif table == "faculty":
            fid = str(payload.get("faculty_id", "")).strip()
            row = db.query(Faculty).filter(Faculty.faculty_id == fid).first()
            if not row:
                raise HTTPException(404, f"Faculty '{fid}' not found.")
            row.faculty_name = str(payload.get("faculty_name", row.faculty_name)).strip()
            row.subjects = ", ".join(split_csv_list(payload.get("subjects", row.subjects)))

        elif table == "rooms":
            rid = str(payload.get("room_id", "")).strip()
            row = db.query(Room).filter(Room.room_id == rid).first()
            if not row:
                raise HTTPException(404, f"Room '{rid}' not found.")
            row.capacity = max(1, int(payload.get("capacity", row.capacity)))
            row.course_id = str(payload.get("course_id", "")).strip()

        elif table == "labs":
            lid = str(payload.get("lab_id", "")).strip()
            row = db.query(Lab).filter(Lab.lab_id == lid).first()
            if not row:
                raise HTTPException(404, f"Lab '{lid}' not found.")
            row.subject_id = ", ".join(split_csv_list(payload.get("subject_id", row.subject_id)))
            row.capacity = max(1, int(payload.get("capacity", row.capacity)))

        db.commit()
        return {"ok": True, "rows": load_entities_dict(db)[table]}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Could not update record: {exc}")


@app.delete("/api/data/{table_name}", dependencies=[Depends(require_admin)])
def delete_row(table_name: str, request: Request, db: Session = Depends(get_tenant_db)):
    table = _validate_table_name(table_name)
    qp = request.query_params
    if table == "courses":
        cid = qp.get("course_id", "").strip()
        row = db.query(Course).filter(Course.course_id == cid).first()
    elif table == "subjects":
        cid = qp.get("course_id", "").strip()
        sid = qp.get("subject_id", "").strip()
        row = db.query(Subject).filter(Subject.course_id == cid, Subject.subject_id == sid).first()
    elif table == "faculty":
        fid = qp.get("faculty_id", "").strip()
        row = db.query(Faculty).filter(Faculty.faculty_id == fid).first()
    elif table == "rooms":
        rid = qp.get("room_id", "").strip()
        row = db.query(Room).filter(Room.room_id == rid).first()
    else:
        lid = qp.get("lab_id", "").strip()
        row = db.query(Lab).filter(Lab.lab_id == lid).first()

    if not row:
        raise HTTPException(404, "Record not found.")
    db.delete(row)
    db.commit()
    return {"ok": True, "rows": load_entities_dict(db)[table]}


@app.put("/api/faculty/{faculty_id}/availability")
def update_faculty_availability(
    faculty_id: str,
    body: FacultyAvailabilityPayload,
    ctx: dict = Depends(require_admin),
    db: Session = Depends(get_tenant_db),
):
    row = db.query(Faculty).filter(Faculty.faculty_id == faculty_id.strip()).first()
    if not row:
        raise HTTPException(404, f"Faculty '{faculty_id}' not found.")
    if body.mode == "default":
        row.availability_json = ""
    else:
        if body.latest_slot is not None and body.latest_slot < body.earliest_slot:
            raise HTTPException(400, "Latest available slot cannot be earlier than earliest available slot.")
        normalized = parse_faculty_availability(body.model_dump())
        row.availability_json = json.dumps(normalized)
    db.commit()

    # Only mark Live onboarding Step 7 complete when editing Live data (never from Demo Mode)
    if ctx.get("mode") == "live" and body.mode == "custom":
        slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == slug).first()
            if college and not college.onboarding_availability_done:
                college.onboarding_availability_done = True
                mdb.commit()

    return {
        "ok": True,
        "faculty_id": row.faculty_id,
        "availability": parse_faculty_availability(row.availability_json),
        "rows": load_entities_dict(db)["faculty"],
    }


# --- CSV Dry-Run Preview & Import ---
@app.post("/api/upload/{table_name}/preview", dependencies=[Depends(require_admin)])
async def preview_csv_upload(table_name: str, file: UploadFile = File(...)):
    table = _validate_table_name(table_name)
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "CSV file exceeds 5 MB limit.")
    return parse_and_validate_csv(table, raw)


@app.post("/api/upload/{table_name}", dependencies=[Depends(require_admin)])
async def upload_csv(table_name: str, file: UploadFile = File(...), db: Session = Depends(get_tenant_db)):
    table = _validate_table_name(table_name)
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "CSV file exceeds 5 MB limit.")
    parsed = parse_and_validate_csv(table, raw)
    if parsed["errors"]:
        raise HTTPException(400, "; ".join(parsed["errors"]))

    model_map = {
        "courses": Course,
        "subjects": Subject,
        "faculty": Faculty,
        "rooms": Room,
        "labs": Lab,
    }
    model = model_map[table]
    try:
        saved_fac_avail = {}
        saved_sub_core = {}
        if table == "faculty":
            saved_fac_avail = {f.faculty_id: f.availability_json for f in db.query(Faculty).all() if f.availability_json}
        elif table == "subjects":
            saved_sub_core = {
                (s.course_id, s.subject_id): getattr(s, "is_core", "N") or "N"
                for s in db.query(Subject).all()
            }

        db.query(model).delete()
        rows_to_insert = parsed["valid_rows"]
        if table == "subjects":
            valid_cids = {c.course_id for c in db.query(Course).all()}
            filtered = [r for r in rows_to_insert if r["course_id"] in valid_cids]
            dropped = len(rows_to_insert) - len(filtered)
            if dropped > 0:
                parsed["warnings"].append(
                    f"Excluded {dropped} subject row(s) referencing courses not yet in Courses table."
                )
            has_core_col = b"is_core" in raw.splitlines()[0].lower() if raw else False
            for r in filtered:
                if not has_core_col and (r["course_id"], r["subject_id"]) in saved_sub_core:
                    r["is_core"] = saved_sub_core[(r["course_id"], r["subject_id"])]
            rows_to_insert = filtered
        elif table == "faculty":
            for r in rows_to_insert:
                if r["faculty_id"] in saved_fac_avail:
                    r["availability_json"] = saved_fac_avail[r["faculty_id"]]

        for row in rows_to_insert:
            db.add(model(**row))
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(400, f"Database import failed: {exc}")

    return {
        "ok": True,
        "imported": len(rows_to_insert),
        "skipped": len(parsed["skipped_rows"]),
        "warnings": parsed["warnings"],
        "rows": load_entities_dict(db)[table],
    }


@app.get("/api/samples/{table_name}")
def download_sample_csv(table_name: str):
    table = _validate_table_name(table_name)
    base_real = os.path.realpath(SAMPLES_DIR)
    candidate = os.path.realpath(os.path.join(SAMPLES_DIR, f"{table}.csv"))
    if not candidate.startswith(base_real + os.sep) or not os.path.exists(candidate):
        raise HTTPException(404, "Sample CSV not found.")
    return FileResponse(candidate, filename=f"{table}.csv", media_type="text/csv")


# --- Pre-Check & Settings ---
@app.get("/api/precheck", dependencies=[Depends(require_admin)])
def get_precheck(db: Session = Depends(get_tenant_db)):
    entities = load_entities_dict(db)
    settings = get_or_create_settings(db).to_dict()
    return run_precheck(entities, settings)


@app.get("/api/settings", dependencies=[Depends(require_admin)])
def get_settings(db: Session = Depends(get_tenant_db)):
    return get_or_create_settings(db).to_dict()


@app.put("/api/settings")
def update_settings(
    body: SettingsPayload,
    ctx: dict = Depends(require_admin),
    db: Session = Depends(get_tenant_db),
):
    allowed_days = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"}
    days = [d for d in body.working_days if d in allowed_days]
    if not days:
        raise HTTPException(400, "At least one valid working day is required.")

    slots_out = []
    for idx, sl in enumerate(body.slots):
        slots_out.append({
            "index": idx,
            "start": sl.start,
            "end": sl.end,
            "label": (sl.label or format_slot_label(sl.start, sl.end)).strip(),
        })

    breaks_out = []
    for br in body.breaks:
        if br.after_slot > len(slots_out):
            raise HTTPException(400, f"Break '{br.name}' references slot #{br.after_slot}, which exceeds {len(slots_out)} slots.")
        breaks_out.append({
            "after_slot": br.after_slot,
            "name": br.name.strip(),
            "start": br.start,
            "end": br.end,
            "label": (br.label or format_slot_label(br.start, br.end)).strip(),
        })

    s = get_or_create_settings(db)
    s.working_days_json = json.dumps(days)
    s.saturday_mode = body.saturday_mode
    s.slots_json = json.dumps(slots_out)
    s.breaks_json = json.dumps(breaks_out)
    s.solver_time_limit = body.solver_time_limit
    s.max_classes_per_day_faculty = body.max_classes_per_day_faculty
    s.max_classes_per_week_faculty = body.max_classes_per_week_faculty
    s.max_lab_hours_per_day_course = body.max_lab_hours_per_day_course
    s.max_daily_lectures_per_subject = body.max_daily_lectures_per_subject
    s.max_gap_hours_per_day_course = body.max_gap_hours_per_day_course
    s.min_classes_per_day_course = body.min_classes_per_day_course
    db.commit()
    db.refresh(s)

    # Mark onboarding Step 1 complete ONLY when saving Live settings (never from Demo Mode)
    if ctx.get("mode") == "live":
        slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
        with open_master_session() as mdb:
            college = mdb.query(College).filter(College.slug == slug).first()
            if college and not college.onboarding_settings_done:
                college.onboarding_settings_done = True
                mdb.commit()

    return s.to_dict()


# --- In-Process Async Solver & SSE Streaming (Isolated per college_slug + mode) ---
def _run_solver_job(job: SolverJob, entities: Dict[str, Any], settings: Dict[str, Any]) -> None:
    try:
        result = solve_timetable_ortools(
            entities=entities,
            settings=settings,
            mode=job.mode,
            log_fn=job.emit_log,
            cancel_event=job.cancel_event,
            accept_best_event=job.accept_best_event,
            progress_fn=job.emit_progress,
        )
        if result["cancelled"]:
            job.finish("cancelled", error=result["error"])
            return
        if not result["success"]:
            job.finish("failed", error=result["error"], metrics=result.get("metrics"))
            return

        metrics = result.get("metrics") or {}
        effective_mode = metrics.get("effective_mode", job.mode)

        with open_tenant_session(job.college_slug, job.env_mode) as db:
            count = db.query(TimetableVersion).count()
            mode_tag = (
                "Best-Effort"
                if effective_mode == "best_effort"
                else effective_mode.title()
            )
            prefix = "DEMO — " if job.env_mode == "demo" else ""
            label = job.label or f"{prefix}Schedule #{count + 1} ({mode_tag})"
            ver = TimetableVersion(
                label=label,
                status="Draft",
                mode=effective_mode,
                settings_snapshot_json=json.dumps(settings),
                workload_report_json=json.dumps(result["workload_report"]),
                metrics_json=json.dumps(metrics),
                entities_snapshot_json=json.dumps(entities),
                solver_logs="\n".join(job.logs),
            )
            db.add(ver)
            db.flush()
            for a in result["assignments"]:
                db.add(TimetableAssignment(version_id=ver.id, **a))
            db.commit()
            version_id = ver.id

        job.emit_log(f"Saved snapshot '{label}' (ID #{version_id}) in {job.env_mode.upper()} environment.")
        job.finish("completed", version_id=version_id, metrics=metrics)
    except Exception as exc:
        job.emit_log(f"Unexpected solver error: {exc}")
        job.finish("failed", error=str(exc))


@app.post("/api/solver/start")
def start_solver(
    body: SolverStartPayload,
    ctx: dict = Depends(require_admin),
    db: Session = Depends(get_tenant_db),
):
    slug = validate_college_slug(ctx.get("cid", MSSU_SLUG))
    env_mode = validate_env_mode(ctx.get("mode", "live"))

    with _jobs_lock:
        # Block concurrent runs only within the SAME (college_slug, env_mode)
        if any(
            j.status == "running" and j.college_slug == slug and j.env_mode == env_mode
            for j in _active_jobs.values()
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A timetable generation job is already running in this workspace. Wait for it to finish or cancel it first.",
            )
        finished_ids = [jid for jid, j in _active_jobs.items() if j.status != "running"]
        while len(finished_ids) > 40:
            _active_jobs.pop(finished_ids.pop(0), None)

        entities = load_entities_dict(db)
        settings = get_or_create_settings(db).to_dict()
        job_id = uuid.uuid4().hex[:12]
        job = SolverJob(
            job_id=job_id,
            college_slug=slug,
            env_mode=env_mode,
            mode=body.mode,
            label=(body.label or "").strip(),
        )
        _active_jobs[job_id] = job

    t = threading.Thread(target=_run_solver_job, args=(job, entities, settings), daemon=True)
    t.start()
    return {"job_id": job_id, "status": "running", "college_slug": slug, "mode": env_mode}


@app.get("/api/solver/stream/{job_id}")
async def stream_solver_logs(job_id: str, request: Request, ctx: dict = Depends(require_admin)):
    job = _get_scoped_job(job_id, ctx)

    async def event_gen():
        loop = asyncio.get_running_loop()
        while True:
            if await request.is_disconnected():
                break
            try:
                item = await loop.run_in_executor(None, lambda: job.log_queue.get(timeout=1.0))
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/solver/cancel/{job_id}")
def cancel_solver(job_id: str, ctx: dict = Depends(require_admin)):
    job = _get_scoped_job(job_id, ctx)
    job.cancel_event.set()
    return {"ok": True, "job_id": job_id}


@app.post("/api/solver/stop-and-save/{job_id}")
def stop_and_save_solver(job_id: str, ctx: dict = Depends(require_admin)):
    job = _get_scoped_job(job_id, ctx)
    job.accept_best_event.set()
    return {"ok": True, "job_id": job_id}


# --- Saved Timetable Versions & Color-Formatted Excel Exports ---
def _serialize_version_summary(v: TimetableVersion) -> Dict[str, Any]:
    return {
        "id": v.id,
        "label": v.label,
        "status": v.status,
        "mode": v.mode,
        "created_at": v.created_at.isoformat() if v.created_at else None,
        "metrics": json.loads(v.metrics_json or "{}"),
        "workload_report": json.loads(v.workload_report_json or "[]"),
    }


@app.get("/api/versions", dependencies=[Depends(require_admin)])
def list_versions(db: Session = Depends(get_tenant_db)):
    versions = db.query(TimetableVersion).order_by(TimetableVersion.created_at.desc()).all()
    return [_serialize_version_summary(v) for v in versions]


@app.get("/api/versions/{version_id}", dependencies=[Depends(require_admin)])
def get_version_detail(version_id: int, db: Session = Depends(get_tenant_db)):
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")
    settings = json.loads(v.settings_snapshot_json)
    entities = json.loads(v.entities_snapshot_json) if v.entities_snapshot_json else load_entities_dict(db)
    assignments = [
        {
            "id": a.id,
            "course_id": a.course_id,
            "subject_id": a.subject_id,
            "faculty_id": a.faculty_id,
            "day_index": a.day_index,
            "slot_index": a.slot_index,
            "duration": a.duration,
            "location_id": a.location_id,
            "session_type": a.session_type,
        }
        for a in v.assignments
    ]
    active_days, _ = compute_active_days(settings)
    return {
        **_serialize_version_summary(v),
        "settings": settings,
        "entities": entities,
        "active_days": active_days,
        "timeline": build_row_timeline(settings),
        "assignments": assignments,
        "solver_logs": v.solver_logs,
    }


def _evaluate_move_or_swap(
    version: TimetableVersion,
    entities: Dict[str, Any],
    settings: Dict[str, Any],
    payload: MovePreviewPayload,
    db: Session,
) -> Dict[str, Any]:
    """Validate dragging an assignment to (target_day, target_slot) in the current view."""
    all_a = list(version.assignments)
    src = next((a for a in all_a if a.id == payload.assignment_id), None)
    if not src:
        raise HTTPException(404, "Source class session not found.")

    active_days, sat_slot_limit = compute_active_days(settings)
    slots = settings.get("slots", [])
    num_slots = len(slots)
    if payload.target_day < 0 or payload.target_day >= len(active_days):
        raise HTTPException(400, "Invalid target day.")

    invalid_2h = compute_invalid_2h_starts(settings)
    course_name = {c["course_id"]: c["course_name"] for c in entities.get("courses", [])}
    fac_name = {f["faculty_id"]: f["faculty_name"] for f in entities.get("faculty", [])}
    sub_name = {(s["course_id"], s["subject_id"]): s["subject_name"] for s in entities.get("subjects", [])}

    fac_avail_map = {
        f.faculty_id: parse_faculty_availability(f.availability_json)
        for f in db.query(Faculty).all()
    }

    def slot_label(s_idx: int) -> str:
        if 0 <= s_idx < num_slots:
            return slots[s_idx].get("label") or f"Slot {s_idx + 1}"
        return f"Slot {s_idx + 1}"

    def desc(a: TimetableAssignment) -> str:
        sn = sub_name.get((a.course_id, a.subject_id), a.subject_id)
        return f"{sn} ({a.course_id}, {fac_name.get(a.faculty_id, a.faculty_id)}, @{a.location_id})"

    def matches_view(a: TimetableAssignment) -> bool:
        if payload.view_kind == "course":
            return a.course_id == payload.entity_id
        if payload.view_kind == "faculty":
            return a.faculty_id == payload.entity_id
        return "Lab" in a.session_type and a.location_id == payload.entity_id

    swap_target = None
    for a in all_a:
        if a.id == src.id or not matches_view(a):
            continue
        if a.day_index == payload.target_day and a.slot_index <= payload.target_slot < a.slot_index + a.duration:
            swap_target = a
            break

    if src.day_index == payload.target_day and src.slot_index == payload.target_slot:
        return {
            "action": "noop",
            "can_apply": True,
            "hard_conflicts": [],
            "warnings": [],
            "source_summary": desc(src),
            "target_summary": None,
            "target_slot_label": f"{active_days[payload.target_day]} · {slot_label(payload.target_slot)}",
            "swap_target_id": None,
        }

    src_new_day, src_new_slot = payload.target_day, payload.target_slot
    tgt_new_day, tgt_new_slot = src.day_index, src.slot_index

    hard_conflicts: List[str] = []
    warnings: List[str] = []

    planned = [(src, src_new_day, src_new_slot)]
    if swap_target is not None:
        planned.append((swap_target, tgt_new_day, tgt_new_slot))

    moved_ids = {p[0].id for p in planned}
    unaffected = [a for a in all_a if a.id not in moved_ids]

    def day_cap(d_idx: int) -> int:
        if sat_slot_limit > 0 and active_days[d_idx] == "Saturday":
            return sat_slot_limit
        return num_slots

    def overlaps(slot_a: int, dur_a: int, slot_b: int, dur_b: int) -> bool:
        return not (slot_a + dur_a <= slot_b or slot_b + dur_b <= slot_a)

    for item, nd, ns in planned:
        d_name = active_days[nd]
        cap = day_cap(nd)
        if ns < 0 or ns + item.duration > cap:
            hard_conflicts.append(
                f"Time boundary: {desc(item)} ({item.duration}h) does not fit starting at {d_name} {slot_label(ns)}."
            )
            continue
        if item.duration == 2 and ns in invalid_2h:
            hard_conflicts.append(
                f"Break overlap: 2-hour lab {desc(item)} cannot cross a break starting at {d_name} {slot_label(ns)}."
            )
        avail = fac_avail_map.get(item.faculty_id)
        for off in range(item.duration):
            if not is_faculty_slot_available(avail, d_name, ns + off):
                ftype = (avail or {}).get("faculty_type", "Regular")
                hard_conflicts.append(
                    f"Faculty unavailable ({ftype}): {fac_name.get(item.faculty_id, item.faculty_id)} is marked unavailable on {d_name} at {slot_label(ns + off)}."
                )

    for item, nd, ns in planned:
        d_name = active_days[nd]
        for other in unaffected:
            if other.day_index != nd:
                continue
            if not overlaps(ns, item.duration, other.slot_index, other.duration):
                continue
            if other.faculty_id == item.faculty_id:
                hard_conflicts.append(
                    f"Faculty clash: {fac_name.get(item.faculty_id, item.faculty_id)} is already teaching {desc(other)} on {d_name} at {slot_label(other.slot_index)}."
                )
            if other.course_id == item.course_id:
                hard_conflicts.append(
                    f"Course clash: {course_name.get(item.course_id, item.course_id)} already has {desc(other)} on {d_name} at {slot_label(other.slot_index)}."
                )
            if other.location_id == item.location_id:
                hard_conflicts.append(
                    f"Room/Lab clash: @{item.location_id} is occupied by {desc(other)} on {d_name} at {slot_label(other.slot_index)}."
                )

    if swap_target is not None:
        if src_new_day == tgt_new_day and overlaps(src_new_slot, src.duration, tgt_new_slot, swap_target.duration):
            hard_conflicts.append(
                f"Overlap during swap: {desc(src)} ({src.duration}h) overlaps {desc(swap_target)} ({swap_target.duration}h)."
            )

    max_fac_day = int(settings.get("max_classes_per_day_faculty", 5))
    max_lec_sub = int(settings.get("max_daily_lectures_per_subject", 1))
    projected = unaffected + [
        type("P", (), {
            "course_id": a.course_id,
            "subject_id": a.subject_id,
            "faculty_id": a.faculty_id,
            "day_index": nd,
            "duration": a.duration,
            "session_type": a.session_type,
        })()
        for a, nd, _ in planned
    ]
    checked_fac_days = set()
    checked_cs_days = set()
    for item, nd, _ in planned:
        if (item.faculty_id, nd) not in checked_fac_days:
            checked_fac_days.add((item.faculty_id, nd))
            total_h = sum(x.duration for x in projected if x.faculty_id == item.faculty_id and x.day_index == nd)
            if total_h > max_fac_day:
                warnings.append(
                    f"Faculty daily load: {fac_name.get(item.faculty_id, item.faculty_id)} would teach {total_h} hrs on {active_days[nd]} (limit {max_fac_day})."
                )
        if item.session_type == "Lecture" and (item.course_id, item.subject_id, nd) not in checked_cs_days:
            checked_cs_days.add((item.course_id, item.subject_id, nd))
            cnt = sum(
                1 for x in projected
                if x.course_id == item.course_id and x.subject_id == item.subject_id and x.day_index == nd and x.session_type == "Lecture"
            )
            if cnt > max_lec_sub:
                warnings.append(
                    f"Multiple lectures: {sub_name.get((item.course_id, item.subject_id), item.subject_id)} ({item.course_id}) would occur {cnt} times on {active_days[nd]}."
                )

    return {
        "action": "swap" if swap_target is not None else "move",
        "can_apply": len(hard_conflicts) == 0,
        "hard_conflicts": hard_conflicts,
        "warnings": warnings,
        "source_summary": desc(src),
        "target_summary": desc(swap_target) if swap_target is not None else None,
        "target_slot_label": f"{active_days[payload.target_day]} · {slot_label(payload.target_slot)}",
        "swap_target_id": swap_target.id if swap_target is not None else None,
    }


@app.post("/api/versions/{version_id}/move-preview", dependencies=[Depends(require_admin)])
def preview_move_assignment(
    version_id: int,
    body: MovePreviewPayload,
    db: Session = Depends(get_tenant_db),
):
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")
    settings = json.loads(v.settings_snapshot_json)
    entities = json.loads(v.entities_snapshot_json) if v.entities_snapshot_json else load_entities_dict(db)
    return _evaluate_move_or_swap(v, entities, settings, body, db)


@app.post("/api/versions/{version_id}/move", dependencies=[Depends(require_admin)])
def apply_move_assignment(
    version_id: int,
    body: MoveExecutePayload,
    db: Session = Depends(get_tenant_db),
):
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")
    settings = json.loads(v.settings_snapshot_json)
    entities = json.loads(v.entities_snapshot_json) if v.entities_snapshot_json else load_entities_dict(db)
    check = _evaluate_move_or_swap(v, entities, settings, body, db)

    if check["action"] == "noop":
        return {"ok": True, "check": check}
    if not check["can_apply"] and not body.force:
        raise HTTPException(status_code=409, detail=json.dumps(check))

    src = db.query(TimetableAssignment).filter(
        TimetableAssignment.id == body.assignment_id,
        TimetableAssignment.version_id == version_id,
    ).first()
    if not src:
        raise HTTPException(404, "Source assignment not found.")

    old_day, old_slot = src.day_index, src.slot_index
    swap_id = check["swap_target_id"]
    if swap_id is not None:
        tgt = db.query(TimetableAssignment).filter(
            TimetableAssignment.id == swap_id,
            TimetableAssignment.version_id == version_id,
        ).first()
        if tgt:
            tgt.day_index = old_day
            tgt.slot_index = old_slot

    src.day_index = body.target_day
    src.slot_index = body.target_slot
    db.commit()
    return {"ok": True, "check": check}


@app.patch("/api/versions/{version_id}", dependencies=[Depends(require_admin)])
def update_version(version_id: int, body: VersionUpdatePayload, db: Session = Depends(get_tenant_db)):
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")
    if body.label is not None:
        cleaned = body.label.strip()
        if not cleaned:
            raise HTTPException(400, "Version label cannot be empty.")
        v.label = cleaned
    if body.status is not None:
        v.status = body.status
    db.commit()
    db.refresh(v)
    return _serialize_version_summary(v)


@app.delete("/api/versions/{version_id}", dependencies=[Depends(require_admin)])
def delete_version(version_id: int, db: Session = Depends(get_tenant_db)):
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")
    db.delete(v)
    db.commit()
    return {"ok": True}


@app.post("/api/versions/{version_id}/restore", dependencies=[Depends(require_admin)])
def restore_version_settings(version_id: int, db: Session = Depends(get_tenant_db)):
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")
    snap = json.loads(v.settings_snapshot_json)
    s = get_or_create_settings(db)
    s.working_days_json = json.dumps(snap.get("working_days", []))
    s.saturday_mode = snap.get("saturday_mode", "Off")
    s.slots_json = json.dumps(snap.get("slots", []))
    s.breaks_json = json.dumps(snap.get("breaks", []))
    s.solver_time_limit = int(snap.get("solver_time_limit", 120))
    s.max_classes_per_day_faculty = int(snap.get("max_classes_per_day_faculty", 5))
    s.max_classes_per_week_faculty = int(snap.get("max_classes_per_week_faculty", 25))
    s.max_lab_hours_per_day_course = int(snap.get("max_lab_hours_per_day_course", 3))
    s.max_daily_lectures_per_subject = int(snap.get("max_daily_lectures_per_subject", 1))
    s.max_gap_hours_per_day_course = int(snap.get("max_gap_hours_per_day_course", 1))
    s.min_classes_per_day_course = int(snap.get("min_classes_per_day_course", 1))
    db.commit()
    return {"ok": True, "settings": s.to_dict()}


@app.get("/api/versions/{version_id}/export/{kind}")
def export_version_excel(
    version_id: int,
    kind: str,
    ctx: dict = Depends(require_admin),
    db: Session = Depends(get_tenant_db),
):
    if kind not in ("course", "faculty", "lab"):
        raise HTTPException(400, "Export kind must be course, faculty, or lab.")
    v = db.query(TimetableVersion).filter(TimetableVersion.id == version_id).first()
    if not v:
        raise HTTPException(404, "Version not found.")

    is_demo = ctx.get("mode") == "demo"
    settings = json.loads(v.settings_snapshot_json)
    entities = json.loads(v.entities_snapshot_json) if v.entities_snapshot_json else load_entities_dict(db)
    assignments = [
        {
            "course_id": a.course_id,
            "subject_id": a.subject_id,
            "faculty_id": a.faculty_id,
            "day_index": a.day_index,
            "slot_index": a.slot_index,
            "duration": a.duration,
            "location_id": a.location_id,
            "session_type": a.session_type,
        }
        for a in v.assignments
    ]
    xlsx_bytes = generate_excel_bytes(kind, entities, settings, assignments, is_demo=is_demo)
    filename = f"DEMO_{kind}_timetable_v{v.id}.xlsx" if is_demo else f"{kind}_timetable_v{v.id}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Static SPA Serving (for Docker / Render / Railway single-service deploy) ---
if os.path.isdir(os.path.join(DIST_DIR, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST_DIR, "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(404, "API route not found.")
    if os.path.isdir(DIST_DIR):
        base_real = os.path.realpath(DIST_DIR)
        candidate = os.path.realpath(os.path.join(DIST_DIR, full_path))
        if candidate.startswith(base_real + os.sep) and os.path.isfile(candidate):
            return FileResponse(candidate)
        index_path = os.path.join(DIST_DIR, "index.html")
        if os.path.isfile(index_path):
            return FileResponse(
                index_path,
                headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
            )
    return JSONResponse({"message": "Quantum Scheduler API is running. Build frontend to serve UI."})
