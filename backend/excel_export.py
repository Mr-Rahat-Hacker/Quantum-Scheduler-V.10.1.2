import colorsys
import io
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .data_utils import compute_active_days

# Header & Break colors preserved from original Quantum Scheduler
HEADER_FILL = PatternFill(start_color="E800A3", end_color="E800A3", fill_type="solid")  # Magenta
BREAK_FILL = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")   # Yellow
DEFAULT_LECTURE_FILL = PatternFill(start_color="94BFEB", end_color="94BFEB", fill_type="solid")
DEFAULT_LAB_FILL = PatternFill(start_color="D8E8F8", end_color="D8E8F8", fill_type="solid")

HEADER_FONT = Font(color="FFFFFF", bold=True)
TIME_FONT = Font(bold=True)
THIN_SIDE = Side(style="thin")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
CELL_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)

# 36 maximally spaced hues avoiding Break yellow (52..68) and Header magenta (310..332).
# Kept in exact parity with src/utils/subjectColors.ts so Preview and Excel always match.
SUBJECT_BASE_HUES: List[int] = [
    210, 142, 26, 268, 182, 348, 92, 236, 40, 162, 290, 12,
    196, 118, 338, 222, 172, 46, 254, 4, 130, 280, 202, 78,
    356, 244, 152, 33, 300, 189, 105, 216, 19, 261, 167, 343,
]


def _avoid_reserved_hue(raw_hue: float) -> float:
    h = raw_hue % 360.0
    if 52.0 <= h <= 68.0:
        h = 48.0 if h < 60.0 else 74.0
    if 310.0 <= h <= 332.0:
        h = 304.0 if h < 321.0 else 337.0
    return h


def _hsl_hex(hue_deg: float, sat: float, light: float) -> str:
    r, g, b = colorsys.hls_to_rgb((hue_deg % 360.0) / 360.0, light, sat)
    return f"{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"


def color_pair_for_index(index: int) -> Tuple[str, str, str]:
    """Return (lecture_hex, lab_hex, accent_hex) with lab strictly lighter in the same hue.

    Supports unlimited subjects via golden-angle expansion past the 36 base hues.
    """
    if index < len(SUBJECT_BASE_HUES):
        hue = float(SUBJECT_BASE_HUES[index])
        sat_boost = 0.0
    else:
        extra = index - len(SUBJECT_BASE_HUES)
        hue = _avoid_reserved_hue(17.0 + extra * 137.508)
        sat_boost = 0.08 if extra % 2 == 0 else -0.10

    lec_light = 0.72 if 38.0 <= hue <= 165.0 else 0.75
    lec_sat = min(0.82, max(0.46, 0.68 + sat_boost))
    lab_sat = min(0.80, max(0.44, 0.68 + sat_boost))
    acc_sat = min(0.75, max(0.45, 0.60 + sat_boost * 0.5))

    return (
        _hsl_hex(hue, lec_sat, lec_light),
        _hsl_hex(hue, lab_sat, 0.91),
        _hsl_hex(hue, acc_sat, 0.42),
    )


def _normalize_subject_key(subject_name: Any, subject_id: Any) -> str:
    clean_name = str(subject_name or "").strip().lower()
    if clean_name:
        return clean_name
    return str(subject_id or "").strip().lower() or "subject"


def build_subject_color_map(
    entities: Dict[str, List[Dict[str, Any]]],
    assignments: List[Dict[str, Any]],
) -> Dict[str, Tuple[str, str, str]]:
    """Map every unique subject key to a distinct (lecture_hex, lab_hex, accent_hex) triple."""
    sub_name_map = {
        (s["course_id"], s["subject_id"]): s.get("subject_name", "")
        for s in entities.get("subjects", [])
    }
    keys = {
        _normalize_subject_key(s.get("subject_name"), s.get("subject_id"))
        for s in entities.get("subjects", [])
    }
    for a in assignments:
        s_name = sub_name_map.get((a.get("course_id"), a.get("subject_id")), "")
        keys.add(_normalize_subject_key(s_name, a.get("subject_id")))

    sorted_keys = sorted(keys)
    return {key: color_pair_for_index(idx) for idx, key in enumerate(sorted_keys)}


def sanitize_sheet_name(name: str, used: set) -> str:
    invalid_chars = ["*", ":", "/", "\\", "?", "[", "]"]
    clean = str(name)
    for ch in invalid_chars:
        clean = clean.replace(ch, "")
    clean = clean.strip() or "Sheet"
    candidate = clean[:31]
    idx = 1
    while candidate in used:
        suffix = f"_{idx}"
        candidate = clean[: 31 - len(suffix)] + suffix
        idx += 1
    used.add(candidate)
    return candidate


