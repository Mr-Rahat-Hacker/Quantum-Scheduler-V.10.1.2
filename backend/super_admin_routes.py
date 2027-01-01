"""Protected Super Admin API router for platform-level multi-college SaaS administration."""

import json
import math
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import or_

from . import browser_session
from .auth import (
    check_login_rate_limit,
    clear_login_failures,
    create_tracked_session,
    extract_bearer_token,
    hash_password,
    invalidate_auth_settings_cache,
    record_login_failure,
    require_super_admin,
    revoke_all_college_sessions,
    revoke_all_user_sessions,
    revoke_session_by_jti,
    verify_password,
    verify_session_token,
)
from .provisioning import (
    generate_secure_password,
    inspect_college_database,
    provision_college_environment,
)
from .tenancy import (
    AuditLog,
    AuthSession,
    College,
    MSSU_SLUG,
    PlatformSetting,
    SuperAdmin,
    TenantUser,
    ensure_utc,
    get_or_create_platform_settings,
    get_tenant_db_label,
    is_college_expired,
    is_postgres_mode,
    open_master_session,
    reset_college_demo_database,
    utc_now,
    validate_college_slug,
    validate_user_id,
    write_audit_log,
)

router = APIRouter(prefix="/api/super-admin", tags=["super-admin"])


# --- Pydantic Schemas ---
class SuperAdminLoginPayload(BaseModel):
    user_id: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class ProfileUpdatePayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field("", max_length=200)


class SuperAdminPasswordChangePayload(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class CreateCollegePayload(BaseModel):
    # Section A: College Info
    college_code: str = Field(..., min_length=2, max_length=32)
    college_name: str = Field(..., min_length=2, max_length=200)
    university_name: str = Field("", max_length=200)
    address: str = Field("", max_length=500)
    city: str = Field("", max_length=120)
    state: str = Field("", max_length=120)
    email: str = Field("", max_length=200)
    mobile_number: str = Field("", max_length=40)
    contact_person: str = Field("", max_length=160)
    # Section B: College Admin Credentials
    admin_full_name: str = Field(..., min_length=2, max_length=160)
    admin_user_id: str = Field(..., min_length=2, max_length=64)
    admin_email: str = Field("", max_length=200)
    temp_password: Optional[str] = Field(None, min_length=8, max_length=128)
    force_password_change: bool = True
    # Section C: Configuration
    account_status: str = Field("Active", pattern="^(Active|Inactive)$")
    enable_demo_mode: bool = True
    access_expiry_date: Optional[str] = Field(None, max_length=32)


class UpdateCollegePayload(BaseModel):
    college_name: Optional[str] = Field(None, min_length=2, max_length=200)
    university_name: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=120)
    state: Optional[str] = Field(None, max_length=120)
    email: Optional[str] = Field(None, max_length=200)
    mobile_number: Optional[str] = Field(None, max_length=40)
    contact_person: Optional[str] = Field(None, max_length=160)
    enable_demo_mode: Optional[bool] = None
    access_expiry_date: Optional[str] = Field(None, max_length=32)


class StatusTogglePayload(BaseModel):
    status: str = Field(..., pattern="^(Active|Inactive)$")


