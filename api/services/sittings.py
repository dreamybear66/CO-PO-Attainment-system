"""Steps 2-5 of a class: one sitting (CIE 1-3 or the SEE) at a time.

A CIE sitting is one question paper with two parts, scanned together: Part A is the quiz
(`Quiz n`, type QUIZ) and Part B the test (`Test n`, type TEST), both with cie_no = n. The SEE is
one paper (`SEE`). Questions keep the paper's numbers across both parts, so a sitting's register
has one column per question. The register's quiz, test and SEE totals are the database's own
(evaluation and enrollment.see_marks, kept by triggers), never added up here.
"""

from dataclasses import dataclass
from decimal import Decimal

from fastapi import HTTPException

from api.services import marks as mk
from api.services import questions as qs

SITTINGS = {"cie1": 1, "cie2": 2, "cie3": 3, "see": None}


@dataclass(frozen=True)
class Part:
    type: str                       # QUIZ, TEST or SEE
    questions: list[qs.Question]


@dataclass(frozen=True)
class Sheet:
    usn: str
    marks: dict[str, object]        # q_no -> marks or "AB"
    absent: bool = False


def label(sitting: str) -> str:
    return "SEE" if sitting == "see" else f"CIE {SITTINGS[sitting]}"


def kinds(sitting: str) -> dict[str, str]:
    """Paper type -> paper name for the sitting."""
    n = SITTINGS[sitting]
    return {"SEE": "SEE"} if n is None else {"QUIZ": f"Quiz {n}", "TEST": f"Test {n}"}


def check_sitting(sitting: str) -> str:
    if sitting not in SITTINGS:
        raise HTTPException(404, "A sitting is one of cie1, cie2, cie3 or see.")
    return sitting


# ---------------------------------------------------------------- reading

def papers(conn, offering_id: int, sitting: str) -> list[dict]:
    rows = conn.execute("""
        SELECT a.assessment_id, a.type::text AS type, a.name, a.max_marks, a.locked
        FROM assessment a
        WHERE a.offering_id = %s AND a.type::text = ANY(%s) AND a.cie_no IS NOT DISTINCT FROM %s
        ORDER BY a.type""", (offering_id, list(kinds(sitting)), SITTINGS[sitting])).fetchall()
    for p in rows:
        p["questions"] = conn.execute("""
            SELECT q.question_id, q.q_no, q.max_marks, q.bloom_level,
                   coalesce(json_agg(json_build_object('co_id', m.co_id, 'co_number', co.co_number,
                                                       'weight', m.weight) ORDER BY co.co_number)
                            FILTER (WHERE m.co_id IS NOT NULL), '[]') AS cos
            FROM assessment_question q
            LEFT JOIN question_co_map m ON m.question_id = q.question_id
            LEFT JOIN course_outcome co ON co.co_id = m.co_id
            WHERE q.assessment_id = %s
            GROUP BY q.question_id""", (p["assessment_id"],)).fetchall()
        p["questions"].sort(key=lambda q: (qs.number(q["q_no"]), q["q_no"]))
        for q in p["questions"]:
            for c in q["cos"]:
                c["weight"] = f"{Decimal(str(c['weight'])):.3f}"
    return rows


def status(paper_rows: list[dict]) -> str:
    if not paper_rows:
        return "todo"
    return "locked" if all(p["locked"] for p in paper_rows) else "saved"


def review_confidence(conn, offering_id: int):
    row = conn.execute("SELECT ac.ocr_review_confidence FROM v_offering_config oc "
                       "JOIN attainment_config ac USING (config_id) WHERE oc.offering_id = %s",
                       (offering_id,)).fetchone()
    return row["ocr_review_confidence"] if row else None


def _cells(conn, question_ids: list[int]) -> dict[tuple[str, str], object]:
    out = {}
    for r in conn.execute("""
            SELECT e.usn, q.q_no, m.marks_obtained, m.is_absent
            FROM student_question_mark m
            JOIN enrollment e USING (enrollment_id)
            JOIN assessment_question q USING (question_id)
            WHERE m.question_id = ANY(%s)""", (question_ids,)):
        out[(r["usn"], r["q_no"])] = "AB" if r["is_absent"] else r["marks_obtained"]
    return out


