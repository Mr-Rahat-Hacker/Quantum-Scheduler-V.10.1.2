"""Tests for Multi-College SaaS Demo Mode, First-Time Onboarding, and DB Isolation."""

import csv
import io
import os
import threading

import pytest
from openpyxl import load_workbook

from backend.auth import create_session_token, verify_session_token
from backend.data_utils import run_precheck
from backend.db import Course, DEFAULT_SETTINGS, TimetableVersion
from backend.demo_seed import (
    DEMO_COLLEGE_PROFILE,
    DEMO_SETTINGS,
    _build_demo_entities,
    _generate_verified_demo_schedule,
    verify_schedule_constraints,
)
from backend.excel_export import generate_excel_bytes
from backend.main import SolverJob, _active_jobs, _jobs_lock, _get_scoped_job
from backend.tenancy import (
    MSSU_SLUG,
    demo_db_exists,
    ensure_mssu_bootstrapped,
    open_master_session,
    open_tenant_session,
    reset_all_caches_for_tests,
    reset_college_demo_database,
    validate_college_slug,
)


def test_demo_dataset_counts_and_zero_mssu_overlap():
    ents = _build_demo_entities()
    assert len(DEMO_COLLEGE_PROFILE["departments"]) == 3
    assert len(ents["courses"]) == 6
    assert len(ents["subjects"]) == 36
    assert len(ents["faculty"]) == 20
    assert len(ents["rooms"]) == 8
    assert len(ents["labs"]) == 4

    with open("data/faculty.csv", encoding="utf-8") as f:
        mssu_names = {r["faculty_name"].strip().lower() for r in csv.DictReader(f)}
    demo_names = {fac["faculty_name"].strip().lower() for fac in ents["faculty"]}
    assert not (mssu_names & demo_names), "Demo dataset must never reuse MSSU faculty names."

    pc = run_precheck(ents, DEMO_SETTINGS)
    assert pc["ready"] is True, pc["blockers"]
    assert not pc["warnings"]


def test_demo_timetable_is_clash_free_and_respects_constraints():
    ents = _build_demo_entities()
    pub = _generate_verified_demo_schedule(ents, DEMO_SETTINGS, seed=101, prefer_compact=True)
    draft = _generate_verified_demo_schedule(ents, DEMO_SETTINGS, seed=307, prefer_compact=False)

    assert verify_schedule_constraints(pub, ents, DEMO_SETTINGS) == []
    assert verify_schedule_constraints(draft, ents, DEMO_SETTINGS) == []

    expected_hours = sum(s["lecture_hours"] + s["lab_hours"] for s in ents["subjects"])
    assert sum(a["duration"] for a in pub) == expected_hours
    assert sum(a["duration"] for a in draft) == expected_hours


def test_demo_excel_export_is_labeled_demo_and_preserves_legacy_colors():
    entities = {
        "courses": [{"course_id": "C1", "course_name": "Div-A"}],
        "subjects": [{"course_id": "C1", "subject_id": "OS", "subject_name": "Operating System", "lecture_hours": 1, "lab_hours": 2}],
        "faculty": [{"faculty_id": "F1", "faculty_name": "Prof A", "subjects": "OS"}],
        "rooms": [{"room_id": "R1", "capacity": 40, "course_id": "C1"}],
        "labs": [{"lab_id": "L1", "subject_id": "OS", "capacity": 40}],
    }
    assignments = [
        {"course_id": "C1", "subject_id": "OS", "faculty_id": "F1", "day_index": 0, "slot_index": 0, "duration": 1, "location_id": "R1", "session_type": "Lecture"},
        {"course_id": "C1", "subject_id": "OS", "faculty_id": "F1", "day_index": 1, "slot_index": 2, "duration": 2, "location_id": "L1", "session_type": "Lab2H"},
    ]
    xlsx = generate_excel_bytes("course", entities, DEFAULT_SETTINGS, assignments, is_demo=True)
    wb = load_workbook(io.BytesIO(xlsx))
    ws = wb.active
    assert "DEMO" in str(ws["A1"].value)
    assert "Div-A" in str(ws["A1"].value)
    assert "DEMO" in (wb.properties.title or "")
    assert ws["A1"].fill.start_color.rgb.endswith("E800A3")
    assert ws["B4"].fill.start_color.rgb.endswith("FFFF00")
    lec_rgb = ws["B2"].fill.start_color.rgb[-6:]
    lab_rgb = ws["C5"].fill.start_color.rgb[-6:]
    assert lec_rgb != lab_rgb
    def _lum(hx):
        return 0.2126 * int(hx[0:2], 16) + 0.7152 * int(hx[2:4], 16) + 0.0722 * int(hx[4:6], 16)
    assert _lum(lab_rgb) > _lum(lec_rgb)


