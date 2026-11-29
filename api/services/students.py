"""Step 7 of a class: each student's final marks, weak COs and early-warning flags.

weak_cos  COs whose official score for the student is below the target % (once results exist)
risk_cos  early-warning flags, shown while the term runs (before results exist)
The per-student page adds, for each CO, the questions where marks were lost (outside any CIE the
student's best-two rule dropped) and, for COs below target, the prerequisite COs from earlier
courses with the student's own earlier score (fn_student_root_cause).
"""

import logging

from fastapi import HTTPException

from api.services import early_warning

log = logging.getLogger(__name__)

MISSED_QUESTIONS = 5


def _result_rules(conn, offering_id: int) -> dict | None:
    """target_pct and config of the official results, or None before the first compute."""
    return conn.execute("""
        SELECT ca.config_id, cfg.target_pct FROM co_attainment ca JOIN attainment_config cfg USING (config_id)
        WHERE ca.offering_id = %s LIMIT 1""", (offering_id,)).fetchone()


def _weak(conn, offering_id: int, rules: dict | None) -> dict[str, list[int]]:
    if not rules:
        return {}
    out: dict[str, list[int]] = {}
    for r in conn.execute("""
            SELECT s.usn, co.co_number FROM student_co_score_by_config s
            JOIN course_outcome co ON co.co_id = s.co_id
            WHERE s.offering_id = %s AND s.config_id = %s AND s.pct < %s
            ORDER BY s.usn, co.co_number""", (offering_id, rules["config_id"], rules["target_pct"])):
        out.setdefault(r["usn"], []).append(r["co_number"])
    return out


def _risks(conn, offering_id: int) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in conn.execute("""
            SELECT w.usn, co.co_number, w.probability FROM early_warning w
            JOIN course_outcome co ON co.co_id = w.co_id
            WHERE w.offering_id = %s AND w.flagged ORDER BY w.usn, co.co_number""", (offering_id,)):
        out.setdefault(r["usn"], []).append({"co_number": r["co_number"], "probability": r["probability"]})
    return out


def warning_block(conn, offering_id: int) -> dict | None:
    run = conn.execute("SELECT computed_at, stage FROM early_warning_run WHERE offering_id = %s",
                       (offering_id,)).fetchone()
    if not run:
        return None
    flagged = conn.execute("SELECT count(DISTINCT usn)::int AS n FROM early_warning WHERE offering_id = %s "
                           "AND flagged", (offering_id,)).fetchone()["n"]
    return {"computed_at": run["computed_at"], "stage": early_warning.stage_label(run["stage"]), "flagged": flagged}


def overview(conn, offering_id: int) -> dict:
    rules = _result_rules(conn, offering_id)
    weak = _weak(conn, offering_id, rules)
    risks = {} if rules else _risks(conn, offering_id)
    rows = conn.execute("""
        SELECT f.usn, s.name, f.dropped_cies, f.el_got, f.el_max,
               f.see_got, f.see_max, f.total, f.out_of
        FROM student_final_marks f JOIN student s USING (usn)
        WHERE f.offering_id = %s ORDER BY f.usn""", (offering_id,)).fetchall()
    # Each CIE as marks out of its maximum (quiz + test, e.g. 47 of 60), from the EVALUATION register.
    cies: dict[str, dict] = {}
    for c in conn.execute("SELECT usn, cie_no, got, max, pct FROM student_cie_result WHERE offering_id = %s",
                          (offering_id,)).fetchall():
        cies.setdefault(c["usn"], {})[str(c["cie_no"])] = {"got": c["got"], "max": c["max"], "pct": c["pct"]}
    out = [{"usn": r["usn"], "name": r["name"],
            "cie": {n: cies.get(r["usn"], {}).get(n) for n in ("1", "2", "3")},
            "dropped_cies": r["dropped_cies"], "el": r["el_got"], "el_max": r["el_max"],
            "see": r["see_got"], "see_max": r["see_max"], "total": r["total"], "out_of": r["out_of"],
            "weak_cos": weak.get(r["usn"], []), "risk_cos": risks.get(r["usn"], [])} for r in rows]
    return {"rows": out, "early_warning": warning_block(conn, offering_id)}


# ---------------------------------------------------------------- one student

def _config(conn, offering_id: int) -> dict | None:
    return conn.execute("SELECT config_id, target_pct FROM attainment_config WHERE config_id = fn_result_config(%s)",
                        (offering_id,)).fetchone()


