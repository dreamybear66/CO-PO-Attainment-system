"""A faculty member's classes (course offerings) and how far each one has got.

Steps, in the order a teacher works through them:
  setup    done when the course has COs, every CO maps to a PO and the class has students
  cie1-3   locked / saved (papers saved, not all locked) / todo (no paper yet)
  see      as a CIE
  el       locked / saved (some EL marks entered) / todo
  results  done (official results exist) / stale (none, although every paper and EL is locked) / todo
next_step is the first step that is not finished (None once all are).
"""

from fastapi import HTTPException

SITTINGS = ("cie1", "cie2", "cie3", "see")
STEPS = ("setup", *SITTINGS, "el", "results")
FINISHED = {"done", "locked"}

SUMMARY_SQL = """
SELECT o.offering_id, c.course_id, c.code, c.title, o.academic_year, o.term, o.section,
       c.credits, c.semester, o.el_max, o.el_locked_at, f.name AS faculty,
       (SELECT count(*) FROM enrollment e WHERE e.offering_id = o.offering_id)::int AS students,
       EXISTS (SELECT 1 FROM course_outcome co WHERE co.course_id = c.course_id)
         AND NOT EXISTS (SELECT 1 FROM course_outcome co WHERE co.course_id = c.course_id
                           AND NOT EXISTS (SELECT 1 FROM co_po_map m WHERE m.co_id = co.co_id)) AS mapped,
       EXISTS (SELECT 1 FROM enrollment e WHERE e.offering_id = o.offering_id
                 AND (e.el_marks IS NOT NULL OR e.el_absent)) AS el_entered,
       coalesce((SELECT json_agg(json_build_object(
                     'sitting', CASE WHEN a.type = 'SEE' THEN 'see' ELSE 'cie' || a.cie_no END,
                     'locked', a.locked))
                 FROM assessment a WHERE a.offering_id = o.offering_id), '[]') AS papers,
       (SELECT max(ca.computed_at) FROM co_attainment ca WHERE ca.offering_id = o.offering_id) AS last_computed_at,
       (SELECT count(*) FROM co_attainment ca JOIN attainment_config cfg USING (config_id)
         WHERE ca.offering_id = o.offering_id AND ca.level < cfg.co_target_level)::int AS below_target
FROM course_offering o
JOIN course c  ON c.course_id = o.course_id
JOIN faculty f ON f.faculty_id = o.faculty_id
"""
ORDER = " ORDER BY fn_term_start(o.academic_year, o.term) DESC, c.code, o.section"
LIST_FIELDS = ("offering_id", "course_id", "code", "title", "academic_year", "term", "section", "students",
               "steps", "below_target", "next_step")
DETAIL_FIELDS = ("faculty", "credits", "semester", "el_max", "el_locked_at", "last_computed_at")


def sitting_status(papers: list[dict], sitting: str) -> str:
    mine = [p for p in papers if p["sitting"] == sitting]
    if not mine:
        return "todo"
    return "locked" if all(p["locked"] for p in mine) else "saved"


def steps(row: dict) -> dict:
    out = {"setup": "done" if row["mapped"] and row["students"] > 0 else "todo"}
    for s in SITTINGS:
        out[s] = sitting_status(row["papers"], s)
    out["el"] = "locked" if row["el_locked_at"] else "saved" if row["el_entered"] else "todo"
    all_locked = bool(row["papers"]) and all(p["locked"] for p in row["papers"]) and row["el_locked_at"]
    out["results"] = "done" if row["last_computed_at"] else "stale" if all_locked else "todo"
    return out


def shape(row: dict, detail: bool = False) -> dict:
    st = steps(row)
    row = {**row, "steps": st, "next_step": next((s for s in STEPS if st[s] not in FINISHED), None)}
    return {k: row[k] for k in LIST_FIELDS + (DETAIL_FIELDS if detail else ())}


def list_mine(conn, academic_year: str | None = None, term: str | None = None) -> list[dict]:
    """The caller's classes (row-level security keeps it to their own), newest term first."""
    rows = conn.execute(SUMMARY_SQL + " WHERE (%(y)s::text IS NULL OR o.academic_year = %(y)s)"
                        " AND (%(t)s::text IS NULL OR o.term = %(t)s)" + ORDER,
                        {"y": academic_year, "t": term}).fetchall()
    return [shape(r) for r in rows]


def one(conn, offering_id: int, detail: bool = False) -> dict:
    row = conn.execute(SUMMARY_SQL + " WHERE o.offering_id = %s", (offering_id,)).fetchone()
    if not row:
        raise HTTPException(404, "That class was not found among your classes.")
    return shape(row, detail)


def own(conn, offering_id: int) -> dict:
    """The class's basic row, or 404. Another teacher's class is invisible (row-level security)."""
    row = conn.execute("SELECT o.offering_id, o.course_id, o.faculty_id, o.el_max, o.el_locked_at, "
                       "c.program_id, c.code FROM course_offering o JOIN course c USING (course_id) "
                       "WHERE o.offering_id = %s", (offering_id,)).fetchone()
    if not row:
        raise HTTPException(404, "That class was not found among your classes.")
    return row


def my_program(conn, faculty_id: int) -> dict:
    row = conn.execute("""
        SELECT p.program_id, p.name, p.degree FROM program p JOIN faculty f ON f.dept_id = p.dept_id
        WHERE f.faculty_id = %s ORDER BY p.program_id LIMIT 1""", (faculty_id,)).fetchone()
    if not row:
        raise HTTPException(409, "Your department has no programme set up yet.")
    return row


def create_course(conn, program_id: int, code: str, title: str, credits, semester: int) -> int:
    if conn.execute("SELECT 1 FROM course WHERE code = %s", (code,)).fetchone():
        raise HTTPException(409, f"A course with code {code} already exists; choose it from the list instead.")
    return conn.execute("INSERT INTO course (code, title, credits, semester, program_id) "
                        "VALUES (%s, %s, %s, %s, %s) RETURNING course_id",
                        (code, title, credits, semester, program_id)).fetchone()["course_id"]


def create(conn, faculty_id: int, course_id: int, academic_year: str, term: str, section: str,
           el_max=None) -> int:
    if not conn.execute("SELECT 1 FROM course WHERE course_id = %s", (course_id,)).fetchone():
        raise HTTPException(404, "That course was not found.")
    if conn.execute("SELECT 1 FROM course_offering WHERE course_id = %s AND academic_year = %s AND term = %s "
                    "AND section = %s", (course_id, academic_year, term, section)).fetchone():
        raise HTTPException(409, "You already have this class (same course, year, term and section).")
    return conn.execute("""
        INSERT INTO course_offering (course_id, academic_year, term, faculty_id, section, el_max)
        VALUES (%s, %s, %s, %s, %s, coalesce(%s, 20)) RETURNING offering_id""",
                        (course_id, academic_year, term, faculty_id, section, el_max)).fetchone()["offering_id"]


def delete(conn, offering_id: int) -> None:
    if conn.execute("SELECT 1 FROM assessment WHERE offering_id = %s LIMIT 1", (offering_id,)).fetchone():
        raise HTTPException(409, "This class already has saved papers, so it cannot be deleted.")
    for table in ("whatif_scenario", "early_warning_run", "enrollment"):
        conn.execute(f"DELETE FROM {table} WHERE offering_id = %s", (offering_id,))   # fixed table names
    conn.execute("DELETE FROM course_offering WHERE offering_id = %s", (offering_id,))
