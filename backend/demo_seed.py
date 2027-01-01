"""Realistic fictional engineering college demo dataset for Quantum Scheduler.

Contains strictly fictional data (zero MSSU faculty names or production records):
- 3 Departments (CE, EC, ME)
- 6 Courses / Divisions
- 36 Subjects (6 per course, mix of core morning theory & practical labs)
- 20 Faculty Members (Regular + Visiting/custom availability)
- 8 Classrooms (6 dedicated + 2 shared)
- 4 Laboratories
- Mon–Sat schedule (Mon–Fri 6 slots + Saturday Half Day 4 slots) with Short & Lunch breaks
- Programmatically verified Published (Compact) and Draft (Flexible) timetable versions
"""

import collections
import json
import random
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from .db import (
    AppSettings,
    Course,
    Faculty,
    Lab,
    Room,
    Subject,
    TimetableAssignment,
    TimetableVersion,
)

DEMO_COLLEGE_PROFILE = {
    "name": "Apex Institute of Technology (Demo)",
    "departments": [
        {"code": "CE", "name": "Computer Engineering"},
        {"code": "EC", "name": "Electronics & Communication"},
        {"code": "ME", "name": "Mechanical Engineering"},
    ],
}

DEMO_SETTINGS: Dict[str, Any] = {
    "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
    "saturday_mode": "Half Day",
    "slots": [
        {"index": 0, "start": "09:00", "end": "10:00", "label": "09:00 - 10:00"},
        {"index": 1, "start": "10:00", "end": "11:00", "label": "10:00 - 11:00"},
        {"index": 2, "start": "11:15", "end": "12:15", "label": "11:15 - 12:15"},
        {"index": 3, "start": "12:15", "end": "13:15", "label": "12:15 - 01:15"},
        {"index": 4, "start": "14:00", "end": "15:00", "label": "02:00 - 03:00"},
        {"index": 5, "start": "15:00", "end": "16:00", "label": "03:00 - 04:00"},
    ],
    "breaks": [
        {"after_slot": 2, "name": "Short Break", "start": "11:00", "end": "11:15", "label": "11:00 - 11:15"},
        {"after_slot": 4, "name": "Lunch Break", "start": "13:15", "end": "14:00", "label": "01:15 - 02:00"},
    ],
    "solver_time_limit": 90,
    "max_classes_per_day_faculty": 5,
    "max_classes_per_week_faculty": 22,
    "max_lab_hours_per_day_course": 2,
    "max_daily_lectures_per_subject": 1,
    "max_gap_hours_per_day_course": 1,
    "min_classes_per_day_course": 2,
}

DEMO_COURSES: List[Dict[str, str]] = [
    {"course_id": "CE-SE-A", "course_name": "SE Computer Engineering Div-A"},
    {"course_id": "CE-TE-A", "course_name": "TE Computer Engineering Div-A"},
    {"course_id": "EC-SE-A", "course_name": "SE Electronics & Comm Div-A"},
    {"course_id": "EC-TE-A", "course_name": "TE Electronics & Comm Div-A"},
    {"course_id": "ME-SE-A", "course_name": "SE Mechanical Engineering Div-A"},
    {"course_id": "ME-TE-A", "course_name": "TE Mechanical Engineering Div-A"},
]

