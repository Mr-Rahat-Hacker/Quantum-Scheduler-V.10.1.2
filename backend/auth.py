import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .db import AdminAccount
from .tenancy import (
    AuthSession,
    College,
    SuperAdmin,
    TenantUser,
    ensure_utc,
    get_or_create_platform_settings,
    is_college_expired,
    open_master_session,
    utc_now,
)

# Session signing secret comes from env var or ephemeral cryptographic fallback (never hardcoded)
_EPHEMERAL_SECRET = secrets.token_bytes(32)
TOKEN_TTL_SECONDS = 60 * 60 * 24  # 24 hours

# Lightweight in-memory login failure limiter (per client IP + scope)
_FAILED_LOGINS: dict = {}
_MAX_FAILED_ATTEMPTS = 5
_LOCKOUT_SECONDS = 60


_settings_cache: Optional[dict] = None
_settings_cache_ts: float = 0.0
_SETTINGS_CACHE_TTL = 60.0


def invalidate_auth_settings_cache() -> None:
    global _settings_cache, _settings_cache_ts
    _settings_cache = None
    _settings_cache_ts = 0.0


def _get_cached_auth_settings() -> dict:
    global _settings_cache, _settings_cache_ts
    now = time.time()
    if _settings_cache is not None and (now - _settings_cache_ts) < _SETTINGS_CACHE_TTL:
        return _settings_cache
    try:
        with open_master_session() as mdb:
            ps = get_or_create_platform_settings(mdb)
            data = {
                "max_failed_logins": max(3, int(ps.max_failed_logins or _MAX_FAILED_ATTEMPTS)),
                "lockout_seconds": max(15, int(ps.lockout_seconds or _LOCKOUT_SECONDS)),
                "default_session_hours": max(1, min(int(ps.default_session_hours or 24), 168)),
            }
            _settings_cache = data
            _settings_cache_ts = now
            return data
    except Exception:
        return {
            "max_failed_logins": _MAX_FAILED_ATTEMPTS,
            "lockout_seconds": _LOCKOUT_SECONDS,
            "default_session_hours": 24,
        }


def _get_rate_limit_config() -> tuple[int, int]:
    cfg = _get_cached_auth_settings()
    return cfg["max_failed_logins"], cfg["lockout_seconds"]


def check_login_rate_limit(client_ip: str) -> None:
    now = time.time()
    max_attempts, _ = _get_rate_limit_config()
    rec = _FAILED_LOGINS.get(client_ip)
    if not rec:
        return
    attempts, locked_until = rec
    if locked_until > now:
        wait_s = int(locked_until - now) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {wait_s}s.",
        )
    if attempts >= max_attempts:
        _FAILED_LOGINS.pop(client_ip, None)


def record_login_failure(client_ip: str) -> None:
    now = time.time()
    max_attempts, lockout_seconds = _get_rate_limit_config()
    attempts, _ = _FAILED_LOGINS.get(client_ip, (0, 0.0))
    attempts += 1
    locked_until = now + lockout_seconds if attempts >= max_attempts else 0.0
    _FAILED_LOGINS[client_ip] = (attempts, locked_until)


def clear_login_failures(client_ip: str) -> None:
    _FAILED_LOGINS.pop(client_ip, None)


