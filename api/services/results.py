"""Step 6 of a class: official CO and PO attainment, as sp_compute_attainment stored them.

A CO's level comes only from marks (direct attainment). For a CO below its target, `likely_causes`
lists up to three upstream COs (from earlier, prerequisite courses) that fn_root_cause finds
strongly linked to it: evidence for the teacher, not proof.
"""

LIKELY_CAUSES = 3
RULE_FIELDS = ("config_id", "valid_from", "target_pct", "l3_pct", "l2_pct", "l1_pct", "co_target_level",
               "po_target_level", "cie_best_of", "total_cie_weight", "total_el_weight", "total_see_weight")


RULES_SQL = f"""
SELECT {", ".join("c." + f for f in RULE_FIELDS)},
       (SELECT json_object_agg(w.component, round(w.weight_pct)::int ORDER BY w.component)
        FROM config_component_weight w WHERE w.config_id = c.config_id) AS component_weights
FROM attainment_config c WHERE c.config_id = %s"""


def rules_of(conn, config_id: int | None) -> dict | None:
    return conn.execute(RULES_SQL, (config_id,)).fetchone() if config_id else None


def rules(conn, offering_id: int) -> dict | None:
    """The rule version the class's results are judged by (fn_result_config)."""
    return rules_of(conn, conn.execute("SELECT fn_result_config(%s) AS id", (offering_id,)).fetchone()["id"])


def compute(conn, offering_id: int) -> None:
    conn.execute("SET LOCAL lock_timeout = '5s'")
    conn.execute("CALL sp_compute_attainment(%s)", (offering_id,))


def likely_causes(conn, offering_id: int, co_id: int) -> list[dict]:
    return conn.execute("""
        SELECT up_course_code AS course_code, up_co_number AS co_number, up_statement AS statement,
               correlation, n, likely_cause_rank AS rank
        FROM fn_root_cause(%s, %s) WHERE passes ORDER BY likely_cause_rank LIMIT %s""",
                        (offering_id, co_id, LIKELY_CAUSES)).fetchall()


def co_map(conn, offering_id: int) -> list[dict]:
    return conn.execute("""
        SELECT co.co_number, po.code, m.strength
        FROM co_po_map m
        JOIN course_outcome co  ON co.co_id = m.co_id
        JOIN program_outcome po ON po.po_id = m.po_id
        JOIN course_offering o  ON o.course_id = co.course_id
        WHERE o.offering_id = %s ORDER BY co.co_number, po.type, po.po_id""", (offering_id,)).fetchall()


def results(conn, offering_id: int) -> dict:
    cos = conn.execute("""
        SELECT co.co_id, co.co_number, co.statement, co.bloom_level, ca.students, ca.pct_attained, ca.level,
               cfg.co_target_level AS target, ca.level >= cfg.co_target_level AS met, ca.computed_at
        FROM co_attainment ca
        JOIN course_outcome co     ON co.co_id = ca.co_id
        JOIN attainment_config cfg ON cfg.config_id = ca.config_id
        WHERE ca.offering_id = %s ORDER BY co.co_number""", (offering_id,)).fetchall()
    computed_at = max((c.pop("computed_at") for c in cos), default=None)
    for c in cos:
        c["likely_causes"] = [] if c["met"] else likely_causes(conn, offering_id, c["co_id"])
    pos = conn.execute("""
        SELECT po.po_id, po.code, po.type, po.statement, pa.attainment, cfg.po_target_level AS target,
               pa.attainment >= cfg.po_target_level AS met
        FROM po_attainment pa
        JOIN program_outcome po    ON po.po_id = pa.po_id
        JOIN attainment_config cfg ON cfg.config_id = pa.config_id
        WHERE pa.offering_id = %s ORDER BY po.type, po.po_id""", (offering_id,)).fetchall()
    return {"computed": bool(cos), "computed_at": computed_at, "rules": rules(conn, offering_id),
            "cos": cos, "pos": pos, "map": co_map(conn, offering_id) if cos else []}


def final_marks(conn, offering_id: int) -> list[dict]:
    """Each student's final total (student_final_marks): the average of their best CIEs, EL and SEE."""
    return conn.execute("""
        SELECT f.usn, s.name, f.cie1_pct, f.cie2_pct, f.cie3_pct, f.dropped_cies, f.el_got, f.el_max,
               f.see_got, f.see_max, f.total, f.out_of
        FROM student_final_marks f JOIN student s USING (usn)
        WHERE f.offering_id = %s ORDER BY f.usn""", (offering_id,)).fetchall()
