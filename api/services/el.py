"""Experiential learning (EL): one mark per student out of the class's EL maximum, typed by the
teacher. EL counts only in the final total, never in CO attainment. It is locked like a paper:
enrollment_guard refuses EL changes while locked, offering_guard checks completeness on lock and
wants an unlock_log reason in the same transaction on unlock.
"""

from decimal import Decimal

from fastapi import HTTPException

from api.services import marks as mk


def view(conn, offering_id: int) -> dict:
    o = conn.execute("SELECT el_max, el_locked_at FROM course_offering WHERE offering_id = %s",
                     (offering_id,)).fetchone()
    rows = conn.execute("""
        SELECT s.usn, s.name, e.el_marks AS marks, e.el_absent AS absent
        FROM enrollment e JOIN student s USING (usn) WHERE e.offering_id = %s ORDER BY s.usn""",
                        (offering_id,)).fetchall()
    return {"el_max": o["el_max"], "locked": o["el_locked_at"] is not None, "locked_at": o["el_locked_at"],
            "rows": rows}


def _row(enrollment_id: int, marks, absent: bool, el_max: Decimal) -> tuple[tuple | None, str | None]:
    if absent:
        return (enrollment_id, None, True), None
    if marks is None or (isinstance(marks, str) and not marks.strip()):
        return (enrollment_id, None, False), None               # not entered (cleared)
    value, is_absent, problem = mk.parse(marks)
    if problem:
        return None, problem
    if is_absent:
        return (enrollment_id, None, True), None
    if not 0 <= value <= el_max:
        return None, f"{value.normalize():f} is outside 0 to {el_max.normalize():f}"
    return (enrollment_id, value, False), None


def save(conn, offering_id: int, el_max, rows: list[dict]) -> int:
    """Set the EL maximum (if given) and the EL marks of the given students."""
    if el_max is not None:
        conn.execute("UPDATE course_offering SET el_max = %s WHERE offering_id = %s AND el_max <> %s",
                     (el_max, offering_id, el_max))
    limit = conn.execute("SELECT el_max FROM course_offering WHERE offering_id = %s", (offering_id,)).fetchone()["el_max"]
    students = mk.students(conn, offering_id)
    out, problems = [], []
    for i, r in enumerate(rows, start=1):
        usn = r["usn"].strip().upper()
        if usn not in students:
            problems.append({"row": i, "usn": usn, "q_no": None, "message": f"{usn} is not in this class."})
            continue
        row, problem = _row(students[usn], r["marks"], r["absent"], limit)
        if problem:
            problems.append({"row": i, "usn": usn, "q_no": None, "message": problem})
        else:
            out.append(row)
    if problems:
        raise mk.MarkProblems(problems)
    if out:
        ids, values, absent = (list(c) for c in zip(*out))
        conn.execute("""
            UPDATE enrollment e SET el_marks = v.marks, el_absent = v.absent
            FROM unnest(%s::int[], %s::numeric[], %s::boolean[]) AS v(enrollment_id, marks, absent)
            WHERE e.enrollment_id = v.enrollment_id
              AND (e.el_marks, e.el_absent) IS DISTINCT FROM (v.marks, v.absent)""", (ids, values, absent))
    return len(out)


def lock(conn, offering_id: int) -> None:
    conn.execute("UPDATE course_offering SET el_locked_at = now() WHERE offering_id = %s AND el_locked_at IS NULL",
                 (offering_id,))


def unlock(conn, offering_id: int, reason: str, faculty_id: int) -> None:
    locked = conn.execute("SELECT el_locked_at FROM course_offering WHERE offering_id = %s",
                          (offering_id,)).fetchone()["el_locked_at"]
    if locked is None:
        raise HTTPException(409, "EL marks are not locked.")
    conn.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                 "VALUES (%s, NULL, 'EL', %s, %s)", (offering_id, reason, faculty_id))
    conn.execute("UPDATE course_offering SET el_locked_at = NULL WHERE offering_id = %s", (offering_id,))