def _get_signing_key() -> bytes:
    env_secret = os.environ.get("SESSION_SECRET", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    return _EPHEMERAL_SECRET


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(dk_b64.encode())
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _get_session_ttl_seconds() -> int:
    cfg = _get_cached_auth_settings()
    return cfg["default_session_hours"] * 3600


def create_session_token(
    username: str,
    college_slug: str = "mssu",
    mode: str = "live",
    user_id: Optional[int] = None,
    role: str = "admin",
    subject_type: str = "college_user",
    jti: Optional[str] = None,
    ttl_seconds: Optional[int] = None,
) -> str:
    safe_mode = "demo" if str(mode).lower() == "demo" else "live"
    token_jti = jti or secrets.token_hex(16)
    now_ts = int(time.time())
    ttl = ttl_seconds or TOKEN_TTL_SECONDS
    payload = {
        "sub": username,
        "stype": subject_type,
        "cid": None if subject_type == "super_admin" else (college_slug or "mssu").strip().lower(),
        "mode": safe_mode,
        "uid": user_id,
        "role": role or "admin",
        "iat": now_ts,
        "exp": now_ts + ttl,
        "jti": token_jti,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).rstrip(b"=")
    sig = hmac.new(_get_signing_key(), raw, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=")
    return f"{raw.decode('ascii')}.{sig_b64.decode('ascii')}"


def create_tracked_session(
    *,
    username: str,
    subject_type: str,
    user_id: Optional[int],
    role: str,
    college_slug: Optional[str] = "mssu",
    mode: str = "live",
    ip_address: str = "",
    user_agent: str = "",
    mdb: Optional[Session] = None,
) -> str:
    """Create a signed token backed by a revocable AuthSession row (reuses mdb if passed)."""
    ttl = _get_session_ttl_seconds()
    jti = secrets.token_hex(16)
    now = utc_now()
    expires = now + timedelta(seconds=ttl)
    row = AuthSession(
        jti=jti,
        subject_type=subject_type,
        subject_id=user_id,
        user_label=(username or "")[:64],
        college_slug=None if subject_type == "super_admin" else (college_slug or "mssu").strip().lower(),
        role=role,
        mode="live" if subject_type == "super_admin" else ("demo" if mode == "demo" else "live"),
        ip_address=(ip_address or "")[:64],
        user_agent=(user_agent or "")[:255],
        created_at=now,
        last_seen_at=now,
        expires_at=expires,
        revoked_at=None,
    )
    if mdb is not None:
        mdb.add(row)
        mdb.flush()
    else:
        with open_master_session() as session:
            session.add(row)
            session.commit()

    return create_session_token(
        username=username,
        college_slug=college_slug or "mssu",
        mode=mode,
        user_id=user_id,
        role=role,
        subject_type=subject_type,
        jti=jti,
        ttl_seconds=ttl,
    )


def revoke_session_by_jti(jti: Optional[str], mdb: Optional[Session] = None) -> bool:
    if not jti:
        return False
    if mdb is not None:
        row = mdb.query(AuthSession).filter(AuthSession.jti == jti, AuthSession.revoked_at.is_(None)).first()
        if not row:
            return False
        row.revoked_at = utc_now()
        mdb.flush()
        return True
    with open_master_session() as session:
        row = session.query(AuthSession).filter(AuthSession.jti == jti, AuthSession.revoked_at.is_(None)).first()
        if not row:
            return False
        row.revoked_at = utc_now()
        session.commit()
        return True


def revoke_all_college_sessions(college_slug: str) -> int:
    now = utc_now()
    with open_master_session() as mdb:
        rows = (
            mdb.query(AuthSession)
            .filter(
                AuthSession.college_slug == college_slug,
                AuthSession.subject_type == "college_user",
                AuthSession.revoked_at.is_(None),
            )
            .all()
        )
        for row in rows:
            row.revoked_at = now
        mdb.commit()
        return len(rows)


def revoke_all_user_sessions(user_id: int, subject_type: str = "college_user") -> int:
    now = utc_now()
    with open_master_session() as mdb:
        rows = (
            mdb.query(AuthSession)
            .filter(
                AuthSession.subject_id == user_id,
                AuthSession.subject_type == subject_type,
                AuthSession.revoked_at.is_(None),
            )
            .all()
        )
        for row in rows:
            row.revoked_at = now
        mdb.commit()
        return len(rows)


def verify_session_token(token: str) -> Optional[dict]:
    if not token or "." not in token:
        return None
    try:
        raw_str, sig_str = token.split(".", 1)
        expected_sig = hmac.new(_get_signing_key(), raw_str.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode("ascii")
        if not hmac.compare_digest(sig_str, expected_b64):
            return None
        padded = raw_str + "=" * (-len(raw_str) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            return None
        payload.setdefault("stype", "super_admin" if payload.get("role") == "super_admin" else "college_user")
        if payload["stype"] != "super_admin":
            payload.setdefault("cid", "mssu")
        payload.setdefault("mode", "live")
        payload.setdefault("role", "admin")
        if payload["mode"] not in ("live", "demo"):
            return None
        return payload
    except Exception:
        return None


def verify_active_session(token: str, *, allow_untracked_for_unit_tests: bool = False) -> Optional[dict]:
    """Validate HMAC token AND live DB session/college/user status."""
    payload = verify_session_token(token)
    if not payload:
        return None

    jti = payload.get("jti")
    now = utc_now()

    with open_master_session() as mdb:
        if jti:
            sess = mdb.query(AuthSession).filter(AuthSession.jti == jti).first()
            if sess is not None:
                if sess.revoked_at is not None:
                    return None
                exp = ensure_utc(sess.expires_at)
                if exp is not None and exp < now:
                    return None
                # Touch last_seen_at sparingly
                last_seen = ensure_utc(sess.last_seen_at)
                if last_seen is None or (now - last_seen).total_seconds() > 60:
                    sess.last_seen_at = now
                    mdb.commit()
            elif not allow_untracked_for_unit_tests:
                return None

        if payload.get("stype") == "super_admin":
            uid = payload.get("uid")
            sa = mdb.query(SuperAdmin).filter(SuperAdmin.id == uid).first() if uid is not None else None
            if not sa or not sa.is_active:
                return None
            return payload

        slug = payload.get("cid")
        if not slug:
            return None
        college = mdb.query(College).filter(College.slug == slug).first()
        if college:
            if (college.status or "Active") != "Active":
                return None
            if is_college_expired(college):
                return None
            uid = payload.get("uid")
            if uid is not None:
                user = mdb.query(TenantUser).filter(TenantUser.id == uid, TenantUser.college_id == college.id).first()
                if not user or not user.is_active or user.is_locked:
                    return None
                payload["must_change_password"] = bool(user.must_change_password)
        return payload


def is_auth_enabled() -> bool:
    """Toggle authentication via AUTH_ENABLED env var (defaults to false for testing)."""
    val = os.environ.get("AUTH_ENABLED", "false").strip().lower()
    return val in ("1", "true", "yes", "on")


def get_env_admin_password() -> str:
    return os.environ.get("ADMIN_PASSWORD", "").strip()


def is_admin_configured(db: Session) -> bool:
    if get_env_admin_password():
        return True
    return db.query(AdminAccount).filter(AdminAccount.id == 1).first() is not None


def verify_admin_credentials(db: Session, password: str) -> bool:
    env_pw = get_env_admin_password()
    if env_pw:
        return hmac.compare_digest(password.encode("utf-8"), env_pw.encode("utf-8"))
    account = db.query(AdminAccount).filter(AdminAccount.id == 1).first()
    if not account:
        return False
    return verify_password(password, account.password_hash)


def extract_bearer_token(request: Request) -> Optional[str]:
    from .browser_session import resolve
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return resolve(request, auth_header[7:].strip())
    path = request.url.path or ""
    if request.method == "GET" and (
        path.startswith("/api/solver/stream/") or path.endswith(("/export/course", "/export/faculty", "/export/lab"))
    ):
        qp_token = request.query_params.get("token", "").strip()
        if qp_token:
            return resolve(request, qp_token)
    return None


def require_super_admin(request: Request) -> dict:
    """Strictly requires a valid, active, non-revoked Super Admin session.

    Never bypassed by AUTH_ENABLED=false. Rejects college admin tokens with 403.
    """
    token = extract_bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Super Admin authentication required.",
        )
    raw_payload = verify_session_token(token)
    if not raw_payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Super Admin session.",
        )
    if raw_payload.get("stype") != "super_admin" or raw_payload.get("role") != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Super Admin privileges required.",
        )
    active = verify_active_session(token)
    if not active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Super Admin session expired or revoked.",
        )
    return active


def require_admin(request: Request) -> dict:
    token = extract_bearer_token(request)
    if token:
        payload = verify_active_session(token)
        if payload:
            if payload.get("stype") == "super_admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Use a college administrator account to access college workspace endpoints.",
                )
            # Block college workspace routes until mandatory first-login password change is completed
            path = request.url.path or ""
            exempt = (
                "/api/auth/status",
                "/api/auth/change-password",
                "/api/auth/logout",
            )
            if payload.get("must_change_password") and not any(path.startswith(p) for p in exempt):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Password change required before accessing the workspace.",
                )
            return payload
        if is_auth_enabled():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired, revoked, or college deactivated. Please sign in again.",
            )
        # Even in testing mode, reject an explicitly attached revoked/deactivated token
        if verify_session_token(token) is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired, revoked, or college deactivated. Please sign in again.",
            )
    if not is_auth_enabled():
        return {"sub": "admin", "cid": "mssu", "mode": "live", "uid": None, "role": "admin", "stype": "college_user", "testing_mode": True}
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Admin authentication required.",
    )
