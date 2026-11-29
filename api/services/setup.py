"""Step 1 of a class: the course's outcomes (COs), the CO-PO map and the class list.

COs belong to the course, so every class of the course shares them. They stay editable until any
paper of any class of the course is locked, since locked papers are tagged with them.
"""

import re
from dataclasses import dataclass
from datetime import date

import psycopg
from fastapi import HTTPException

USN = re.compile(r"^[0-9A-Z]{6,12}$")
SPLIT = re.compile(r"\s*[,\t;]\s*")


@dataclass(frozen=True)
class CourseOutcome:
    co_number: int
    statement: str
    bloom_level: int
    map: dict[int, int]             # po_id -> strength 1-3


def editable(owner_conn, course_id: int) -> bool:
    """Read on an owner connection: other teachers' classes of the course count too."""
    return not owner_conn.execute("""
        SELECT EXISTS (SELECT 1 FROM assessment a JOIN course_offering o USING (offering_id)
                       WHERE o.course_id = %s AND a.locked) AS locked""", (course_id,)).fetchone()["locked"]


def view(conn, offering: dict, is_editable: bool) -> dict:
    cos = conn.execute("""
        SELECT co.co_id, co.co_number, co.statement, co.bloom_level,
               coalesce((SELECT json_object_agg(m.po_id, m.strength ORDER BY m.po_id)
                         FROM co_po_map m WHERE m.co_id = co.co_id), '{}') AS map
        FROM course_outcome co WHERE co.course_id = %s ORDER BY co.co_number""",
                       (offering["course_id"],)).fetchall()
    pos = conn.execute("SELECT po_id, code, type, statement FROM program_outcome WHERE program_id = %s "
                       "ORDER BY type, po_id", (offering["program_id"],)).fetchall()
    students = conn.execute("""
        SELECT s.usn, s.name FROM enrollment e JOIN student s USING (usn)
        WHERE e.offering_id = %s ORDER BY s.usn""", (offering["offering_id"],)).fetchall()
    return {"cos": cos, "pos": pos, "students": students, "editable": is_editable}


def check_outcomes(cos: list[CourseOutcome], po_ids: set[int]) -> None:
    numbers = [c.co_number for c in cos]
    if len(set(numbers)) != len(numbers):
        raise HTTPException(400, "Each CO number can appear only once.")
    for c in cos:
        unknown = sorted(set(c.map) - po_ids)
        if unknown:
            raise HTTPException(400, f"CO{c.co_number} is mapped to a PO that is not in your programme.")


def save_outcomes(conn, course_id: int, cos: list[CourseOutcome]) -> None:
    """Replace the course's COs and CO-PO map with `cos` (the full list)."""
    existing = {r["co_number"]: r["co_id"] for r in conn.execute(
        "SELECT co_number, co_id FROM course_outcome WHERE course_id = %s", (course_id,))}
    keep = {c.co_number for c in cos}
    gone = [co_id for n, co_id in existing.items() if n not in keep]
    if gone:
        used = conn.execute("SELECT 1 FROM question_co_map WHERE co_id = ANY(%s) LIMIT 1", (gone,)).fetchone()
        if used:
            raise HTTPException(409, "A CO you removed is tagged on saved questions; re-tag those questions first.")
        conn.execute("DELETE FROM course_outcome WHERE co_id = ANY(%s)", (gone,))
    for c in cos:
        co_id = conn.execute("""
            INSERT INTO course_outcome (course_id, co_number, statement, bloom_level) VALUES (%s, %s, %s, %s)
            ON CONFLICT (course_id, co_number) DO UPDATE
            SET statement = EXCLUDED.statement, bloom_level = EXCLUDED.bloom_level
            RETURNING co_id""", (course_id, c.co_number, c.statement.strip(), c.bloom_level)).fetchone()["co_id"]
        conn.execute("DELETE FROM co_po_map WHERE co_id = %s", (co_id,))
        for po_id, strength in sorted(c.map.items()):
            conn.execute("INSERT INTO co_po_map (co_id, po_id, strength) VALUES (%s, %s, %s)",
                         (co_id, po_id, strength))


def admission_year(usn: str) -> int:
    """1RV24IS001 -> 2024; anything else -> this year."""
    if len(usn) >= 5 and usn[3:5].isdigit():
        return 2000 + int(usn[3:5])
    return date.today().year


def parse_class_list(text: str) -> tuple[list[tuple[str, str]], list[dict]]:
    """Lines of `USN, Name` (comma, tab or semicolon, as pasted from a sheet) -> (students, errors).
    A first line that is a heading (USN, Name) is skipped."""
    students, errors, seen = [], [], set()
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        parts = SPLIT.split(line, maxsplit=1)
        usn = parts[0].strip().upper()
        name = parts[1].strip() if len(parts) > 1 else ""
        if line_no == 1 and usn == "USN":
            continue
        if not USN.match(usn):
            errors.append({"line": line_no, "message": f"'{parts[0]}' is not a USN (6-12 letters and digits)."})
        elif not name:
            errors.append({"line": line_no, "message": f"{usn} has no name; write it as USN, Name."})
        elif usn in seen:
            errors.append({"line": line_no, "message": f"{usn} appears more than once in the list."})
        else:
            seen.add(usn)
            students.append((usn, name))
    return students, errors


def _create_students(conn, students: list[tuple[str, str]]) -> None:
    """Create the students that do not exist yet. A teacher cannot see students who are only in
    other teachers' classes (row-level security), and INSERT ... ON CONFLICT would need to, so each
    new student is inserted in its own savepoint and one that already exists is simply kept."""
    mine = {r["usn"] for r in conn.execute("SELECT usn FROM student WHERE usn = ANY(%s)", ([u for u, _ in students],))}
    for usn, name in students:
        if usn in mine:
            continue
        try:
            with conn.transaction():
                conn.execute("INSERT INTO student (usn, name, admission_year) VALUES (%s, %s, %s)",
                             (usn, name, admission_year(usn)))
        except psycopg.errors.UniqueViolation:
            pass                                    # already a student of another class


def add_students(conn, offering_id: int, students: list[tuple[str, str]]) -> int:
    """Enrol the students (creating any new ones). Returns how many were added."""
    if not students:
        return 0
    usns = [u for u, _ in students]
    _create_students(conn, students)
    added = conn.execute("""
        INSERT INTO enrollment (offering_id, usn) SELECT %s, u FROM unnest(%s::text[]) u
        ON CONFLICT (offering_id, usn) DO NOTHING RETURNING usn""", (offering_id, usns)).fetchall()
    return len(added)


def remove_student(conn, offering_id: int, usn: str) -> None:
    enrolled = conn.execute("SELECT enrollment_id FROM enrollment WHERE offering_id = %s AND usn = %s",
                            (offering_id, usn)).fetchone()
    if not enrolled:
        raise HTTPException(404, f"{usn} is not in this class.")
    conn.execute("DELETE FROM early_warning WHERE offering_id = %s AND usn = %s", (offering_id, usn))
    conn.execute("DELETE FROM enrollment WHERE enrollment_id = %s", (enrolled["enrollment_id"],))
