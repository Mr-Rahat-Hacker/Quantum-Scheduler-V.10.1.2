"""End-to-end tests for Super Admin module, college provisioning, RBAC, and tenant isolation."""

import pytest
from fastapi.testclient import TestClient

from backend.bootstrap_super_admin import bootstrap_super_admin
from backend.db import Course
from backend.main import app
from backend.tenancy import (
    College,
    MSSU_FULL_NAME,
    MSSU_SLUG,
    ensure_mssu_bootstrapped,
    open_master_session,
    open_tenant_session,
    reset_all_caches_for_tests,
)


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    """Run each test with isolated master + tenant SQLite DBs and AUTH_ENABLED=true."""
    tenants_dir = str(tmp_path / "tenants")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-for-pytest-only-change-in-prod")
    monkeypatch.delenv("TENANT_DB_BASE_URL", raising=False)
    monkeypatch.delenv("MASTER_DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_ADMIN_URL", raising=False)

    reset_all_caches_for_tests(tenants_dir=tenants_dir)
    ensure_mssu_bootstrapped()
    bootstrap_super_admin(
        user_id="owner",
        password="OwnerStrongPassword!99",
        full_name="Platform Owner",
        email="owner@example.com",
    )
    with TestClient(app) as client:
        yield client
    reset_all_caches_for_tests()


