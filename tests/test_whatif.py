"""What-if never touches the official results (004_engine.sql, api/services/whatif.py)."""

from decimal import Decimal

import pytest

from api.services import whatif


def official(db):
    return (db.execute("SELECT array_agg((co_id, pct_attained, level::int, computed_at)::text ORDER BY co_id) "
                       "FROM co_attainment WHERE offering_id = 1").fetchone()[0],
            db.execute("SELECT array_agg((po_id, attainment::numeric)::text ORDER BY po_id) "
                       "FROM po_attainment WHERE offering_id = 1").fetchone()[0])


def test_lower_thresholds_change_only_the_scenario(db, as_faculty):
    db.execute("CALL sp_compute_attainment(1)")
    before = official(db)
    conn = as_faculty(1)
    sid = whatif.run(conn, 1, 1, Decimal(50), Decimal(70), Decimal(60), Decimal(40))
    result = whatif.compare(conn, 1, sid)
    assert official(db) == before
    # Target 50 %: CO3 (5 or 6 out of 10) is now attained by everyone -> 100 % -> level 3.
    co3 = next(c for c in result["cos"] if c["co_number"] == 3)
    assert (co3["official_level"], co3["whatif_level"]) == (0, 3)
    assert co3["official_pct"] == Decimal("45.00") and co3["whatif_pct"] == Decimal("100.00")
    po1 = next(p for p in result["pos"] if p["code"] == "PO1")
    assert po1["official"] == Decimal("2.17") and po1["whatif"] > po1["official"]
    assert db.execute("SELECT created_by FROM whatif_scenario WHERE scenario_id = %s", (sid,)).fetchone()[0] == 1


def test_whatif_before_official_results_has_no_official_side(db, as_faculty):
    conn = as_faculty(1)
    result = whatif.compare(conn, 1, whatif.run(conn, 1, 1, Decimal(60), Decimal(70), Decimal(60), Decimal(50)))
    assert [c["whatif_level"] for c in result["cos"]] == [3, 2, 0]
    assert all(c["official_level"] is None for c in result["cos"])
    assert db.execute("SELECT count(*) FROM co_attainment").fetchone()[0] == 0


def test_thresholds_must_be_in_order(db, as_faculty):
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        whatif.run(as_faculty(1), 1, 1, Decimal(60), Decimal(50), Decimal(60), Decimal(40))