def _missed_questions(conn, offering_id: int, usn: str) -> dict[int, list[dict]]:
    """co_id -> the questions testing it where the student lost marks, most lost first."""
    out: dict[int, list[dict]] = {}
    for r in conn.execute("""
            SELECT m.co_id, a.name AS paper, q.q_no, coalesce(sm.marks_obtained, 0) AS got, q.max_marks AS max
            FROM student_question_mark sm
            JOIN enrollment e          ON e.enrollment_id = sm.enrollment_id
            JOIN assessment_question q ON q.question_id = sm.question_id
            JOIN assessment a          ON a.assessment_id = q.assessment_id
            JOIN question_co_map m     ON m.question_id = q.question_id
            WHERE e.offering_id = %(o)s AND e.usn = %(u)s AND coalesce(sm.marks_obtained, 0) < q.max_marks
              AND NOT EXISTS (SELECT 1 FROM student_cie_result r WHERE r.offering_id = %(o)s AND r.usn = %(u)s
                              AND r.cie_no = a.cie_no AND NOT r.kept)
            ORDER BY m.co_id, q.max_marks - coalesce(sm.marks_obtained, 0) DESC, a.assessment_id, q.q_no""",
                         {"o": offering_id, "u": usn}):
        rows = out.setdefault(r.pop("co_id"), [])
        if len(rows) < MISSED_QUESTIONS:
            rows.append(r)
    return out


def _prerequisites(conn, offering_id: int, usn: str) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for r in conn.execute("SELECT * FROM fn_student_root_cause(%s) WHERE usn = %s AND up_pct IS NOT NULL",
                          (offering_id, usn)):
        out.setdefault(r["co_id"], []).append({"course_code": r["up_course_code"], "co_number": r["up_co_number"],
                                               "earlier_pct": r["up_pct"], "below": r["up_below"]})
    return out


def detail(conn, offering_id: int, usn: str) -> dict:
    who = conn.execute("SELECT s.usn, s.name FROM enrollment e JOIN student s USING (usn) "
                       "WHERE e.offering_id = %s AND e.usn = %s", (offering_id, usn)).fetchone()
    if not who:
        raise HTTPException(404, f"{usn} is not in this class.")
    cfg = _config(conn, offering_id)
    scores = conn.execute("""
        SELECT co.co_id, co.co_number, round(s.pct, 2) AS pct
        FROM course_outcome co
        JOIN course_offering o ON o.course_id = co.course_id AND o.offering_id = %(o)s
        LEFT JOIN student_co_score_by_config s
               ON s.offering_id = o.offering_id AND s.co_id = co.co_id AND s.usn = %(u)s AND s.config_id = %(c)s
        ORDER BY co.co_number""", {"o": offering_id, "u": usn, "c": cfg["config_id"] if cfg else None}).fetchall()
    missed = _missed_questions(conn, offering_id, usn)
    prereqs = _prerequisites(conn, offering_id, usn) if cfg else {}
    cos = [{"co_number": s["co_number"], "pct": s["pct"],
            "met": None if s["pct"] is None or not cfg else s["pct"] >= cfg["target_pct"],
            "missed_questions": missed.get(s["co_id"], []),
            "weak_prerequisites": prereqs.get(s["co_id"], [])} for s in scores]
    risk = conn.execute("""
        SELECT co.co_number, w.probability, w.flagged, w.reasons FROM early_warning w
        JOIN course_outcome co ON co.co_id = w.co_id
        WHERE w.offering_id = %s AND w.usn = %s ORDER BY co.co_number""", (offering_id, usn)).fetchall()
    return {"usn": who["usn"], "name": who["name"], "cos": cos, "risk": risk}


# ---------------------------------------------------------------- running the early warning

def run_early_warning(user, dbname, offering_id: int) -> dict:
    """Train on earlier classes (owner connection: other teachers' classes, only the model leaves
    it) and save the predictions through the teacher's own session (row-level security)."""
    from api import db

    with db.owner(dbname) as own:
        result = early_warning.predict(own, offering_id)
    with db.change(user, dbname, "Ran the early warning", table="early_warning_run",
                   key={"offering_id": offering_id}) as conn:
        early_warning.save(conn, offering_id, result)
        return warning_block(conn, offering_id)


def refresh_after_lock(user, dbname, offering_id: int) -> None:
    """After a CIE is locked. Best effort: the lock stands whatever happens here."""
    try:
        run_early_warning(user, dbname, offering_id)
    except early_warning.EarlyWarningError:
        pass                                    # e.g. no earlier class to learn from yet
    except Exception:                           # never turn a successful lock into an error
        log.exception("early warning after lock failed for class %s", offering_id)
