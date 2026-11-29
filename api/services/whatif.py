"""What-if: the same calculation as the official results with other thresholds.

The scenario is stored (whatif_scenario, created by the caller) and computed by the same procedure,
sp_compute_attainment(offering, scenario), which writes only whatif_result and whatif_po_result:
the official results are never touched.
"""

from decimal import Decimal

from fastapi import HTTPException


def check(target_pct: Decimal, l3: Decimal, l2: Decimal, l1: Decimal) -> None:
    for name, v in (("target", target_pct), ("level 3", l3), ("level 2", l2), ("level 1", l1)):
        if not 0 <= v <= 100:
            raise HTTPException(400, f"The {name} percentage must be between 0 and 100.")
    if not l3 >= l2 >= l1:
        raise HTTPException(400, "The level 3 percentage must be at least the level 2 one, and level 2 at least level 1.")


def run(conn, offering_id: int, faculty_id: int, target_pct: Decimal, l3: Decimal, l2: Decimal, l1: Decimal) -> int:
    """Create the scenario on the rule version of the class's results and compute it."""
    check(target_pct, l3, l2, l1)
    base = conn.execute("SELECT config_id, co_target_level, po_target_level FROM attainment_config "
                        "WHERE config_id = fn_result_config(%s)", (offering_id,)).fetchone()
    if not base:
        raise HTTPException(409, "No calculation rules apply to this class's term.")
    scenario_id = conn.execute("""
        INSERT INTO whatif_scenario (offering_id, base_config_id, created_by, name, target_pct, l3_pct, l2_pct,
                                     l1_pct, co_target_level, po_target_level)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING scenario_id""",
                               (offering_id, base["config_id"], faculty_id, f"Target {target_pct}%", target_pct,
                                l3, l2, l1, base["co_target_level"], base["po_target_level"])).fetchone()["scenario_id"]
    conn.execute("CALL sp_compute_attainment(%s, %s)", (offering_id, scenario_id))
    return scenario_id


def compare(conn, offering_id: int, scenario_id: int) -> dict:
    cos = conn.execute("""
        SELECT co.co_number, ca.level AS official_level, w.level AS whatif_level,
               ca.pct_attained AS official_pct, w.pct_attained AS whatif_pct
        FROM whatif_result w
        JOIN course_outcome co ON co.co_id = w.co_id
        LEFT JOIN co_attainment ca ON ca.offering_id = %s AND ca.co_id = w.co_id
        WHERE w.scenario_id = %s ORDER BY co.co_number""", (offering_id, scenario_id)).fetchall()
    pos = conn.execute("""
        SELECT po.code, pa.attainment AS official, w.attainment AS whatif
        FROM whatif_po_result w
        JOIN program_outcome po ON po.po_id = w.po_id
        LEFT JOIN po_attainment pa ON pa.offering_id = %s AND pa.po_id = w.po_id
        WHERE w.scenario_id = %s ORDER BY po.type, po.po_id""", (offering_id, scenario_id)).fetchall()
    return {"cos": cos, "pos": pos}