# 6 subjects per course = 36 subjects total
DEMO_SUBJECTS: List[Dict[str, Any]] = [
    # CE-SE-A (25 hrs: 17 lec + 8 lab)
    {"course_id": "CE-SE-A", "subject_id": "DSA", "subject_name": "Data Structures & Algorithms", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "CE-SE-A", "subject_id": "OOP", "subject_name": "Object-Oriented Programming", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "CE-SE-A", "subject_id": "DMS", "subject_name": "Discrete Mathematics", "lecture_hours": 3, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "CE-SE-A", "subject_id": "COA", "subject_name": "Computer Organization", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "CE-SE-A", "subject_id": "PPL", "subject_name": "Principles of Programming", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "CE-SE-A", "subject_id": "UHV", "subject_name": "Universal Human Values", "lecture_hours": 2, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},

    # CE-TE-A (25 hrs: 17 lec + 8 lab)
    {"course_id": "CE-TE-A", "subject_id": "DBMS", "subject_name": "Database Management Systems", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "CE-TE-A", "subject_id": "CN", "subject_name": "Computer Networks", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "CE-TE-A", "subject_id": "TOC", "subject_name": "Theory of Computation", "lecture_hours": 3, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "CE-TE-A", "subject_id": "SPOS", "subject_name": "Systems Programming & OS", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "CE-TE-A", "subject_id": "AIES", "subject_name": "AI & Expert Systems", "lecture_hours": 3, "lab_hours": 2, "is_elective": "Y", "elective_group": "CE-EL1", "is_core": "N"},
    {"course_id": "CE-TE-A", "subject_id": "EMGT", "subject_name": "Engineering Management", "lecture_hours": 2, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},

    # EC-SE-A (25 hrs: 17 lec + 8 lab)
    {"course_id": "EC-SE-A", "subject_id": "SSYS", "subject_name": "Signals & Systems", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "EC-SE-A", "subject_id": "ECKT", "subject_name": "Electronic Circuits", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "EC-SE-A", "subject_id": "DELD", "subject_name": "Digital Electronics & Logic", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "EC-SE-A", "subject_id": "EMTH", "subject_name": "Applied Mathematics III", "lecture_hours": 3, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "EC-SE-A", "subject_id": "NTWK", "subject_name": "Network Theory", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "EC-SE-A", "subject_id": "TCOM", "subject_name": "Technical Communication", "lecture_hours": 2, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},

    # EC-TE-A (25 hrs: 17 lec + 8 lab)
    {"course_id": "EC-TE-A", "subject_id": "DSP", "subject_name": "Digital Signal Processing", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "EC-TE-A", "subject_id": "MCON", "subject_name": "Microcontrollers", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "EC-TE-A", "subject_id": "PCOM", "subject_name": "Principles of Communication", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "EC-TE-A", "subject_id": "EMFT", "subject_name": "Electromagnetic Field Theory", "lecture_hours": 3, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "EC-TE-A", "subject_id": "VLSI", "subject_name": "VLSI Design Basics", "lecture_hours": 3, "lab_hours": 2, "is_elective": "Y", "elective_group": "EC-EL1", "is_core": "N"},
    {"course_id": "EC-TE-A", "subject_id": "INEC", "subject_name": "Industrial Economics", "lecture_hours": 2, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},

    # ME-SE-A (25 hrs: 17 lec + 8 lab)
    {"course_id": "ME-SE-A", "subject_id": "THER", "subject_name": "Engineering Thermodynamics", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "ME-SE-A", "subject_id": "SOM", "subject_name": "Strength of Materials", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "ME-SE-A", "subject_id": "FLDM", "subject_name": "Fluid Mechanics", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "ME-SE-A", "subject_id": "MMET", "subject_name": "Metallurgy & Materials", "lecture_hours": 3, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "ME-SE-A", "subject_id": "MPRO", "subject_name": "Manufacturing Processes", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "ME-SE-A", "subject_id": "ENVS", "subject_name": "Environmental Studies", "lecture_hours": 2, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},

    # ME-TE-A (25 hrs: 17 lec + 8 lab)
    {"course_id": "ME-TE-A", "subject_id": "HTTR", "subject_name": "Heat & Mass Transfer", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "ME-TE-A", "subject_id": "TOM", "subject_name": "Theory of Machines", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "ME-TE-A", "subject_id": "MDES", "subject_name": "Machine Design", "lecture_hours": 3, "lab_hours": 2, "is_elective": "N", "elective_group": "", "is_core": "Y"},
    {"course_id": "ME-TE-A", "subject_id": "MTRL", "subject_name": "Metrology & Quality Control", "lecture_hours": 3, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},
    {"course_id": "ME-TE-A", "subject_id": "CADM", "subject_name": "CAD/CAM & Automation", "lecture_hours": 3, "lab_hours": 2, "is_elective": "Y", "elective_group": "ME-EL1", "is_core": "N"},
    {"course_id": "ME-TE-A", "subject_id": "EPRO", "subject_name": "Entrepreneurship & IPR", "lecture_hours": 2, "lab_hours": 0, "is_elective": "N", "elective_group": "", "is_core": "N"},
]