class CreateCollegeAdminPayload(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    user_id: str = Field(..., min_length=2, max_length=64)
    email: str = Field("", max_length=200)
    mobile_number: str = Field("", max_length=40)
    role: str = Field("college_admin", pattern="^(college_admin|admin|user)$")
    temp_password: Optional[str] = Field(None, min_length=8, max_length=128)
    force_password_change: bool = True


class CreateUserPayload(BaseModel):
    college_slug: str = Field(..., min_length=2, max_length=32)
    full_name: str = Field(..., min_length=2, max_length=160)
    user_id: str = Field(..., min_length=2, max_length=64)
    email: str = Field("", max_length=200)
    mobile_number: str = Field("", max_length=40)
    role: str = Field("user", pattern="^(college_admin|admin|user)$")
    temp_password: Optional[str] = Field(None, min_length=8, max_length=128)
    force_password_change: bool = True


class UpdateUserPayload(BaseModel):
    college_slug: Optional[str] = Field(None, min_length=2, max_length=32)
    full_name: Optional[str] = Field(None, min_length=2, max_length=160)
    email: Optional[str] = Field(None, max_length=200)
    mobile_number: Optional[str] = Field(None, max_length=40)
    role: Optional[str] = Field(None, pattern="^(college_admin|admin|user)$")


class ResetPasswordPayload(BaseModel):
    temp_password: Optional[str] = Field(None, min_length=8, max_length=128)
    force_password_change: bool = True


class BoolFlagPayload(BaseModel):
    value: bool


class PlatformSettingsPayload(BaseModel):
    platform_name: str = Field(..., min_length=2, max_length=120)
    support_email: str = Field("", max_length=200)
    default_session_hours: int = Field(24, ge=1, le=168)
    allow_demo_by_default: bool = True
    password_min_length: int = Field(8, ge=6, le=32)
    max_failed_logins: int = Field(5, ge=3, le=20)
    lockout_seconds: int = Field(60, ge=15, le=3600)
    maintenance_mode: bool = False


class PasswordGenPayload(BaseModel):
    length: int = Field(14, ge=12, le=32)


# --- Helpers ---
def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _iso(dt) -> Optional[str]:
    norm = ensure_utc(dt)
    return norm.isoformat() if norm else None


def _serialize_college(c: College, users: List[TenantUser]) -> Dict[str, Any]:
    admins = [u for u in users if u.role in ("admin", "college_admin")]
    primary_admin = admins[0] if admins else (users[0] if users else None)
    return {
        "id": c.id,
        "slug": c.slug,
        "code": c.slug.upper(),
        "name": c.name,
        "university_name": c.university_name or "",
        "address": c.address or "",
        "city": c.city or "",
        "state": c.state or "",
        "email": c.email or "",
        "mobile_number": c.mobile_number or "",
        "contact_person": c.contact_person or "",
        "status": c.status or "Active",
        "is_expired": is_college_expired(c),
        "provisioning_status": c.provisioning_status or "Ready",
        "provisioning_error": c.provisioning_error,
        "db_name": c.db_name or get_tenant_db_label(c.slug, "live"),
        "db_role_name": c.db_role_name or ("sqlite_isolated" if not is_postgres_mode() else ""),
        "demo_enabled": bool(c.demo_enabled),
        "demo_initialized": bool(c.demo_initialized),
        "access_expiry_date": c.access_expiry_date,
        "is_legacy_mssu": bool(c.is_legacy_mssu),
        "primary_admin": (
            {
                "id": primary_admin.id,
                "user_id": primary_admin.username,
                "full_name": primary_admin.full_name or primary_admin.username,
                "email": primary_admin.email or "",
                "is_active": bool(primary_admin.is_active),
                "is_locked": bool(primary_admin.is_locked),
            }
            if primary_admin
            else None
        ),
        "admin_count": len(admins),
        "user_count": len(users),
        "created_at": _iso(c.created_at),
        "last_login_at": _iso(c.last_login_at),
    }


def _serialize_user(u: TenantUser, college: Optional[College]) -> Dict[str, Any]:
    return {
        "id": u.id,
        "college_id": u.college_id,
        "college_slug": college.slug if college else "",
        "college_code": college.slug.upper() if college else "",
        "college_name": college.name if college else "",
        "college_status": college.status if college else "Inactive",
        "user_id": u.username,
        "full_name": u.full_name or u.username,
        "email": u.email or "",
        "mobile_number": u.mobile_number or "",
        "role": u.role,
        "must_change_password": bool(u.must_change_password),
        "is_active": bool(u.is_active),
        "is_locked": bool(u.is_locked),
        "created_at": _iso(u.created_at),
        "last_login_at": _iso(u.last_login_at),
    }


def _serialize_log(log: AuditLog) -> Dict[str, Any]:
    try:
        details = json.loads(log.details_json or "{}")
    except Exception:
        details = {}
    return {
        "id": log.id,
        "actor_type": log.actor_type,
        "actor_label": log.actor_label,
        "college_slug": log.college_slug,
        "action": log.action,
        "target_type": log.target_type,
        "target_id": log.target_id,
        "status": log.status,
        "details": details,
        "ip_address": log.ip_address,
        "created_at": _iso(log.created_at),
    }


def _validate_expiry(date_str: Optional[str]) -> Optional[str]:
    cleaned = (date_str or "").strip()
    if not cleaned:
        return None
    from datetime import datetime
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(400, "Access expiry date must use YYYY-MM-DD format.") from exc
    return cleaned


def _paginate(items: list, page: int, page_size: int) -> Dict[str, Any]:
    total = len(items)
    size = max(5, min(page_size, 100))
    total_pages = max(1, math.ceil(total / size))
    safe_page = max(1, min(page, total_pages))
    start = (safe_page - 1) * size
    return {
        "items": items[start : start + size],
        "total": total,
        "page": safe_page,
        "page_size": size,
        "total_pages": total_pages,
    }


# --- Auth Routes ---
@router.post("/auth/login")
def super_admin_login(body: SuperAdminLoginPayload, request: Request, response: Response):
    ip = _client_ip(request)
    check_login_rate_limit(f"sa:{ip}")
    try:
        uid = validate_user_id(body.user_id)
    except ValueError:
        record_login_failure(f"sa:{ip}")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Super Admin credentials.")

    with open_master_session() as mdb:
        sa = mdb.query(SuperAdmin).filter(SuperAdmin.user_id == uid).first()
        if not sa or not sa.is_active or not verify_password(body.password, sa.password_hash):
            record_login_failure(f"sa:{ip}")
            write_audit_log(
                "super_admin.login_failed",
                actor_type="super_admin",
                actor_label=uid,
                status="failed",
                details={"reason": "invalid_credentials"},
                ip_address=ip,
                mdb=mdb,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid Super Admin User ID or password.",
            )

        clear_login_failures(f"sa:{ip}")
        sa.last_login_at = utc_now()
        token = create_tracked_session(
            username=sa.user_id,
            subject_type="super_admin",
            user_id=sa.id,
            role="super_admin",
            college_slug=None,
            mode="live",
            ip_address=ip,
            user_agent=request.headers.get("User-Agent", ""),
            mdb=mdb,
        )
        write_audit_log(
            "super_admin.login_success",
            actor_type="super_admin",
            actor_id=sa.id,
            actor_label=sa.user_id,
            target_type="super_admin",
            target_id=str(sa.id),
            ip_address=ip,
            mdb=mdb,
        )
        return {
            "token": browser_session.issue(request, response, token, platform=True),
            "user_id": sa.user_id,
            "full_name": sa.full_name,
            "email": sa.email,
            "role": "super_admin",
            "last_login_at": _iso(sa.last_login_at),
        }


@router.post("/auth/logout")
def super_admin_logout(request: Request, response: Response):
    browser_session.clear(request, response, platform=True)
    token = extract_bearer_token(request)
    if token:
        payload = verify_session_token(token)
        if payload and payload.get("jti"):
            with open_master_session() as mdb:
                revoke_session_by_jti(payload["jti"], mdb=mdb)
                write_audit_log(
                    "super_admin.logout",
                    actor_type="super_admin",
                    actor_id=payload.get("uid"),
                    actor_label=payload.get("sub", "super_admin"),
                    ip_address=_client_ip(request),
                    mdb=mdb,
                )
    return {"ok": True}


@router.get("/auth/me")
def super_admin_me(ctx: dict = Depends(require_super_admin)):
    with open_master_session() as mdb:
        sa = mdb.query(SuperAdmin).filter(SuperAdmin.id == ctx["uid"]).first()
        if not sa:
            raise HTTPException(404, "Super Admin profile not found.")
        return {
            "id": sa.id,
            "user_id": sa.user_id,
            "full_name": sa.full_name,
            "email": sa.email,
            "role": "super_admin",
            "last_login_at": _iso(sa.last_login_at),
            "created_at": _iso(sa.created_at),
        }


@router.put("/profile")
def update_super_admin_profile(
    body: ProfileUpdatePayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        sa = mdb.query(SuperAdmin).filter(SuperAdmin.id == ctx["uid"]).first()
        if not sa:
            raise HTTPException(404, "Super Admin not found.")
        sa.full_name = body.full_name.strip()
        sa.email = body.email.strip()
        mdb.commit()
        mdb.refresh(sa)
        write_audit_log(
            "super_admin.profile_updated",
            actor_type="super_admin",
            actor_id=sa.id,
            actor_label=sa.user_id,
            target_type="super_admin",
            target_id=str(sa.id),
            ip_address=_client_ip(request),
            mdb=mdb,
        )
        return {
            "id": sa.id,
            "user_id": sa.user_id,
            "full_name": sa.full_name,
            "email": sa.email,
            "last_login_at": _iso(sa.last_login_at),
        }


@router.post("/profile/change-password")
def change_super_admin_password(
    body: SuperAdminPasswordChangePayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        sa = mdb.query(SuperAdmin).filter(SuperAdmin.id == ctx["uid"]).first()
        if not sa:
            raise HTTPException(404, "Super Admin not found.")
        if not verify_password(body.current_password, sa.password_hash):
            raise HTTPException(400, "Current password is incorrect.")
        ps = get_or_create_platform_settings(mdb)
        min_len = max(8, int(ps.password_min_length or 8))
        if len(body.new_password) < min_len:
            raise HTTPException(400, f"New password must be at least {min_len} characters.")
        sa.password_hash = hash_password(body.new_password)
        mdb.commit()
        write_audit_log(
            "super_admin.password_changed",
            actor_type="super_admin",
            actor_id=sa.id,
            actor_label=sa.user_id,
            target_type="super_admin",
            target_id=str(sa.id),
            ip_address=_client_ip(request),
            mdb=mdb,
        )
    return {"ok": True}


# --- Dashboard Stats (100% live DB queries) ---
@router.get("/dashboard")
def super_admin_dashboard(_ctx: dict = Depends(require_super_admin)):
    now = utc_now()
    with open_master_session() as mdb:
        colleges = mdb.query(College).all()
        users = mdb.query(TenantUser).all()
        sessions = mdb.query(AuthSession).filter(AuthSession.revoked_at.is_(None)).all()
        active_sessions = [s for s in sessions if (ensure_utc(s.expires_at) or now) > now]
        recent_logs = mdb.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(12).all()

        total_colleges = len(colleges)
        active_colleges = sum(1 for c in colleges if (c.status or "Active") == "Active" and not is_college_expired(c))
        inactive_colleges = total_colleges - active_colleges
        total_admins = sum(1 for u in users if u.role in ("admin", "college_admin"))
        total_users = len(users)
        ready_dbs = sum(1 for c in colleges if (c.provisioning_status or "Ready") == "Ready")
        failed_dbs = sum(1 for c in colleges if c.provisioning_status == "Failed")

        return {
            "stats": {
                "total_colleges": total_colleges,
                "active_colleges": active_colleges,
                "inactive_colleges": inactive_colleges,
                "total_college_admins": total_admins,
                "total_users": total_users,
                "active_sessions": len(active_sessions),
            },
            "database_summary": {
                "engine": "PostgreSQL" if is_postgres_mode() else "SQLite (Local Isolation)",
                "ready_databases": ready_dbs,
                "failed_databases": failed_dbs,
                "demo_enabled_colleges": sum(1 for c in colleges if c.demo_enabled),
            },
            "recent_logs": [_serialize_log(l) for l in recent_logs],
        }


# --- Secure Password Generator Helper ---
@router.post("/utils/generate-password")
def generate_password_endpoint(body: PasswordGenPayload, _ctx: dict = Depends(require_super_admin)):
    return {"password": generate_secure_password(body.length)}


# --- College Management ---
@router.get("/colleges")
def list_colleges_admin(
    search: str = Query("", max_length=120),
    status_filter: str = Query("all", pattern="^(all|Active|Inactive|Failed)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=5, le=100),
    _ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        colleges = mdb.query(College).order_by(College.is_legacy_mssu.desc(), College.created_at.desc()).all()
        all_users = mdb.query(TenantUser).all()
        users_by_college: Dict[int, List[TenantUser]] = {}
        for u in all_users:
            users_by_college.setdefault(u.college_id, []).append(u)

        q = search.strip().lower()
        rows = []
        for c in colleges:
            serialized = _serialize_college(c, users_by_college.get(c.id, []))
            if status_filter == "Failed" and serialized["provisioning_status"] != "Failed":
                continue
            elif status_filter in ("Active", "Inactive") and serialized["status"] != status_filter:
                continue
            if q:
                haystack = " ".join([
                    serialized["slug"],
                    serialized["name"],
                    serialized["email"],
                    serialized["city"],
                    serialized["mobile_number"],
                    serialized["primary_admin"]["user_id"] if serialized["primary_admin"] else "",
                    serialized["primary_admin"]["full_name"] if serialized["primary_admin"] else "",
                ]).lower()
                if q not in haystack:
                    continue
            rows.append(serialized)
        return _paginate(rows, page, page_size)


@router.get("/colleges/{slug}")
def get_college_detail(slug: str, _ctx: dict = Depends(require_super_admin)):
    try:
        safe_slug = validate_college_slug(slug)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    with open_master_session() as mdb:
        college = mdb.query(College).filter(College.slug == safe_slug).first()
        if not college:
            raise HTTPException(404, "College not found.")
        users = mdb.query(TenantUser).filter(TenantUser.college_id == college.id).order_by(TenantUser.created_at.asc()).all()
        data = _serialize_college(college, users)
        data["users"] = [_serialize_user(u, college) for u in users]
        live_info = inspect_college_database(safe_slug, "live")
        demo_info = inspect_college_database(safe_slug, "demo") if college.demo_enabled else None
        data["databases"] = {"live": live_info, "demo": demo_info}
        return data


@router.post("/colleges", status_code=201)
def create_and_provision_college(
    body: CreateCollegePayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    ip = _client_ip(request)
    try:
        slug = validate_college_slug(body.college_code)
        admin_uid = validate_user_id(body.admin_user_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    expiry = _validate_expiry(body.access_expiry_date)
    raw_temp_pw = body.temp_password or generate_secure_password(14)

    with open_master_session() as mdb:
        ps = get_or_create_platform_settings(mdb)
        min_len = max(8, int(ps.password_min_length or 8))
        if len(raw_temp_pw) < min_len:
            raise HTTPException(400, f"Temporary password must be at least {min_len} characters.")

        existing = mdb.query(College).filter(College.slug == slug).first()
        if existing:
            raise HTTPException(409, f"College code '{slug.upper()}' already exists.")

        college = College(
            slug=slug,
            name=body.college_name.strip(),
            university_name=body.university_name.strip(),
            address=body.address.strip(),
            city=body.city.strip(),
            state=body.state.strip(),
            email=body.email.strip(),
            mobile_number=body.mobile_number.strip(),
            contact_person=body.contact_person.strip(),
            status="Inactive",  # NEVER activate before provisioning succeeds
            provisioning_status="Pending",
            provisioning_error=None,
            db_name=get_tenant_db_label(slug, "live"),
            demo_enabled=bool(body.enable_demo_mode),
            access_expiry_date=expiry,
            is_legacy_mssu=False,
            has_completed_welcome=False,
            onboarding_skipped=False,
            default_mode="live",
            demo_initialized=False,
        )
        mdb.add(college)
        mdb.flush()

        admin_user = TenantUser(
            college_id=college.id,
            username=admin_uid,
            full_name=body.admin_full_name.strip(),
            email=body.admin_email.strip(),
            mobile_number=body.mobile_number.strip(),
            password_hash=hash_password(raw_temp_pw),
            role="college_admin",
            must_change_password=bool(body.force_password_change),
            is_active=True,
            is_locked=False,
        )
        mdb.add(admin_user)
        mdb.commit()
        mdb.refresh(college)
        mdb.refresh(admin_user)
        college_id = college.id

    # Provision isolated DB outside master transaction so failure leaves college Inactive + Failed for safe retry
    try:
        db_label, role_name, prov_summary = provision_college_environment(slug, demo_enabled=bool(body.enable_demo_mode))
    except Exception as exc:
        with open_master_session() as mdb:
            col = mdb.query(College).filter(College.id == college_id).first()
            if col:
                col.status = "Inactive"
                col.provisioning_status = "Failed"
                col.provisioning_error = str(exc)[:1000]
                mdb.commit()
            write_audit_log(
                "college.provision_failed",
                actor_type="super_admin",
                actor_id=ctx["uid"],
                actor_label=ctx["sub"],
                college_slug=slug,
                target_type="college",
                target_id=str(college_id),
                status="failed",
                details={"error": str(exc)[:300]},
                ip_address=ip,
                mdb=mdb,
            )
        raise HTTPException(
            status_code=500,
            detail=f"College record saved as Inactive (provisioning failed): {exc}. You can safely retry from College Management.",
        )

    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.id == college_id).first()
        assert col is not None
        col.db_name = db_label
        col.db_role_name = role_name
        col.provisioning_status = "Ready"
        col.provisioning_error = None
        col.status = body.account_status
        col.demo_initialized = bool(prov_summary.get("demo_ready"))
        mdb.commit()
        mdb.refresh(col)
        write_audit_log(
            "college.created_and_provisioned",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            college_slug=slug,
            target_type="college",
            target_id=str(col.id),
            details={
                "college_name": col.name,
                "db_name": db_label,
                "db_role": role_name,
                "admin_user_id": admin_uid,
                "status": col.status,
                "demo_enabled": col.demo_enabled,
            },
            ip_address=ip,
            mdb=mdb,
        )

    # Return temporary password EXACTLY ONCE in this response (never persisted or exposed again)
    return {
        "ok": True,
        "college": {
            "id": college_id,
            "code": slug.upper(),
            "slug": slug,
            "name": body.college_name.strip(),
            "database": db_label,
            "db_role": role_name,
            "status": body.account_status,
            "demo_enabled": bool(body.enable_demo_mode),
        },
        "credentials": {
            "college_name": body.college_name.strip(),
            "college_code": slug.upper(),
            "user_id": admin_uid,
            "temporary_password": raw_temp_pw,
            "login_path": "/login",
            "force_password_change": bool(body.force_password_change),
        },
        "provisioning": prov_summary,
    }


@router.put("/colleges/{slug}")
def update_college(
    slug: str,
    body: UpdateCollegePayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    try:
        safe_slug = validate_college_slug(slug)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.slug == safe_slug).first()
        if not col:
            raise HTTPException(404, "College not found.")

        if body.college_name is not None:
            col.name = body.college_name.strip()
        if body.university_name is not None:
            col.university_name = body.university_name.strip()
        if body.address is not None:
            col.address = body.address.strip()
        if body.city is not None:
            col.city = body.city.strip()
        if body.state is not None:
            col.state = body.state.strip()
        if body.email is not None:
            col.email = body.email.strip()
        if body.mobile_number is not None:
            col.mobile_number = body.mobile_number.strip()
        if body.contact_person is not None:
            col.contact_person = body.contact_person.strip()
        if body.enable_demo_mode is not None:
            col.demo_enabled = bool(body.enable_demo_mode)
        if body.access_expiry_date is not None:
            col.access_expiry_date = _validate_expiry(body.access_expiry_date)

        mdb.commit()
        mdb.refresh(col)
        users = mdb.query(TenantUser).filter(TenantUser.college_id == col.id).all()
        write_audit_log(
            "college.updated",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            college_slug=safe_slug,
            target_type="college",
            target_id=str(col.id),
            details={"name": col.name, "demo_enabled": col.demo_enabled},
            ip_address=_client_ip(request),
            mdb=mdb,
        )
        return _serialize_college(col, users)


@router.post("/colleges/{slug}/status")
def set_college_status(
    slug: str,
    body: StatusTogglePayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    try:
        safe_slug = validate_college_slug(slug)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.slug == safe_slug).first()
        if not col:
            raise HTTPException(404, "College not found.")
        if body.status == "Active" and col.provisioning_status != "Ready":
            raise HTTPException(400, "Cannot activate a college whose database provisioning has not succeeded. Retry provisioning first.")

        col.status = body.status
        mdb.commit()

    revoked_count = 0
    if body.status == "Inactive":
        # Immediately revoke all active sessions for this college while preserving DB records
        revoked_count = revoke_all_college_sessions(safe_slug)

    write_audit_log(
        f"college.{'activated' if body.status == 'Active' else 'deactivated'}",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=safe_slug,
        target_type="college",
        target_id=safe_slug,
        details={"status": body.status, "revoked_sessions": revoked_count},
        ip_address=_client_ip(request),
    )
    return {"ok": True, "slug": safe_slug, "status": body.status, "revoked_sessions": revoked_count}


@router.post("/colleges/{slug}/retry-provision")
def retry_college_provision(
    slug: str,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    try:
        safe_slug = validate_college_slug(slug)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.slug == safe_slug).first()
        if not col:
            raise HTTPException(404, "College not found.")
        demo_enabled = bool(col.demo_enabled)
        col_id = col.id

    try:
        db_label, role_name, summary = provision_college_environment(safe_slug, demo_enabled=demo_enabled)
    except Exception as exc:
        with open_master_session() as mdb:
            col = mdb.query(College).filter(College.id == col_id).first()
            if col:
                col.provisioning_status = "Failed"
                col.provisioning_error = str(exc)[:1000]
                mdb.commit()
        raise HTTPException(500, f"Provisioning retry failed: {exc}")

    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.id == col_id).first()
        assert col is not None
        col.db_name = db_label
        col.db_role_name = role_name
        col.provisioning_status = "Ready"
        col.provisioning_error = None
        col.demo_initialized = bool(summary.get("demo_ready"))
        mdb.commit()
        write_audit_log(
            "college.provision_retried",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            college_slug=safe_slug,
            target_type="college",
            target_id=str(col_id),
            details={"db_name": db_label, "status": col.status},
            ip_address=_client_ip(request),
            mdb=mdb,
        )
    return {"ok": True, "summary": summary}


@router.post("/colleges/{slug}/admins", status_code=201)
def create_college_admin(
    slug: str,
    body: CreateCollegeAdminPayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    try:
        safe_slug = validate_college_slug(slug)
        uid = validate_user_id(body.user_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    raw_pw = body.temp_password or generate_secure_password(14)

    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.slug == safe_slug).first()
        if not col:
            raise HTTPException(404, "College not found.")
        ps = get_or_create_platform_settings(mdb)
        min_len = max(8, int(ps.password_min_length or 8))
        if len(raw_pw) < min_len:
            raise HTTPException(400, f"Temporary password must be at least {min_len} characters.")

        if mdb.query(TenantUser).filter(TenantUser.college_id == col.id, TenantUser.username == uid).first():
            raise HTTPException(409, f"User ID '{uid}' already exists in college '{safe_slug.upper()}'.")

        user = TenantUser(
            college_id=col.id,
            username=uid,
            full_name=body.full_name.strip(),
            email=body.email.strip(),
            mobile_number=body.mobile_number.strip(),
            password_hash=hash_password(raw_pw),
            role=body.role,
            must_change_password=bool(body.force_password_change),
            is_active=True,
            is_locked=False,
        )
        mdb.add(user)
        mdb.commit()
        mdb.refresh(user)
        write_audit_log(
            "user.created",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            college_slug=safe_slug,
            target_type="user",
            target_id=str(user.id),
            details={"user_id": uid, "role": body.role},
            ip_address=_client_ip(request),
            mdb=mdb,
        )
        return {
            "ok": True,
            "user": _serialize_user(user, col),
            "credentials": {
                "college_name": col.name,
                "college_code": col.slug.upper(),
                "user_id": uid,
                "temporary_password": raw_pw,
                "login_path": "/login",
                "force_password_change": bool(body.force_password_change),
            },
        }


@router.post("/colleges/{slug}/test-db")
def test_college_db(slug: str, _ctx: dict = Depends(require_super_admin)):
    try:
        safe_slug = validate_college_slug(slug)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    with open_master_session() as mdb:
        col = mdb.query(College).filter(College.slug == safe_slug).first()
        if not col:
            raise HTTPException(404, "College not found.")
        demo_enabled = bool(col.demo_enabled)
    return {
        "live": inspect_college_database(safe_slug, "live"),
        "demo": inspect_college_database(safe_slug, "demo") if demo_enabled else None,
    }


# --- User Management ---
@router.get("/users")
def list_users_admin(
    search: str = Query("", max_length=120),
    college_slug: str = Query("all", max_length=40),
    role: str = Query("all", max_length=32),
    status_filter: str = Query("all", pattern="^(all|active|inactive|locked)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=5, le=100),
    _ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        colleges = {c.id: c for c in mdb.query(College).all()}
        users = mdb.query(TenantUser).order_by(TenantUser.created_at.desc()).all()
        q = search.strip().lower()
        rows = []
        for u in users:
            col = colleges.get(u.college_id)
            if college_slug != "all" and (not col or col.slug != college_slug.strip().lower()):
                continue
            if role != "all" and u.role != role:
                continue
            if status_filter == "active" and (not u.is_active or u.is_locked):
                continue
            if status_filter == "inactive" and u.is_active:
                continue
            if status_filter == "locked" and not u.is_locked:
                continue
            ser = _serialize_user(u, col)
            if q:
                hay = f"{ser['user_id']} {ser['full_name']} {ser['email']} {ser['college_code']} {ser['college_name']}".lower()
                if q not in hay:
                    continue
            rows.append(ser)
        return _paginate(rows, page, page_size)


@router.post("/users", status_code=201)
def create_user_admin(body: CreateUserPayload, request: Request, ctx: dict = Depends(require_super_admin)):
    return create_college_admin(
        body.college_slug,
        CreateCollegeAdminPayload(
            full_name=body.full_name,
            user_id=body.user_id,
            email=body.email,
            mobile_number=body.mobile_number,
            role=body.role,
            temp_password=body.temp_password,
            force_password_change=body.force_password_change,
        ),
        request,
        ctx,
    )


@router.put("/users/{user_id}")
def update_user_admin(
    user_id: int,
    body: UpdateUserPayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        user = mdb.query(TenantUser).filter(TenantUser.id == user_id).first()
        if not user:
            raise HTTPException(404, "User not found.")
        if body.college_slug is not None:
            safe_slug = validate_college_slug(body.college_slug)
            col = mdb.query(College).filter(College.slug == safe_slug).first()
            if not col:
                raise HTTPException(404, "Target college not found.")
            if col.id != user.college_id:
                dup = mdb.query(TenantUser).filter(
                    TenantUser.college_id == col.id, TenantUser.username == user.username
                ).first()
                if dup:
                    raise HTTPException(409, f"User ID '{user.username}' already exists in target college.")
                user.college_id = col.id
        if body.full_name is not None:
            user.full_name = body.full_name.strip()
        if body.email is not None:
            user.email = body.email.strip()
        if body.mobile_number is not None:
            user.mobile_number = body.mobile_number.strip()
        if body.role is not None:
            user.role = body.role
        mdb.commit()
        mdb.refresh(user)
        col = mdb.query(College).filter(College.id == user.college_id).first()
        write_audit_log(
            "user.updated",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            college_slug=col.slug if col else None,
            target_type="user",
            target_id=str(user.id),
            details={"user_id": user.username, "role": user.role},
            ip_address=_client_ip(request),
            mdb=mdb,
        )
        return _serialize_user(user, col)


@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    body: ResetPasswordPayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    raw_pw = body.temp_password or generate_secure_password(14)
    with open_master_session() as mdb:
        user = mdb.query(TenantUser).filter(TenantUser.id == user_id).first()
        if not user:
            raise HTTPException(404, "User not found.")
        ps = get_or_create_platform_settings(mdb)
        min_len = max(8, int(ps.password_min_length or 8))
        if len(raw_pw) < min_len:
            raise HTTPException(400, f"Password must be at least {min_len} characters.")
        col = mdb.query(College).filter(College.id == user.college_id).first()
        user.password_hash = hash_password(raw_pw)
        user.must_change_password = bool(body.force_password_change)
        user.is_locked = False
        mdb.commit()
        slug = col.slug if col else ""
        cname = col.name if col else ""
        uname = user.username

    revoked = revoke_all_user_sessions(user_id, subject_type="college_user")
    write_audit_log(
        "user.password_reset",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=slug,
        target_type="user",
        target_id=str(user_id),
        details={"user_id": uname, "revoked_sessions": revoked},
        ip_address=_client_ip(request),
    )
    return {
        "ok": True,
        "credentials": {
            "college_name": cname,
            "college_code": slug.upper(),
            "user_id": uname,
            "temporary_password": raw_pw,
            "login_path": "/login",
            "force_password_change": bool(body.force_password_change),
        },
        "revoked_sessions": revoked,
    }


@router.post("/users/{user_id}/lock")
def set_user_lock(
    user_id: int,
    body: BoolFlagPayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        user = mdb.query(TenantUser).filter(TenantUser.id == user_id).first()
        if not user:
            raise HTTPException(404, "User not found.")
        col = mdb.query(College).filter(College.id == user.college_id).first()
        user.is_locked = body.value
        mdb.commit()
        slug = col.slug if col else None
        uname = user.username

    revoked = revoke_all_user_sessions(user_id, subject_type="college_user") if body.value else 0
    write_audit_log(
        "user.locked" if body.value else "user.unlocked",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=slug,
        target_type="user",
        target_id=str(user_id),
        details={"user_id": uname, "revoked_sessions": revoked},
        ip_address=_client_ip(request),
    )
    return {"ok": True, "is_locked": body.value, "revoked_sessions": revoked}


@router.post("/users/{user_id}/status")
def set_user_status(
    user_id: int,
    body: BoolFlagPayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        user = mdb.query(TenantUser).filter(TenantUser.id == user_id).first()
        if not user:
            raise HTTPException(404, "User not found.")
        col = mdb.query(College).filter(College.id == user.college_id).first()
        user.is_active = body.value
        mdb.commit()
        slug = col.slug if col else None
        uname = user.username

    revoked = revoke_all_user_sessions(user_id, subject_type="college_user") if not body.value else 0
    write_audit_log(
        "user.activated" if body.value else "user.deactivated",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=slug,
        target_type="user",
        target_id=str(user_id),
        details={"user_id": uname, "revoked_sessions": revoked},
        ip_address=_client_ip(request),
    )
    return {"ok": True, "is_active": body.value, "revoked_sessions": revoked}


@router.post("/users/{user_id}/revoke-sessions")
def revoke_user_sessions_route(
    user_id: int,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        user = mdb.query(TenantUser).filter(TenantUser.id == user_id).first()
        if not user:
            raise HTTPException(404, "User not found.")
        col = mdb.query(College).filter(College.id == user.college_id).first()
        slug = col.slug if col else None
        uname = user.username

    revoked = revoke_all_user_sessions(user_id, subject_type="college_user")
    write_audit_log(
        "user.sessions_revoked",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=slug,
        target_type="user",
        target_id=str(user_id),
        details={"user_id": uname, "revoked_sessions": revoked},
        ip_address=_client_ip(request),
    )
    return {"ok": True, "revoked_sessions": revoked}


# --- Database Management ---
@router.get("/databases")
def list_databases(_ctx: dict = Depends(require_super_admin)):
    with open_master_session() as mdb:
        colleges = mdb.query(College).order_by(College.is_legacy_mssu.desc(), College.created_at.desc()).all()

    items = []
    for c in colleges:
        live = inspect_college_database(c.slug, "live")
        live["college_name"] = c.name
        live["college_code"] = c.slug.upper()
        live["college_status"] = c.status
        live["provisioning_status"] = c.provisioning_status
        live["provisioning_error"] = c.provisioning_error
        live["db_role"] = c.db_role_name or ("sqlite_isolated" if not is_postgres_mode() else "")
        live["is_legacy_mssu"] = bool(c.is_legacy_mssu)
        items.append(live)

        if c.demo_enabled:
            demo = inspect_college_database(c.slug, "demo")
            demo["college_name"] = c.name
            demo["college_code"] = c.slug.upper()
            demo["college_status"] = c.status
            demo["provisioning_status"] = "Ready" if demo.get("connected") else "Lazy"
            demo["db_role"] = c.db_role_name or ("sqlite_isolated" if not is_postgres_mode() else "")
            demo["is_legacy_mssu"] = bool(c.is_legacy_mssu)
            items.append(demo)

    return {
        "engine": "PostgreSQL" if is_postgres_mode() else "SQLite",
        "databases": items,
    }


@router.post("/databases/{slug}/verify")
def verify_database(slug: str, request: Request, ctx: dict = Depends(require_super_admin)):
    res = test_college_db(slug, ctx)
    write_audit_log(
        "database.verified",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=slug.lower(),
        target_type="database",
        target_id=slug.lower(),
        details={"live_connected": res["live"]["connected"]},
        ip_address=_client_ip(request),
    )
    return res


@router.post("/databases/{slug}/reset-demo")
def admin_reset_college_demo(slug: str, request: Request, ctx: dict = Depends(require_super_admin)):
    safe_slug = validate_college_slug(slug)
    summary = reset_college_demo_database(safe_slug)
    write_audit_log(
        "database.demo_reset",
        actor_type="super_admin",
        actor_id=ctx["uid"],
        actor_label=ctx["sub"],
        college_slug=safe_slug,
        target_type="database",
        target_id=f"{safe_slug}_demo",
        details=summary,
        ip_address=_client_ip(request),
    )
    return {"ok": True, "college_slug": safe_slug, "summary": summary}


# --- Active Sessions ---
@router.get("/sessions")
def list_active_sessions(_ctx: dict = Depends(require_super_admin)):
    now = utc_now()
    with open_master_session() as mdb:
        rows = (
            mdb.query(AuthSession)
            .filter(AuthSession.revoked_at.is_(None))
            .order_by(AuthSession.created_at.desc())
            .all()
        )
        active = [
            {
                "id": s.id,
                "subject_type": s.subject_type,
                "user_label": s.user_label,
                "college_slug": s.college_slug,
                "role": s.role,
                "mode": s.mode,
                "ip_address": s.ip_address,
                "created_at": _iso(s.created_at),
                "last_seen_at": _iso(s.last_seen_at),
                "expires_at": _iso(s.expires_at),
            }
            for s in rows
            if (ensure_utc(s.expires_at) or now) > now
        ]
        return {"items": active, "total": len(active)}


@router.post("/sessions/{session_id}/revoke")
def revoke_session_route(session_id: int, request: Request, ctx: dict = Depends(require_super_admin)):
    with open_master_session() as mdb:
        sess = mdb.query(AuthSession).filter(AuthSession.id == session_id).first()
        if not sess:
            raise HTTPException(404, "Session not found.")
        sess.revoked_at = utc_now()
        mdb.commit()
        write_audit_log(
            "session.revoked",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            college_slug=sess.college_slug,
            target_type="session",
            target_id=str(session_id),
            details={"user_label": sess.user_label},
            ip_address=_client_ip(request),
            mdb=mdb,
        )
    return {"ok": True}


# --- Activity Logs ---
@router.get("/logs")
def list_activity_logs(
    search: str = Query("", max_length=120),
    college_slug: str = Query("all", max_length=40),
    action: str = Query("all", max_length=80),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=5, le=100),
    _ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        query = mdb.query(AuditLog)
        if college_slug != "all":
            query = query.filter(AuditLog.college_slug == college_slug.strip().lower())
        if action != "all":
            query = query.filter(AuditLog.action.contains(action.strip()))
        if search.strip():
            like = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    AuditLog.actor_label.ilike(like),
                    AuditLog.action.ilike(like),
                    AuditLog.college_slug.ilike(like),
                    AuditLog.details_json.ilike(like),
                )
            )
        all_rows = query.order_by(AuditLog.created_at.desc()).limit(1000).all()
        return _paginate([_serialize_log(l) for l in all_rows], page, page_size)


# --- System Settings ---
@router.get("/settings")
def get_platform_settings(_ctx: dict = Depends(require_super_admin)):
    with open_master_session() as mdb:
        ps = get_or_create_platform_settings(mdb)
        return {
            "platform_name": ps.platform_name,
            "support_email": ps.support_email,
            "default_session_hours": ps.default_session_hours,
            "allow_demo_by_default": bool(ps.allow_demo_by_default),
            "password_min_length": ps.password_min_length,
            "max_failed_logins": ps.max_failed_logins,
            "lockout_seconds": ps.lockout_seconds,
            "maintenance_mode": bool(ps.maintenance_mode),
            "updated_at": _iso(ps.updated_at),
            "database_engine": "PostgreSQL" if is_postgres_mode() else "SQLite",
        }


@router.put("/settings")
def save_platform_settings(
    body: PlatformSettingsPayload,
    request: Request,
    ctx: dict = Depends(require_super_admin),
):
    with open_master_session() as mdb:
        ps = get_or_create_platform_settings(mdb)
        ps.platform_name = body.platform_name.strip()
        ps.support_email = body.support_email.strip()
        ps.default_session_hours = body.default_session_hours
        ps.allow_demo_by_default = body.allow_demo_by_default
        ps.password_min_length = body.password_min_length
        ps.max_failed_logins = body.max_failed_logins
        ps.lockout_seconds = body.lockout_seconds
        ps.maintenance_mode = body.maintenance_mode
        mdb.commit()
        mdb.refresh(ps)
        invalidate_auth_settings_cache()
        write_audit_log(
            "settings.updated",
            actor_type="super_admin",
            actor_id=ctx["uid"],
            actor_label=ctx["sub"],
            target_type="platform_settings",
            target_id="1",
            details={
                "default_session_hours": ps.default_session_hours,
                "password_min_length": ps.password_min_length,
                "maintenance_mode": ps.maintenance_mode,
            },
            ip_address=_client_ip(request),
            mdb=mdb,
        )
        return {
            "ok": True,
            "platform_name": ps.platform_name,
            "support_email": ps.support_email,
            "default_session_hours": ps.default_session_hours,
            "allow_demo_by_default": bool(ps.allow_demo_by_default),
            "password_min_length": ps.password_min_length,
            "max_failed_logins": ps.max_failed_logins,
            "lockout_seconds": ps.lockout_seconds,
            "maintenance_mode": bool(ps.maintenance_mode),
            "updated_at": _iso(ps.updated_at),
        }
