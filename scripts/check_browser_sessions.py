"""Run from repo root with python -m scripts.check_browser_sessions [--postgres].
Uses disposable SQLite or a fresh local pgserver cluster. Requires httpx.
"""
import os
import secrets
import sys
import tempfile
from pathlib import Path


def run(tmp):
    for key in ("POSTGRES_ADMIN_URL", "TENANT_DB_BASE_URL", "MASTER_DATABASE_URL", "ADMIN_PASSWORD"):
        os.environ.pop(key, None)
    os.environ.pop("AUTH_ENABLED", None)
    os.environ.update(SESSION_SECRET=secrets.token_hex(32),
                      TENANTS_DB_DIR=str(tmp), DATABASE_URL=f"sqlite:///{tmp}/local.db")
    if "--postgres" in sys.argv:
        import pgserver
        import psycopg
        server = pgserver.get_server(tmp / "pg")
        url = server.get_uri("postgres")
        with psycopg.connect(url, autocommit=True) as db:
            db.execute("CREATE DATABASE quantum_master")
        os.environ.update(POSTGRES_ADMIN_URL=url, TENANT_DB_BASE_URL=url,
                          MASTER_DATABASE_URL=server.get_uri("quantum_master"))

    from fastapi.testclient import TestClient
    from backend.main import app
    from backend.bootstrap_super_admin import bootstrap_super_admin
    from backend.provisioning import ensure_default_databases

    browser = {"X-QS-Session": "browser"}
    restore = "/api/auth/browser-session"
    pw = secrets.token_hex(14)

    def auth(handle):
        return {**browser, "Authorization": f"Bearer {handle}"}

    with TestClient(app, base_url="https://localhost") as c:
        status = c.get("/api/auth/status").json()
        assert status["auth_enabled"] is True and status["authenticated"] is False
        assert c.get("/api/settings").status_code == 401
        assert c.post(restore).status_code == 403
        assert c.post(restore, headers={**browser, "Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert not any(c.post(restore, headers=browser).json().values())
        assert c.post("/api/auth/setup", json={"password": pw}, headers=browser).is_success
        ensure_default_databases()
        if "--postgres" in sys.argv:
            with psycopg.connect(server.get_uri("quantum_mssu_demo")) as db:
                assert db.execute("SELECT current_database()").fetchone()[0] == "quantum_mssu_demo"
        bootstrap_super_admin("testowner", pw)
        for prefix, role, body in [
            ("", "college_user", {"username": "admin", "college_slug": "mssu", "password": pw}),
            ("/super-admin", "super_admin", {"user_id": "testowner", "password": pw}),
        ]:
            r = c.post("/api" + prefix + "/auth/login", json=body, headers=browser)
            assert r.is_success, r.status_code
            assert all(x in r.headers["set-cookie"] for x in ("HttpOnly", "Secure", "SameSite=lax"))
            handle = r.json()["token"]
            assert handle.startswith("browser.")
            assert c.post(restore, headers=browser).json()[role] == handle
        sessions = c.post(restore, headers=browser).json()
        college, platform = sessions["college_user"], sessions["super_admin"]
        assert c.get("/api/auth/status", headers=auth(college)).json()["authenticated"]
        assert c.get("/api/super-admin/auth/me", headers=auth(platform)).is_success
        assert c.get("/api/super-admin/auth/me", headers=auth(college)).status_code == 401
        assert c.get("/api/settings", headers=auth(platform)).status_code == 401
        old = dict(c.cookies)
        assert c.post("/api/auth/logout", headers=auth(college)).is_success
        assert c.post(restore, headers=browser).json() == {"college_user": None, "super_admin": platform}
        assert c.post("/api/super-admin/auth/logout", headers=auth(platform)).is_success
        assert not dict(c.cookies)
        assert c.get("/api/settings").status_code == 401
        assert c.get("/api/auth/status").json()["authenticated"] is False
        c.cookies.update(old)
        assert not any(c.post(restore, headers=browser).json().values())
        r = c.post("/api/auth/login", json={"username": "admin", "college_slug": "mssu", "password": pw})
        assert not r.json()["token"].startswith("browser.")
        assert c.get("/api/settings", headers=auth(r.json()["token"])).is_success
    if "--postgres" in sys.argv:
        server.cleanup()
    print("Session and database smoke checks passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