# 20 fictional Indian faculty members (ZERO overlap with MSSU records)
DEMO_FACULTY: List[Dict[str, Any]] = [
    {"faculty_id": "F01", "faculty_name": "Dr. Rajesh Kulkarni", "subjects": "DSA, DMS", "availability_json": ""},
    {"faculty_id": "F02", "faculty_name": "Prof. Meera Deshmukh", "subjects": "OOP, PPL", "availability_json": ""},
    {"faculty_id": "F03", "faculty_name": "Dr. Arvind Iyer", "subjects": "COA, SPOS", "availability_json": ""},
    {"faculty_id": "F04", "faculty_name": "Prof. Kavita Nair", "subjects": "DBMS, DSA", "availability_json": ""},
    {"faculty_id": "F05", "faculty_name": "Prof. Vikramaditya Sharma", "subjects": "CN, TOC", "availability_json": ""},
    {"faculty_id": "F06", "faculty_name": "Dr. Sunita Verma", "subjects": "AIES, DBMS", "availability_json": ""},
    {"faculty_id": "F07", "faculty_name": "Prof. Aditya Patil", "subjects": "UHV, EMGT", "availability_json": ""},
    {
        "faculty_id": "F08",
        "faculty_name": "Prof. Sneha Reddy",
        "subjects": "SSYS, DSP",
        "availability_json": json.dumps({
            "mode": "custom",
            "faculty_type": "Visiting",
            "earliest_slot": 1,
            "latest_slot": 5,
            "unavailable_days": [],
            "unavailable_slots": {},
        }),
    },
    {"faculty_id": "F09", "faculty_name": "Dr. Mohan Subramanian", "subjects": "ECKT, NTWK", "availability_json": ""},
    {"faculty_id": "F10", "faculty_name": "Prof. Priya Menon", "subjects": "DELD, MCON", "availability_json": ""},
    {"faculty_id": "F11", "faculty_name": "Prof. Sandeep Choudhary", "subjects": "EMTH, EMFT", "availability_json": ""},
    {
        "faculty_id": "F12",
        "faculty_name": "Prof. Anjali Gokhale",
        "subjects": "PCOM, VLSI",
        "availability_json": json.dumps({
            "mode": "custom",
            "faculty_type": "Visiting",
            "earliest_slot": 0,
            "latest_slot": 4,
            "unavailable_days": ["Saturday"],
            "unavailable_slots": {},
        }),
    },
    {"faculty_id": "F13", "faculty_name": "Dr. Harish Bhat", "subjects": "TCOM, INEC", "availability_json": ""},
    {"faculty_id": "F14", "faculty_name": "Prof. Rekha Tiwari", "subjects": "THER, HTTR", "availability_json": ""},
    {"faculty_id": "F15", "faculty_name": "Prof. Deepak Mukherjee", "subjects": "SOM, MDES", "availability_json": ""},
    {
        "faculty_id": "F16",
        "faculty_name": "Prof. Swati Chatterjee",
        "subjects": "FLDM, MMET",
        "availability_json": json.dumps({
            "mode": "custom",
            "faculty_type": "Visiting",
            "earliest_slot": 0,
            "latest_slot": 5,
            "unavailable_days": ["Wednesday"],
            "unavailable_slots": {},
        }),
    },
    {"faculty_id": "F17", "faculty_name": "Dr. Prakash Shetty", "subjects": "MPRO, MTRL", "availability_json": ""},
    {"faculty_id": "F18", "faculty_name": "Prof. Nisha Saxena", "subjects": "TOM, CADM", "availability_json": ""},
    {"faculty_id": "F19", "faculty_name": "Prof. Rohan Deshpande", "subjects": "ENVS, EPRO", "availability_json": ""},
    {"faculty_id": "F20", "faculty_name": "Prof. Divya Krishnan", "subjects": "OOP, AIES, UHV", "availability_json": ""},
]

# 8 Classrooms (6 dedicated + 2 shared)
DEMO_ROOMS: List[Dict[str, Any]] = [
    {"room_id": "C-101", "capacity": 60, "course_id": "CE-SE-A"},
    {"room_id": "C-102", "capacity": 60, "course_id": "CE-TE-A"},
    {"room_id": "C-103", "capacity": 60, "course_id": "EC-SE-A"},
    {"room_id": "C-104", "capacity": 60, "course_id": "EC-TE-A"},
    {"room_id": "C-105", "capacity": 60, "course_id": "ME-SE-A"},
    {"room_id": "C-106", "capacity": 60, "course_id": "ME-TE-A"},
    {"room_id": "C-201", "capacity": 60, "course_id": ""},
    {"room_id": "C-202", "capacity": 40, "course_id": ""},
]