def register(conn, offering_id: int, sitting: str, paper_rows: list[dict]) -> list[dict]:
    """One row per student: the totals from the database's register and each question's mark
    (null = not entered, "AB" = absent)."""
    q_nos = [q["q_no"] for p in paper_rows for q in p["questions"]]
    cells = _cells(conn, [q["question_id"] for p in paper_rows for q in p["questions"]])
    paper_max = sum((p["max_marks"] for p in paper_rows), Decimal(0))
    rows = conn.execute("""
        SELECT s.usn, s.name, ev.quiz_marks AS quiz, ev.test_marks AS test, e.see_marks AS see
        FROM enrollment e JOIN student s USING (usn)
        LEFT JOIN evaluation ev ON ev.enrollment_id = e.enrollment_id AND ev.cie_no = %s
        WHERE e.offering_id = %s ORDER BY s.usn""", (SITTINGS[sitting], offering_id)).fetchall()
    out = []
    for r in rows:
        mine = {q: cells.get((r["usn"], q)) for q in q_nos}
        entered = [v for v in mine.values() if v is not None]
        row = {"usn": r["usn"], "name": r["name"]}
        if sitting == "see":
            row["see"] = r["see"]
            total = r["see"]
        else:
            row["quiz"], row["test"] = r["quiz"], r["test"]
            total = None if r["quiz"] is None and r["test"] is None else (r["quiz"] or 0) + (r["test"] or 0)
        row.update(total=total, max=paper_max if paper_rows else None, marks=mine,
                   absent=bool(entered) and all(v == "AB" for v in entered))
        out.append(row)
    return out


def view(conn, offering_id: int, sitting: str) -> dict:
    paper_rows = papers(conn, offering_id, sitting)
    return {"sitting": sitting, "label": label(sitting), "status": status(paper_rows), "papers": paper_rows,
            "register": register(conn, offering_id, sitting, paper_rows),
            "scan_review_confidence": review_confidence(conn, offering_id)}


# ---------------------------------------------------------------- saving a confirmed scan

def course_cos(conn, course_id: int) -> dict[int, int]:
    """CO number -> co_id."""
    return {r["co_number"]: r["co_id"] for r in conn.execute(
        "SELECT co_number, co_id FROM course_outcome WHERE course_id = %s", (course_id,))}


def check_parts(sitting: str, parts: list[Part], co_ids: dict[int, int]) -> None:
    allowed = kinds(sitting)
    types = [p.type for p in parts]
    if not parts or any(t not in allowed for t in types) or len(set(types)) != len(types):
        names = " and ".join(allowed.values())
        raise HTTPException(400, f"{label(sitting)} has {names}; send each part once.")
    numbers = [q.q_no for p in parts for q in p.questions]
    if len(set(numbers)) != len(numbers):
        raise HTTPException(400, "A question number appears more than once on the paper.")
    for p in parts:
        if not p.questions:
            raise HTTPException(400, f"{allowed[p.type]} has no questions.")
        for q in p.questions:
            missing = [c for c in q.cos if c not in co_ids]
            if missing:
                raise HTTPException(400, f"{q.q_no}: CO{missing[0]} is not a course outcome of this course; "
                                         "add it in Setup first.")


def _paper_id(conn, offering_id: int, sitting: str, kind: str, total: Decimal) -> int:
    name = kinds(sitting)[kind]
    row = conn.execute("SELECT assessment_id FROM assessment WHERE offering_id = %s AND type = %s::assessment_type "
                       "AND cie_no IS NOT DISTINCT FROM %s", (offering_id, kind, SITTINGS[sitting])).fetchone()
    if row:
        return row["assessment_id"]
    return conn.execute("INSERT INTO assessment (offering_id, type, cie_no, name, max_marks) "
                        "VALUES (%s, %s::assessment_type, %s, %s, %s) RETURNING assessment_id",
                        (offering_id, kind, SITTINGS[sitting], name, total)).fetchone()["assessment_id"]


def question_map(conn, offering_id: int, sitting: str) -> dict[str, tuple[int, mk.Question]]:
    """q_no -> (assessment_id, question) over the sitting's papers."""
    rows = conn.execute("""
        SELECT a.assessment_id, q.q_no, q.question_id, q.max_marks
        FROM assessment a JOIN assessment_question q USING (assessment_id)
        WHERE a.offering_id = %s AND a.type::text = ANY(%s) AND a.cie_no IS NOT DISTINCT FROM %s""",
                        (offering_id, list(kinds(sitting)), SITTINGS[sitting])).fetchall()
    return {r["q_no"]: (r["assessment_id"], mk.Question(r["question_id"], r["max_marks"])) for r in rows}


def sheet_rows(sheets: list[Sheet], students: dict[str, int],
               qmap: dict[str, tuple[int, mk.Question]]) -> list[tuple]:
    """The rows to save from the confirmed sheets; raises MarkProblems listing every problem."""
    rows, problems, seen = [], [], set()
    for i, s in enumerate(sheets, start=1):
        usn = s.usn.strip().upper()
        if usn not in students:
            problems.append({"row": i, "usn": usn, "q_no": None, "message": f"{usn or 'This USN'} is not in this class."})
            continue
        if usn in seen:
            problems.append({"row": i, "usn": usn, "q_no": None, "message": f"{usn} has more than one sheet."})
            continue
        seen.add(usn)
        cells = {q: "AB" for q in qmap} if s.absent else s.marks
        for q_no, cell in cells.items():
            if q_no not in qmap:
                problems.append({"row": i, "usn": usn, "q_no": q_no, "message": f"{q_no} is not on this paper."})
                continue
            row, problem = mk.cell_row(students[usn], qmap[q_no][1], cell, s.absent)
            if problem:
                problems.append({"row": i, "usn": usn, "q_no": q_no, "message": problem})
            else:
                rows.append(row)
    if problems:
        raise mk.MarkProblems(problems)
    return rows


