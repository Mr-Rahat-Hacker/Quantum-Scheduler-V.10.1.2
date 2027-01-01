"""Same-origin SPA sessions. API clients retain the original bearer protocol."""
import hashlib
import time

from fastapi import HTTPException, Request, Response

from .auth import verify_active_session, verify_session_token


def _name(request: Request, platform: bool) -> str:
    # Use a host-only cookie even behind TLS-terminating proxies.
    prefix = "" if request.url.hostname in {"localhost", "127.0.0.1", "::1", "testserver"} and request.url.scheme == "http" else "__Host-"
    return prefix + ("qs_platform" if platform else "qs_college")


def _handle(token: str) -> str:
    # A handle alone cannot authenticate. Bind tabs to their original account/mode.
    return "browser." + hashlib.sha256(token.encode()).hexdigest()


def _browser(request: Request) -> bool:
    if request.headers.get("x-qs-session") != "browser":
        return False
    if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        raise HTTPException(403, "Same-origin request required")
    return True


def issue(request: Request, response: Response, token: str, platform: bool = False) -> str:
    response.headers["Cache-Control"] = "no-store"
    if not _browser(request):
        return token
    payload = verify_session_token(token)
    if not payload:
        raise HTTPException(500, "Could not issue session")
    name = _name(request, platform)
    response.set_cookie(name, token, httponly=True, secure=name.startswith("__Host-"),
                        samesite="lax", path="/", max_age=max(0, payload["exp"] - int(time.time())))
    return _handle(token)


def resolve(request: Request, value: str) -> str:
    if not value.startswith("browser."):
        return value
    platform = request.url.path.startswith("/api/super-admin/")
    token = request.cookies.get(_name(request, platform))
    if not token or _handle(token) != value:
        raise HTTPException(401, "Session changed or expired. Reload and sign in again.")
    return token


def clear(request: Request, response: Response, platform: bool = False) -> None:
    if _browser(request):
        name = _name(request, platform)
        response.delete_cookie(name, path="/", httponly=True, secure=name.startswith("__Host-"), samesite="lax")


def restore(request: Request, response: Response):
    if not _browser(request):
        raise HTTPException(403, "Browser session header required")
    response.headers["Cache-Control"] = "no-store"
    handles = {}
    for platform, role in ((False, "college_user"), (True, "super_admin")):
        token = request.cookies.get(_name(request, platform))
        payload = verify_active_session(token) if token else None
        handles[role] = _handle(token) if payload and payload.get("stype") == role else None
    return handles