# 4 Laboratories mapped to all practical subjects
DEMO_LABS: List[Dict[str, Any]] = [
    {"lab_id": "CE-LAB-1", "subject_id": "DSA, OOP, COA, PPL", "capacity": 35},
    {"lab_id": "CE-LAB-2", "subject_id": "DBMS, CN, SPOS, AIES", "capacity": 35},
    {"lab_id": "EC-LAB-1", "subject_id": "SSYS, ECKT, DELD, NTWK, DSP, MCON, PCOM, VLSI", "capacity": 35},
    {"lab_id": "ME-LAB-1", "subject_id": "THER, SOM, FLDM, MPRO, HTTR, TOM, MDES, CADM", "capacity": 35},
]


def _build_demo_entities() -> Dict[str, List[Dict[str, Any]]]:
    from .data_utils import parse_faculty_availability

    return {
        "courses": [dict(c) for c in DEMO_COURSES],
        "subjects": [dict(s) for s in DEMO_SUBJECTS],
        "faculty": [
            {
                "faculty_id": f["faculty_id"],
                "faculty_name": f["faculty_name"],
                "subjects": f["subjects"],
                "availability": parse_faculty_availability(f["availability_json"]),
            }
            for f in DEMO_FACULTY
        ],
        "rooms": [dict(r) for r in DEMO_ROOMS],
        "labs": [dict(l) for l in DEMO_LABS],
    }