def _sa_login(client: TestClient, user_id="owner", password="OwnerStrongPassword!99") -> str:
    res = client.post("/api/super-admin/auth/login", json={"user_id": user_id, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["token"]


def test_public_college_registration_disabled(isolated_env: TestClient):
    res = isolated_env.post(
        "/api/auth/register-college",
        json={
            "college_name": "Unauthorized College",
            "college_slug": "hack1",
            "username": "admin",
            "temp_password": "Password123!",
        },
    )
    assert res.status_code == 403


def test_mssu_preserved_in_super_admin(isolated_env: TestClient):
    sa_token = _sa_login(isolated_env)
    res = isolated_env.get("/api/super-admin/colleges", headers={"Authorization": f"Bearer {sa_token}"})
    assert res.status_code == 200
    items = res.json()["items"]
    mssu = [c for c in items if c["slug"] == MSSU_SLUG]
    assert len(mssu) == 1
    assert mssu[0]["name"] == MSSU_FULL_NAME
    assert mssu[0]["is_legacy_mssu"] is True
    assert mssu[0]["status"] == "Active"


def test_full_super_admin_college_lifecycle(isolated_env: TestClient):
    # 1. Super Admin login & dashboard stats
    sa_token = _sa_login(isolated_env)
    sa_headers = {"Authorization": f"Bearer {sa_token}"}

    dash_before = isolated_env.get("/api/super-admin/dashboard", headers=sa_headers)
    assert dash_before.status_code == 200
    assert dash_before.json()["stats"]["total_colleges"] == 1

    # 2. Create ABC College + ABC001 admin
    create_res = isolated_env.post(
        "/api/super-admin/colleges",
        headers=sa_headers,
        json={
            "college_code": "ABC",
            "college_name": "ABC Engineering College",
            "university_name": "Test University",
            "city": "Pune",
            "state": "Maharashtra",
            "email": "office@abc.edu",
            "mobile_number": "9876543210",
            "contact_person": "Dr. Sharma",
            "admin_full_name": "Prof. Rao",
            "admin_user_id": "ABC001",
            "admin_email": "rao@abc.edu",
            "force_password_change": True,
            "account_status": "Active",
            "enable_demo_mode": True,
        },
    )
    assert create_res.status_code == 201, create_res.text
    creds = create_res.json()["credentials"]
    assert creds["college_code"] == "ABC"
    assert creds["user_id"] == "abc001"
    temp_pw = creds["temporary_password"]
    assert len(temp_pw) >= 12

    # Duplicate code rejected
    dup_res = isolated_env.post(
        "/api/super-admin/colleges",
        headers=sa_headers,
        json={
            "college_code": "ABC",
            "college_name": "Duplicate College",
            "admin_full_name": "Dup Admin",
            "admin_user_id": "DUP001",
        },
    )
    assert dup_res.status_code == 409

    # 3. College Admin login using College Code + User ID + temp password
    login_res = isolated_env.post(
        "/api/auth/login",
        json={"college_slug": "ABC", "username": "ABC001", "password": temp_pw},
    )
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["must_change_password"] is True
    col_token = login_res.json()["token"]
    col_headers = {"Authorization": f"Bearer {col_token}"}

    # Blocked from workspace routes until mandatory password change completes
    blocked_ws = isolated_env.get("/api/data/courses", headers=col_headers)
    assert blocked_ws.status_code == 403

    # Complete first-login password change
    pw_res = isolated_env.post(
        "/api/auth/change-password",
        headers=col_headers,
        json={"new_password": "NewStrongPassword#2027"},
    )
    assert pw_res.status_code == 200, pw_res.text
    col_token = pw_res.json()["token"]
    col_headers = {"Authorization": f"Bearer {col_token}"}

    # 4. College Admin MUST NEVER access Super Admin endpoints
    assert isolated_env.get("/api/super-admin/dashboard", headers=col_headers).status_code == 403
    assert isolated_env.get("/api/super-admin/colleges", headers=col_headers).status_code == 403

    # 5. Live DB starts empty; write course in ABC Live; verify Demo Mode is isolated & MSSU unchanged
    assert isolated_env.get("/api/data/courses", headers=col_headers).json() == []
    add_c = isolated_env.post(
        "/api/data/courses",
        headers=col_headers,
        json={"course_id": "ABC-CS-1", "course_name": "BTech CS Sem 1"},
    )
    assert add_c.status_code == 200

    # Switch to Demo Mode
    sw_demo = isolated_env.post("/api/workspace/mode", headers=col_headers, json={"mode": "demo", "mark_welcome_done": True})
    assert sw_demo.status_code == 200
    demo_headers = {"Authorization": f"Bearer {sw_demo.json()['token']}"}
    demo_courses = isolated_env.get("/api/data/courses", headers=demo_headers).json()
    assert len(demo_courses) == 6
    assert all(c["course_id"] != "ABC-CS-1" for c in demo_courses)

    # Confirm MSSU Live DB does NOT contain ABC-CS-1
    with open_tenant_session(MSSU_SLUG, "live") as mssu_db:
        assert mssu_db.query(Course).filter(Course.course_id == "ABC-CS-1").first() is None

    # 6. Deactivate ABC college -> existing session IMMEDIATELY revoked and login blocked
    deact = isolated_env.post("/api/super-admin/colleges/abc/status", headers=sa_headers, json={"status": "Inactive"})
    assert deact.status_code == 200
    assert deact.json()["revoked_sessions"] >= 1

    assert isolated_env.get("/api/data/courses", headers=demo_headers).status_code == 401
    blocked_login = isolated_env.post(
        "/api/auth/login",
        json={"college_slug": "ABC", "username": "ABC001", "password": "NewStrongPassword#2027"},
    )
    assert blocked_login.status_code == 403

    # 7. Reactivate ABC college -> login succeeds & data persisted
    react = isolated_env.post("/api/super-admin/colleges/abc/status", headers=sa_headers, json={"status": "Active"})
    assert react.status_code == 200

    relogin = isolated_env.post(
        "/api/auth/login",
        json={"college_slug": "ABC", "username": "ABC001", "password": "NewStrongPassword#2027"},
    )
    assert relogin.status_code == 200
    live_headers = {"Authorization": f"Bearer {relogin.json()['token']}"}
    courses_after = isolated_env.get("/api/data/courses", headers=live_headers).json()
    assert [c["course_id"] for c in courses_after] == ["ABC-CS-1"]

    # 8. Reset password from Super Admin
    users_res = isolated_env.get("/api/super-admin/users?college_slug=abc", headers=sa_headers)
    admin_user_id = users_res.json()["items"][0]["id"]
    reset_res = isolated_env.post(f"/api/super-admin/users/{admin_user_id}/reset-password", headers=sa_headers, json={})
    assert reset_res.status_code == 200
    reset_pw = reset_res.json()["credentials"]["temporary_password"]
    assert isolated_env.get("/api/data/courses", headers=live_headers).status_code == 401
    assert isolated_env.post(
        "/api/auth/login",
        json={"college_slug": "ABC", "username": "ABC001", "password": reset_pw},
    ).status_code == 200

    # 9. Audit logs recorded
    logs = isolated_env.get("/api/super-admin/logs?college_slug=abc", headers=sa_headers).json()["items"]
    actions = {l["action"] for l in logs}
    assert "college.created_and_provisioned" in actions
    assert "college.deactivated" in actions
    assert "college.activated" in actions
    assert "user.password_reset" in actions


def test_cross_college_isolation_and_restart_persistence(isolated_env: TestClient):
    sa_token = _sa_login(isolated_env)
    sa_headers = {"Authorization": f"Bearer {sa_token}"}

    c1 = isolated_env.post(
        "/api/super-admin/colleges",
        headers=sa_headers,
        json={"college_code": "XYZ", "college_name": "XYZ College", "admin_full_name": "X Admin", "admin_user_id": "XYZ001", "force_password_change": False},
    ).json()["credentials"]
    c2 = isolated_env.post(
        "/api/super-admin/colleges",
        headers=sa_headers,
        json={"college_code": "PQR", "college_name": "PQR College", "admin_full_name": "P Admin", "admin_user_id": "PQR001", "force_password_change": False},
    ).json()["credentials"]

    t1 = isolated_env.post("/api/auth/login", json={"college_slug": "xyz", "username": "xyz001", "password": c1["temporary_password"]}).json()["token"]
    t2 = isolated_env.post("/api/auth/login", json={"college_slug": "pqr", "username": "pqr001", "password": c2["temporary_password"]}).json()["token"]

    isolated_env.post("/api/data/courses", headers={"Authorization": f"Bearer {t1}"}, json={"course_id": "XYZ-ONLY", "course_name": "XYZ Secret"})
    pqr_courses = isolated_env.get("/api/data/courses", headers={"Authorization": f"Bearer {t2}"}).json()
    assert pqr_courses == []

    # Simulate application restart by disposing all cached SQLAlchemy engines
    reset_all_caches_for_tests()
    with open_master_session() as mdb:
        assert mdb.query(College).filter(College.slug == "xyz").first() is not None
        assert mdb.query(College).filter(College.slug == "pqr").first() is not None
    with open_tenant_session("xyz", "live") as xdb:
        assert xdb.query(Course).filter(Course.course_id == "XYZ-ONLY").first() is not None