def test_session_tokens_bind_college_and_mode():
    live_tok = create_session_token("admin", college_slug="abc", mode="live", user_id=7)
    demo_tok = create_session_token("admin", college_slug="abc", mode="demo", user_id=7)

    p_live = verify_session_token(live_tok)
    p_demo = verify_session_token(demo_tok)
    assert p_live["cid"] == "abc" and p_live["mode"] == "live"
    assert p_demo["cid"] == "abc" and p_demo["mode"] == "demo"


def test_slug_validation_blocks_path_traversal():
    assert validate_college_slug("abc_eng-1") == "abc_eng-1"
    for bad in ("../mssu", "a/b", "", "x", "bad slug!", "UPPER"):
        if bad == "UPPER":
            assert validate_college_slug(bad) == "upper"
        else:
            with pytest.raises(ValueError):
                validate_college_slug(bad)


def test_tenant_isolation_lazy_demo_reset_and_restart_persistence(tmp_path):
    reset_all_caches_for_tests(str(tmp_path))
    try:
        ensure_mssu_bootstrapped("data")

        # Register College A and College B lazily (demo DBs must NOT exist yet)
        with open_master_session() as mdb:
            from backend.tenancy import College
            mdb.add(College(slug="college-a", name="College A", has_completed_welcome=False))
            mdb.add(College(slug="college-b", name="College B", has_completed_welcome=False))
            mdb.commit()

        assert demo_db_exists("college-a") is False
        assert demo_db_exists("college-b") is False

        # Add a LIVE course to College A
        with open_tenant_session("college-a", "live") as db_a_live:
            db_a_live.add(Course(course_id="LIVE-A1", course_name="Live Course A"))
            db_a_live.commit()

        # Lazily open DEMO DB for College A and mutate it
        with open_tenant_session("college-a", "demo") as db_a_demo:
            assert db_a_demo.query(Course).count() == 6
            assert db_a_demo.query(TimetableVersion).count() == 2
            db_a_demo.add(Course(course_id="DEMO-ONLY", course_name="Temp Demo Course"))
            db_a_demo.commit()

        # College B demo must NOT see College A's mutation
        with open_tenant_session("college-b", "demo") as db_b_demo:
            assert db_b_demo.query(Course).filter(Course.course_id == "DEMO-ONLY").first() is None
            assert db_b_demo.query(Course).count() == 6

        # Reset College A DEMO must restore baseline WITHOUT touching College A LIVE
        reset_college_demo_database("college-a")
        with open_tenant_session("college-a", "demo") as db_a_demo:
            assert db_a_demo.query(Course).filter(Course.course_id == "DEMO-ONLY").first() is None
            assert db_a_demo.query(Course).count() == 6
        with open_tenant_session("college-a", "live") as db_a_live:
            assert db_a_live.query(Course).filter(Course.course_id == "LIVE-A1").first() is not None

        # Simulate server/database restart and verify both environments persisted
        reset_all_caches_for_tests(str(tmp_path))
        with open_tenant_session("college-a", "live") as db_a_live:
            assert db_a_live.query(Course).filter(Course.course_id == "LIVE-A1").first() is not None
        with open_tenant_session("college-a", "demo") as db_a_demo:
            assert db_a_demo.query(Course).count() == 6
        with open_tenant_session(MSSU_SLUG, "live") as mssu_live:
            assert mssu_live.query(Course).count() >= 1
    finally:
        reset_all_caches_for_tests()


def test_solver_job_scope_isolation():
    from fastapi import HTTPException

    job = SolverJob("job123", college_slug="college-a", env_mode="demo", mode="compact", label="Test")
    with _jobs_lock:
        _active_jobs["job123"] = job
    try:
        # Same college + same mode succeeds
        assert _get_scoped_job("job123", {"cid": "college-a", "mode": "demo"}) is job
        # Same college + DIFFERENT mode rejected
        with pytest.raises(HTTPException):
            _get_scoped_job("job123", {"cid": "college-a", "mode": "live"})
        # Different college + same mode rejected
        with pytest.raises(HTTPException):
            _get_scoped_job("job123", {"cid": "college-b", "mode": "demo"})
    finally:
        with _jobs_lock:
            _active_jobs.pop("job123", None)