def absent_rows(conn, offering_id: int, students: dict[str, int], with_sheet: set[str],
                qmap: dict[str, tuple[int, mk.Question]]) -> list[tuple]:
    """Students with no sheet and no saved marks on a paper are absent (AB) for that paper."""
    marked = {(r["enrollment_id"], r["assessment_id"]) for r in conn.execute("""
        SELECT DISTINCT m.enrollment_id, q.assessment_id
        FROM student_question_mark m JOIN assessment_question q USING (question_id)
        WHERE m.question_id = ANY(%s)""", ([q.question_id for _, q in qmap.values()],))}
    rows = []
    for usn, eid in students.items():
        if usn in with_sheet:
            continue
        for aid, q in qmap.values():
            if (eid, aid) not in marked:
                rows.append((eid, q.question_id, None, True))
    return rows


def save(conn, offering: dict, sitting: str, parts: list[Part], sheets: list[Sheet]) -> int:
    """Create the sitting's papers if missing, save their questions and CO tags, then the marks of
    every sheet (replacing saved ones). Returns the number of marks written."""
    co_ids = course_cos(conn, offering["course_id"])
    check_parts(sitting, parts, co_ids)
    for p in parts:
        aid = _paper_id(conn, offering["offering_id"], sitting, p.type, sum(q.max_marks for q in p.questions))
        qs.replace(conn, aid, p.questions, co_ids)
    qmap = question_map(conn, offering["offering_id"], sitting)
    students = mk.students(conn, offering["offering_id"])
    rows = sheet_rows(sheets, students, qmap)
    with_sheet = {s.usn.strip().upper() for s in sheets}
    rows += absent_rows(conn, offering["offering_id"], students, with_sheet, qmap)
    return mk.save(conn, rows)


def correct(conn, offering_id: int, sitting: str, cells: list[dict]) -> int:
    """Small corrections typed in the register: [{usn, q_no, marks, absent}]."""
    qmap = question_map(conn, offering_id, sitting)
    if not qmap:
        raise HTTPException(400, f"Save the {label(sitting)} paper before correcting marks.")
    students = mk.students(conn, offering_id)
    rows, problems = [], []
    for i, c in enumerate(cells, start=1):
        usn = c["usn"].strip().upper()
        if usn not in students:
            problems.append({"row": i, "usn": usn, "q_no": c["q_no"], "message": f"{usn} is not in this class."})
        elif c["q_no"] not in qmap:
            problems.append({"row": i, "usn": usn, "q_no": c["q_no"], "message": f"{c['q_no']} is not on this paper."})
        else:
            row, problem = mk.cell_row(students[usn], qmap[c["q_no"]][1], c["marks"], c["absent"])
            if problem:
                problems.append({"row": i, "usn": usn, "q_no": c["q_no"], "message": problem})
            else:
                rows.append(row)
    if problems:
        raise mk.MarkProblems(problems)
    return mk.save(conn, rows)


# ---------------------------------------------------------------- lock and unlock

def lock(conn, offering_id: int, sitting: str) -> int:
    """Lock every unlocked paper of the sitting. The database refuses while marks are missing."""
    if not papers(conn, offering_id, sitting):
        raise HTTPException(400, f"Save the {label(sitting)} marks before locking them.")
    return conn.execute("""
        UPDATE assessment SET locked = true, locked_at = now()
        WHERE offering_id = %s AND type::text = ANY(%s) AND cie_no IS NOT DISTINCT FROM %s AND NOT locked""",
                        (offering_id, list(kinds(sitting)), SITTINGS[sitting])).rowcount


def unlock(conn, offering_id: int, sitting: str, reason: str, faculty_id: int) -> int:
    """Record the reason, then unlock, in the same transaction (the database checks both)."""
    locked = [p for p in papers(conn, offering_id, sitting) if p["locked"]]
    if not locked:
        raise HTTPException(409, f"{label(sitting)} is not locked.")
    for p in locked:
        conn.execute("INSERT INTO unlock_log (offering_id, assessment_id, what, reason, faculty_id) "
                     "VALUES (%s, %s, %s, %s, %s)", (offering_id, p["assessment_id"], p["type"], reason, faculty_id))
        conn.execute("UPDATE assessment SET locked = false, locked_at = NULL WHERE assessment_id = %s",
                     (p["assessment_id"],))
    return len(locked)
