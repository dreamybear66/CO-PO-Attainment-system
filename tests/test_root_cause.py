"""Root-cause analysis (005_root_cause.sql): a planted upstream CO ranks first, a decoy does not pass."""

from decimal import Decimal

from tests.conftest import plant_upstream_cause


def analyse(conn, co_id=3):
    return {r[0]: r for r in conn.execute(
        "SELECT up_co_id, passes, likely_cause_rank, correlation, n, depth FROM fn_root_cause(1, %s)", (co_id,))}


def test_planted_upstream_co_ranks_first(db):
    cos = plant_upstream_cause(db)
    rows = analyse(db)
    _, passes, rank, r, n, depth = rows[cos["cause"]]
    assert passes and rank == 1 and n == 60 and depth == 1
    assert r >= Decimal("0.80")
    assert not rows[cos["decoy"]][1] and rows[cos["decoy"]][2] is None


def test_each_weak_student_sees_their_own_earlier_score(db):
    plant_upstream_cause(db)
    rows = db.execute("SELECT usn, co_id, up_co_id, up_pct, up_below FROM fn_student_root_cause(1) "
                      "WHERE usn = '1RV25WX040' AND up_co_id = 21").fetchall()
    assert len(rows) == 1
    usn, co_id, up, up_pct, below = rows[0]
    assert co_id == 3 and up_pct < 60 and below                          # weak in CO3 and in UP101 CO2
    strong = db.execute("SELECT count(*) FROM fn_student_root_cause(1) WHERE usn = '1RV25WX001' AND co_id = 3").fetchone()[0]
    assert strong == 0                                                   # attained CO3: not listed


def test_no_upstream_link_means_no_cause(db):
    plant_upstream_cause(db)
    assert all(not r[1] for r in analyse(db, co_id=1).values())          # CO1 has no dependencies