def _safe_excel_text(value: Any) -> str:
    """Prefix values starting with spreadsheet formula triggers so Excel treats them as literal text."""
    text = str(value if value is not None else "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def build_row_timeline(settings: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Interleave teaching slots and named breaks in chronological order."""
    slots = settings.get("slots", [])
    breaks = settings.get("breaks", [])
    breaks_by_after: Dict[int, List[Dict[str, Any]]] = {}
    for br in breaks:
        try:
            after = int(br.get("after_slot", 0))
        except Exception:
            continue
        breaks_by_after.setdefault(after, []).append(br)

    rows: List[Dict[str, Any]] = []
    # Optional breaks before slot 1
    for br in breaks_by_after.get(0, []):
        rows.append({"kind": "break", "label": br.get("label") or f"{br.get('start','')} - {br.get('end','')}", "name": br.get("name", "Break")})

    for idx, sl in enumerate(slots):
        label = sl.get("label") or f"{sl.get('start','')} - {sl.get('end','')}"
        rows.append({"kind": "slot", "slot_index": idx, "label": label})
        for br in breaks_by_after.get(idx + 1, []):
            rows.append({"kind": "break", "label": br.get("label") or f"{br.get('start','')} - {br.get('end','')}", "name": br.get("name", "Break")})

    return rows


def _apply_formatting(
    ws,
    print_title: str = "",
    is_demo: bool = False,
    cell_styles: Optional[Dict[Tuple[int, int], Tuple[str, str, bool]]] = None,
) -> None:
    fill_cache: Dict[str, PatternFill] = {}
    lab_border_cache: Dict[str, Border] = {}

    def _fill_for(hex_rgb: str) -> PatternFill:
        if hex_rgb not in fill_cache:
            fill_cache[hex_rgb] = PatternFill(start_color=hex_rgb, end_color=hex_rgb, fill_type="solid")
        return fill_cache[hex_rgb]

    def _lab_border(accent_hex: str) -> Border:
        if accent_hex not in lab_border_cache:
            lab_border_cache[accent_hex] = Border(
                left=Side(style="medium", color=accent_hex),
                right=THIN_SIDE,
                top=THIN_SIDE,
                bottom=THIN_SIDE,
            )
        return lab_border_cache[accent_hex]

    # Header row
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = CELL_ALIGNMENT
        cell.border = CELL_BORDER

    # Body rows
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = CELL_BORDER
            cell.alignment = CELL_ALIGNMENT
            text = str(cell.value or "")
            if cell.column == 1:
                cell.font = TIME_FONT
            elif text and ("[Break]" in text or text in ("Tea Break", "Lunch Break") or "Break" in text and "[" not in text):
                cell.fill = BREAK_FILL
            elif cell_styles and (cell.row, cell.column) in cell_styles:
                bg_hex, accent_hex, is_lab = cell_styles[(cell.row, cell.column)]
                cell.fill = _fill_for(bg_hex)
                if is_lab:
                    cell.border = _lab_border(accent_hex)
            elif "[Lab]" in text:
                cell.fill = DEFAULT_LAB_FILL
            elif "[Lecture]" in text:
                cell.fill = DEFAULT_LECTURE_FILL

    # Auto-adjust column widths (compact & readable on single landscape page)
    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 22 if col_idx == 1 else 14
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                for line in str(val).split("\n"):
                    if len(line) > max_len:
                        max_len = len(line)
        cap = 34 if col_idx == 1 else 44
        ws.column_dimensions[col_letter].width = min(max_len + 4, cap)

    # Row heights matching legacy output (extra headroom only when A1 wraps multiple lines)
    a1_lines = len(str(ws["A1"].value or "").split("\n"))
    ws.row_dimensions[1].height = max(42, min(64, 20 + a1_lines * 14))
    for row_idx in range(2, ws.max_row + 1):
        ws.row_dimensions[row_idx].height = 44

    # Landscape single-page print setup + header with Batch/Entity Name
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    if print_title:
        safe_print_title = print_title.replace("&", "&&")
        ws.oddHeader.left.text = f"&B{safe_print_title}"
    if is_demo:
        ws.oddHeader.right.text = "&BDEMO"


def generate_excel_bytes(
    kind: str,
    entities: Dict[str, List[Dict[str, Any]]],
    settings: Dict[str, Any],
    assignments: List[Dict[str, Any]],
    is_demo: bool = False,
) -> bytes:
    """Build a color-formatted .xlsx workbook in memory for course, faculty, or lab view.

    Assigns every subject a distinct color family where its Lab uses a lighter matching
    tint and matching left accent border (matching the web Timetable Preview exactly).
    Always places the batch/course name (or faculty/lab label) in cell A1 and the print
    header of every sheet without altering Row 1/Row 2+ coordinates or header/break colors.
    """
    active_days, _ = compute_active_days(settings)
    timeline = build_row_timeline(settings)

    course_name_map = {c["course_id"]: c["course_name"] for c in entities.get("courses", [])}
    fac_name_map = {f["faculty_id"]: f["faculty_name"] for f in entities.get("faculty", [])}
    sub_name_map = {
        (s["course_id"], s["subject_id"]): s["subject_name"]
        for s in entities.get("subjects", [])
    }
    subject_colors = build_subject_color_map(entities, assignments)

    wb = Workbook()
    if is_demo:
        wb.properties.title = f"DEMO - {kind.title()} Timetable"
        wb.properties.subject = "Quantum Scheduler Demo Sample Data"
        wb.properties.keywords = "DEMO, sample, timetable"
    else:
        wb.properties.title = f"{kind.title()} Timetable"
        wb.properties.subject = "Quantum Scheduler Timetable"

    # Remove default blank sheet once we add real ones
    default_ws = wb.active
    used_names = set()

    if kind == "course":
        sheet_entities = [
            (c["course_id"], f"C_{c['course_name']}", c["course_name"], f"Batch: {c['course_name']}")
            for c in entities.get("courses", [])
        ]
    elif kind == "faculty":
        sheet_entities = [
            (
                f["faculty_id"],
                f"F_{f['faculty_name']}",
                f"{f['faculty_name']} ({f['faculty_id']})",
                f"Faculty: {f['faculty_name']} ({f['faculty_id']})",
            )
            for f in entities.get("faculty", [])
        ]
    elif kind == "lab":
        sheet_entities = [
            (l["lab_id"], f"Lab_{l['lab_id']}", f"Lab {l['lab_id']}", f"Lab: {l['lab_id']}")
            for l in entities.get("labs", [])
        ]
    else:
        raise ValueError(f"Unsupported export kind '{kind}'.")

    for entity_id, raw_sheet_name, entity_header, print_title in sheet_entities:
        ws = wb.create_sheet(title=sanitize_sheet_name(raw_sheet_name, used_names))
        corner_text = f"DEMO\n{entity_header}" if is_demo else entity_header
        ws.append([_safe_excel_text(corner_text)] + active_days)

        grid: Dict[tuple, str] = {}
        grid_styles: Dict[tuple, Tuple[str, str, bool]] = {}
        for a in assignments:
            match = (
                (kind == "course" and a["course_id"] == entity_id)
                or (kind == "faculty" and a["faculty_id"] == entity_id)
                or (kind == "lab" and "Lab" in a["session_type"] and a["location_id"] == entity_id)
            )
            if not match:
                continue

            sub_name = sub_name_map.get((a["course_id"], a["subject_id"]), a["subject_id"])
            fac_name = fac_name_map.get(a["faculty_id"], a["faculty_id"])
            course_name = course_name_map.get(a["course_id"], a["course_id"])
            is_lab = "Lab" in a["session_type"]
            type_tag = "Lab" if is_lab else "Lecture"

            sub_key = _normalize_subject_key(sub_name, a["subject_id"])
            lec_hex, lab_hex, acc_hex = subject_colors.get(sub_key, color_pair_for_index(0))
            bg_hex = lab_hex if is_lab else lec_hex

            if kind == "course":
                entry = _safe_excel_text(f"{sub_name}\n({fac_name})\n@{a['location_id']} [{type_tag}]")
            elif kind == "faculty":
                entry = _safe_excel_text(f"{sub_name}\n({course_name})\n@{a['location_id']} [{type_tag}]")
            else:
                entry = _safe_excel_text(f"{sub_name}\n({course_name})\n- {fac_name} - [Lab]")

            for offset in range(int(a.get("duration", 1))):
                coord = (a["slot_index"] + offset, a["day_index"])
                grid[coord] = entry
                grid_styles[coord] = (bg_hex, acc_hex, is_lab)

        cell_styles: Dict[Tuple[int, int], Tuple[str, str, bool]] = {}
        for row_offset, row_item in enumerate(timeline):
            excel_row = 2 + row_offset
            if row_item["kind"] == "break":
                break_label = _safe_excel_text(row_item["name"])
                ws.append([_safe_excel_text(row_item["label"])] + [break_label for _ in active_days])
            else:
                s_idx = row_item["slot_index"]
                ws.append([_safe_excel_text(row_item["label"])] + [grid.get((s_idx, d_idx), "") for d_idx in range(len(active_days))])
                for d_idx in range(len(active_days)):
                    style = grid_styles.get((s_idx, d_idx))
                    if style:
                        cell_styles[(excel_row, 2 + d_idx)] = style

        _apply_formatting(ws, print_title=print_title, is_demo=is_demo, cell_styles=cell_styles)

    if len(wb.worksheets) > 1 and default_ws in wb.worksheets:
        wb.remove(default_ws)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