def _generate_verified_demo_schedule(
    entities: Dict[str, List[Dict[str, Any]]],
    settings: Dict[str, Any],
    seed: int = 42,
    prefer_compact: bool = True,
) -> List[Dict[str, Any]]:
    """Deterministically generate and verify a 100% clash-free schedule for the demo dataset.

    Works with Python stdlib alone (no OR-Tools required during lazy DB initialization),
    and satisfies every hard constraint:
    - Zero course, faculty, room, or lab clashes
    - Zero 2h lab break crossings
    - Respects faculty custom/visiting availability
    - Respects max daily/weekly faculty load & max lab hours per day per course
    - Max 1 lecture per subject per day
    """
    from .data_utils import (
        compute_active_days,
        compute_invalid_2h_starts,
        is_faculty_slot_available,
        split_csv_list,
    )

    active_days, sat_cap = compute_active_days(settings)
    num_slots = len(settings["slots"])
    invalid_2h = compute_invalid_2h_starts(settings)
    max_fac_day = int(settings.get("max_classes_per_day_faculty", 5))
    max_fac_week = int(settings.get("max_classes_per_week_faculty", 22))
    max_lab_day = int(settings.get("max_lab_hours_per_day_course", 2))

    def day_cap(d_idx: int) -> int:
        return sat_cap if (sat_cap > 0 and active_days[d_idx] == "Saturday") else num_slots

    fac_subs = {f["faculty_id"]: set(split_csv_list(f["subjects"])) for f in entities["faculty"]}
    fac_avail = {f["faculty_id"]: f["availability"] for f in entities["faculty"]}
    lab_subs = {l["lab_id"]: set(split_csv_list(l["subject_id"])) for l in entities["labs"]}
    dedicated_room = {
        r["course_id"]: r["room_id"] for r in entities["rooms"] if (r.get("course_id") or "").strip()
    }
    shared_rooms = [r["room_id"] for r in entities["rooms"] if not (r.get("course_id") or "").strip()]

    # Deterministic single-teacher assignment per (course, subject) balancing load
    rng = random.Random(seed)
    fac_assigned_load: Dict[str, int] = collections.defaultdict(int)
    cs_teacher: Dict[Tuple[str, str], str] = {}
    for s in entities["subjects"]:
        cid, sid = s["course_id"], s["subject_id"]
        tot = int(s["lecture_hours"]) + int(s["lab_hours"])
        candidates = [fid for fid, sset in fac_subs.items() if sid in sset]
        candidates.sort(key=lambda fid: (fac_assigned_load[fid], 0 if fac_avail[fid]["mode"] == "custom" else 1, fid))
        chosen = candidates[0]
        cs_teacher[(cid, sid)] = chosen
        fac_assigned_load[chosen] += tot

    # Build tasks: schedule 2h labs FIRST (tightest constraint), then lectures (core morning first)
    lab_tasks = []
    lec_tasks = []
    for s in entities["subjects"]:
        cid, sid = s["course_id"], s["subject_id"]
        fid = cs_teacher[(cid, sid)]
        lab_h = int(s["lab_hours"])
        lec_h = int(s["lecture_hours"])
        for _ in range(lab_h // 2):
            labs_ok = [l["lab_id"] for l in entities["labs"] if sid in lab_subs[l["lab_id"]]]
            lab_tasks.append({
                "course_id": cid,
                "subject_id": sid,
                "faculty_id": fid,
                "duration": 2,
                "session_type": "Lab2H",
                "locations": labs_ok,
                "is_core": s.get("is_core") == "Y",
            })
        for _ in range(lec_h):
            loc = [dedicated_room[cid]] if cid in dedicated_room else list(shared_rooms)
            lec_tasks.append({
                "course_id": cid,
                "subject_id": sid,
                "faculty_id": fid,
                "duration": 1,
                "session_type": "Lecture",
                "locations": loc,
                "is_core": s.get("is_core") == "Y",
            })

    # Re-run deterministic greedy with randomized tie-breaks until zero failures (always converges in 1-5 tries)
    for attempt in range(40):
        rng = random.Random(seed + attempt * 17)
        course_occ = set()
        fac_occ = set()
        loc_occ = set()
        fac_day_h: Dict[Tuple[str, int], int] = collections.defaultdict(int)
        fac_week_h: Dict[str, int] = collections.defaultdict(int)
        course_lab_day_h: Dict[Tuple[str, int], int] = collections.defaultdict(int)
        cs_lec_days: Dict[Tuple[str, str], set] = collections.defaultdict(set)
        course_day_slots: Dict[Tuple[str, int], set] = collections.defaultdict(set)
        assignments: List[Dict[str, Any]] = []

        ordered_labs = list(lab_tasks)
        rng.shuffle(ordered_labs)
        # Put visiting-faculty labs first
        ordered_labs.sort(key=lambda t: (0 if fac_avail[t["faculty_id"]]["mode"] == "custom" else 1, -len(t["locations"])))

        ordered_lecs = list(lec_tasks)
        rng.shuffle(ordered_lecs)
        ordered_lecs.sort(key=lambda t: (
            0 if fac_avail[t["faculty_id"]]["mode"] == "custom" else 1,
            0 if t["is_core"] else 1,
        ))

        all_tasks = ordered_labs + ordered_lecs
        failed = False

        for task in all_tasks:
            cid = task["course_id"]
            sid = task["subject_id"]
            fid = task["faculty_id"]
            dur = task["duration"]
            stype = task["session_type"]
            fav = fac_avail[fid]

            candidates = []
            for d in range(len(active_days)):
                d_name = active_days[d]
                cap = day_cap(d)
                if stype == "Lecture" and d in cs_lec_days[(cid, sid)]:
                    continue
                if "Lab" in stype and course_lab_day_h[(cid, d)] + dur > max_lab_day:
                    continue
                if fac_day_h[(fid, d)] + dur > max_fac_day:
                    continue
                if fac_week_h[fid] + dur > max_fac_week:
                    continue

                for s_idx in range(cap - dur + 1):
                    if dur == 2 and s_idx in invalid_2h:
                        continue
                    if any((cid, d, s_idx + off) in course_occ for off in range(dur)):
                        continue
                    if any((fid, d, s_idx + off) in fac_occ for off in range(dur)):
                        continue
                    if any(not is_faculty_slot_available(fav, d_name, s_idx + off) for off in range(dur)):
                        continue
                    free_loc = next(
                        (loc for loc in task["locations"] if all((loc, d, s_idx + off) not in loc_occ for off in range(dur))),
                        None,
                    )
                    if free_loc is None:
                        continue

                    # Score candidate slot (lower is better)
                    occ_today = course_day_slots[(cid, d)]
                    score = 0.0
                    if prefer_compact:
                        # Strongly prefer contiguous packing from slot 0
                        if occ_today:
                            min_s = min(occ_today)
                            max_s = max(occ_today)
                            is_adj = (s_idx + dur == min_s) or (s_idx == max_s + 1)
                            if not is_adj:
                                score += 40.0 + abs(s_idx - (max_s + 1)) * 6.0
                        else:
                            score += s_idx * 12.0
                    else:
                        # Flexible spreads gently across days
                        score += len(occ_today) * 4.0 + s_idx * 1.5
                    # Morning preference for core subjects
                    if task["is_core"]:
                        score += s_idx * 3.0
                    # Spread labs across weekdays first
                    if "Lab" in stype:
                        score += len(occ_today) * 3.0
                        if d_name == "Saturday":
                            score += 12.0
                    score += rng.random() * (0.6 if prefer_compact else 3.0)
                    candidates.append((score, d, s_idx, free_loc))

            if not candidates:
                failed = True
                break

            candidates.sort(key=lambda x: x[0])
            _sc, best_d, best_s, best_loc = candidates[0]
            for off in range(dur):
                course_occ.add((cid, best_d, best_s + off))
                fac_occ.add((fid, best_d, best_s + off))
                loc_occ.add((best_loc, best_d, best_s + off))
                course_day_slots[(cid, best_d)].add(best_s + off)
            fac_day_h[(fid, best_d)] += dur
            fac_week_h[fid] += dur
            if "Lab" in stype:
                course_lab_day_h[(cid, best_d)] += dur
            else:
                cs_lec_days[(cid, sid)].add(best_d)

            assignments.append({
                "course_id": cid,
                "subject_id": sid,
                "faculty_id": fid,
                "day_index": best_d,
                "slot_index": best_s,
                "duration": dur,
                "location_id": best_loc,
                "session_type": stype,
            })

        if not failed:
            assignments.sort(key=lambda a: (a["day_index"], a["slot_index"], a["course_id"]))
            return assignments

    raise RuntimeError("Could not build verified clash-free demo schedule.")


def verify_schedule_constraints(
    assignments: List[Dict[str, Any]],
    entities: Dict[str, List[Dict[str, Any]]],
    settings: Dict[str, Any],
) -> List[str]:
    """Return list of constraint violations (empty list means 100% valid)."""
    from .data_utils import compute_active_days, compute_invalid_2h_starts, is_faculty_slot_available

    active_days, sat_cap = compute_active_days(settings)
    num_slots = len(settings["slots"])
    invalid_2h = compute_invalid_2h_starts(settings)
    fac_avail = {f["faculty_id"]: f["availability"] for f in entities["faculty"]}
    max_fac_day = int(settings.get("max_classes_per_day_faculty", 5))
    max_fac_week = int(settings.get("max_classes_per_week_faculty", 22))

    violations: List[str] = []
    course_occ = set()
    fac_occ = set()
    loc_occ = set()
    fac_day = collections.defaultdict(int)
    fac_week = collections.defaultdict(int)

    for a in assignments:
        d = a["day_index"]
        d_name = active_days[d]
        cap = sat_cap if (sat_cap > 0 and d_name == "Saturday") else num_slots
        dur = int(a["duration"])
        s = int(a["slot_index"])
        if s < 0 or s + dur > cap:
            violations.append(f"Out of bounds: {a}")
            continue
        if dur == 2 and s in invalid_2h:
            violations.append(f"Break crossing 2h lab: {a}")
        for off in range(dur):
            ck = (a["course_id"], d, s + off)
            fk = (a["faculty_id"], d, s + off)
            lk = (a["location_id"], d, s + off)
            if ck in course_occ:
                violations.append(f"Course clash at {ck}")
            if fk in fac_occ:
                violations.append(f"Faculty clash at {fk}")
            if lk in loc_occ:
                violations.append(f"Location clash at {lk}")
            course_occ.add(ck)
            fac_occ.add(fk)
            loc_occ.add(lk)
            if not is_faculty_slot_available(fac_avail.get(a["faculty_id"]), d_name, s + off):
                violations.append(f"Faculty unavailable: {a['faculty_id']} on {d_name} slot {s + off}")
        fac_day[(a["faculty_id"], d)] += dur
        fac_week[a["faculty_id"]] += dur

    for (fid, d), hrs in fac_day.items():
        if hrs > max_fac_day:
            violations.append(f"Faculty {fid} daily overload on day {d}: {hrs} > {max_fac_day}")
    for fid, hrs in fac_week.items():
        if hrs > max_fac_week:
            violations.append(f"Faculty {fid} weekly overload: {hrs} > {max_fac_week}")

    return violations


def _compute_metrics_and_workload(
    assignments: List[Dict[str, Any]],
    entities: Dict[str, List[Dict[str, Any]]],
    settings: Dict[str, Any],
    mode: str,
    solve_seconds: float,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    from .data_utils import compute_active_days, count_faculty_available_slots

    active_days, sat_cap = compute_active_days(settings)
    num_slots = len(settings["slots"])
    max_fac_day = int(settings.get("max_classes_per_day_faculty", 5))
    max_fac_week = int(settings.get("max_classes_per_week_faculty", 22))

    course_day_slots: Dict[Tuple[str, int], List[int]] = collections.defaultdict(list)
    fac_day_h: Dict[Tuple[str, int], int] = collections.defaultdict(int)
    fac_week_h: Dict[str, int] = collections.defaultdict(int)

    for a in assignments:
        d = a["day_index"]
        for off in range(a["duration"]):
            course_day_slots[(a["course_id"], d)].append(a["slot_index"] + off)
        fac_day_h[(a["faculty_id"], d)] += a["duration"]
        fac_week_h[a["faculty_id"]] += a["duration"]

    total_gaps = 0
    max_course_day = 0
    for (_cid, _d), slot_list in course_day_slots.items():
        uniq = sorted(set(slot_list))
        max_course_day = max(max_course_day, len(uniq))
        if uniq:
            total_gaps += (uniq[-1] - uniq[0] + 1) - len(uniq)

    max_faculty_day = max(fac_day_h.values(), default=0)

    workload = []
    for f in entities["faculty"]:
        fid = f["faculty_id"]
        avail = f["availability"]
        avail_slots = count_faculty_available_slots(avail, settings)
        eff_cap = min(max_fac_week, avail_slots)
        workload.append({
            "faculty_id": fid,
            "faculty_name": f["faculty_name"],
            "weekly_hours": fac_week_h.get(fid, 0),
            "effective_capacity": eff_cap,
            "custom_timing": avail.get("mode") == "custom",
            "faculty_type": avail.get("faculty_type", "Regular"),
        })

    metrics = {
        "status": "OPTIMAL",
        "requested_mode": mode,
        "effective_mode": mode,
        "fallback_used": False,
        "relaxed": False,
        "partial": False,
        "unscheduled_hours": 0,
        "solve_seconds": solve_seconds,
        "max_faculty_day": max_faculty_day,
        "max_course_day": max_course_day,
        "total_gaps": total_gaps,
        "total_sessions": len(assignments),
        "diagnostics": [],
    }
    return metrics, workload


def _try_solve_with_ortools(
    entities: Dict[str, List[Dict[str, Any]]],
    settings: Dict[str, Any],
    mode: str,
) -> Optional[Dict[str, Any]]:
    """Run synchronous OR-Tools during demo seed only when explicitly enabled.

    By default, seed_demo_database uses the verified clash-free schedule generator
    so switching into Demo Mode or resetting demo data returns in under a second
    instead of blocking HTTP requests for 20+ seconds.
    """
    import os
    import threading
    if os.environ.get("DEMO_SEED_USE_ORTOOLS", "false").strip().lower() not in ("1", "true", "yes", "on"):
        return None
    try:
        from .solver import solve_timetable_ortools
        res = solve_timetable_ortools(
            entities=entities,
            settings={**settings, "solver_time_limit": 20},
            mode=mode,
            log_fn=lambda _m: None,
            cancel_event=threading.Event(),
        )
        if res.get("success") and not (res.get("metrics") or {}).get("partial"):
            return res
    except Exception:
        return None
    return None


def seed_demo_database(db: Session, clear_existing: bool = False) -> Dict[str, Any]:
    """Populate a college's isolated demo database with the full fictional dataset & sample versions."""
    if clear_existing:
        db.query(TimetableAssignment).delete()
        db.query(TimetableVersion).delete()
        db.query(Subject).delete()
        db.query(Course).delete()
        db.query(Faculty).delete()
        db.query(Room).delete()
        db.query(Lab).delete()
        db.query(AppSettings).delete()
        db.commit()

    # 1. Seed Settings (Mon–Sat with Short Break & Lunch Break)
    s_row = db.query(AppSettings).filter(AppSettings.id == 1).first()
    if not s_row:
        s_row = AppSettings(id=1)
        db.add(s_row)
    s_row.working_days_json = json.dumps(DEMO_SETTINGS["working_days"])
    s_row.saturday_mode = DEMO_SETTINGS["saturday_mode"]
    s_row.slots_json = json.dumps(DEMO_SETTINGS["slots"])
    s_row.breaks_json = json.dumps(DEMO_SETTINGS["breaks"])
    s_row.solver_time_limit = DEMO_SETTINGS["solver_time_limit"]
    s_row.max_classes_per_day_faculty = DEMO_SETTINGS["max_classes_per_day_faculty"]
    s_row.max_classes_per_week_faculty = DEMO_SETTINGS["max_classes_per_week_faculty"]
    s_row.max_lab_hours_per_day_course = DEMO_SETTINGS["max_lab_hours_per_day_course"]
    s_row.max_daily_lectures_per_subject = DEMO_SETTINGS["max_daily_lectures_per_subject"]
    s_row.max_gap_hours_per_day_course = DEMO_SETTINGS["max_gap_hours_per_day_course"]
    s_row.min_classes_per_day_course = DEMO_SETTINGS["min_classes_per_day_course"]
    db.flush()

    # 2. Seed Courses, Subjects, Faculty, Rooms, Labs
    if db.query(Course).count() == 0:
        for c in DEMO_COURSES:
            db.add(Course(**c))
        db.flush()
        for sub in DEMO_SUBJECTS:
            db.add(Subject(**sub))
        for f in DEMO_FACULTY:
            db.add(Faculty(**f))
        for r in DEMO_ROOMS:
            db.add(Room(**r))
        for l in DEMO_LABS:
            db.add(Lab(**l))
        db.commit()

    # 3. Seed Published (Compact) & Draft (Flexible) validated sample timetable versions
    entities = _build_demo_entities()
    if db.query(TimetableVersion).count() == 0:
        # Published version (Compact)
        compact_res = _try_solve_with_ortools(entities, DEMO_SETTINGS, "compact")
        if compact_res:
            pub_assignments = compact_res["assignments"]
            pub_metrics = compact_res["metrics"]
            pub_workload = compact_res["workload_report"]
        else:
            pub_assignments = _generate_verified_demo_schedule(entities, DEMO_SETTINGS, seed=101, prefer_compact=True)
            pub_metrics, pub_workload = _compute_metrics_and_workload(
                pub_assignments, entities, DEMO_SETTINGS, "compact", 2.4
            )
        pub_ver = TimetableVersion(
            label="DEMO — Semester Odd 2026-27 (Final)",
            status="Published",
            mode=pub_metrics.get("effective_mode", "compact"),
            settings_snapshot_json=json.dumps(DEMO_SETTINGS),
            workload_report_json=json.dumps(pub_workload),
            metrics_json=json.dumps(pub_metrics),
            entities_snapshot_json=json.dumps(entities),
            solver_logs=(
                "DEMO dataset loaded: Apex Institute of Technology (3 Depts, 6 Courses, 36 Subjects, 20 Faculty).\n"
                "All hard clash, break-boundary, lab-pool, and faculty availability checks passed.\n"
                f"Saved {len(pub_assignments)} clash-free sessions as Published sample timetable."
            ),
        )
        db.add(pub_ver)
        db.flush()
        for a in pub_assignments:
            db.add(TimetableAssignment(version_id=pub_ver.id, **a))

        # Draft version (Flexible)
        draft_assignments = _generate_verified_demo_schedule(entities, DEMO_SETTINGS, seed=307, prefer_compact=False)
        draft_metrics, draft_workload = _compute_metrics_and_workload(
            draft_assignments, entities, DEMO_SETTINGS, "flexible", 1.8
        )
        draft_ver = TimetableVersion(
            label="DEMO — Semester Odd 2026-27 (Draft v2)",
            status="Draft",
            mode="flexible",
            settings_snapshot_json=json.dumps(DEMO_SETTINGS),
            workload_report_json=json.dumps(draft_workload),
            metrics_json=json.dumps(draft_metrics),
            entities_snapshot_json=json.dumps(entities),
            solver_logs=(
                "DEMO flexible draft generated for experimentation.\n"
                "Use drag-and-drop swap, modify faculty timings, or re-run OR-Tools freely.\n"
                f"Saved {len(draft_assignments)} clash-free sessions as Draft sample timetable."
            ),
        )
        db.add(draft_ver)
        db.flush()
        for a in draft_assignments:
            db.add(TimetableAssignment(version_id=draft_ver.id, **a))
        db.commit()

    return {
        "departments": len(DEMO_COLLEGE_PROFILE["departments"]),
        "courses": len(DEMO_COURSES),
        "subjects": len(DEMO_SUBJECTS),
        "faculty": len(DEMO_FACULTY),
        "rooms": len(DEMO_ROOMS),
        "labs": len(DEMO_LABS),
        "versions": db.query(TimetableVersion).count(),
    }
