"""Test fixtures. Tests run against a separate database (copo_test), migrated once per session and
re-seeded with the worked example (db/seed/worked_example.sql) before every test. The builders
below add classes, papers and marks with plain SQL as the owner, so the tests do not depend on the
data generator.

Worked example: faculty 1 teaches offering 1 (course 1 WX101, 2025-26 even, 60 students) with one
locked SEE paper (assessment 1, questions 1-3 testing CO1-CO3, 10 marks each).
"""

from contextlib import contextmanager

import bcrypt
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from api import config
from scripts import migrate
from scripts.migrate import truncate_all

TEST_DB = "copo_test"
SEED = config.ROOT / "db" / "seed" / "worked_example.sql"
PASSWORD = "test-password"
_HASH = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(4)).decode()


@pytest.fixture(scope="session")
def migrated():
    migrate.apply(TEST_DB, reset=True)


def reset_sequences(conn) -> None:
    """The seed inserts explicit ids; move every serial sequence past them."""
    rows = conn.execute("""
        SELECT table_name, column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND column_default LIKE 'nextval(%%'""").fetchall()
    for table, column in rows:
        conn.execute(psycopg.sql.SQL("SELECT setval(pg_get_serial_sequence({t}, {c}), "
                                     "coalesce((SELECT max({col}) FROM {tbl}), 0) + 1, false)").format(
            t=psycopg.sql.Literal(table), c=psycopg.sql.Literal(column),
            col=psycopg.sql.Identifier(column), tbl=psycopg.sql.Identifier(table)))


def _owner(autocommit: bool = True):
    return psycopg.connect(config.owner_dsn(TEST_DB), autocommit=autocommit)


@pytest.fixture
def db(migrated):
    """Owner connection (autocommit) on a freshly seeded worked example."""
    conn = _owner()
    truncate_all(conn)
    conn.execute(SEED.read_text(encoding="utf-8"))
    reset_sequences(conn)
    yield conn
    conn.close()


@pytest.fixture
def empty_db(migrated):
    """Owner connection (autocommit) on an empty, migrated database."""
    conn = _owner()
    truncate_all(conn)
    yield conn
    conn.close()


@pytest.fixture
def mongo():
    """Empty MongoDB test database with its indexes."""
    from api.mongo import get_db, reset_collections

    mdb = get_db(TEST_DB)
    reset_collections(mdb, "audit_log")
    return mdb


@pytest.fixture
def as_faculty(migrated):
    """Factory: an API-login connection acting as a faculty member, as api/db.py does
    (SET ROLE copo_faculty plus app.faculty_id and app.user)."""
    opened = []

    def _connect(faculty_id: int, autocommit: bool = True, trace: bool = False):
        conn = psycopg.connect(config.api_dsn(TEST_DB), autocommit=autocommit, row_factory=dict_row)
        opened.append(conn)
        conn.execute("SET ROLE copo_faculty")
        conn.execute("SELECT set_config('app.faculty_id', %s, false), set_config('app.user', %s, false), "
                     "set_config('app.trace', %s, false)", (str(faculty_id), f"fac{faculty_id}", "on" if trace else "off"))
        return conn

    yield _connect
    for conn in opened:
        conn.close()


@contextmanager
def raises_sqlstate(sqlstate: str):
    """Assert the block fails with the given SQLSTATE (e.g. 'CP001', '23514')."""
    with pytest.raises(psycopg.Error) as info:
        yield info
    assert info.value.sqlstate == sqlstate, f"expected {sqlstate}, got {info.value.sqlstate}: {info.value}"


# ---------------------------------------------------------------- builders (owner connection)

def add_faculty(db, faculty_id: int, username: str, name: str | None = None) -> None:
    """A faculty member of department 1 with a login (password PASSWORD)."""
    db.execute("INSERT INTO faculty (faculty_id, dept_id, name, email) VALUES (%s, 1, %s, %s) "
               "ON CONFLICT (faculty_id) DO NOTHING",
               (faculty_id, name or f"Faculty {faculty_id}", f"{username}@example.edu"))
    db.execute("INSERT INTO app_user (username, password_hash, faculty_id) VALUES (%s, %s, %s)",
               (username, _HASH, faculty_id))


def add_offering(db, offering_id: int, academic_year: str = "2026-27", term: str = "odd", *, course_id: int = 1,
                 faculty_id: int = 1, section: str = "A") -> int:
    db.execute("INSERT INTO course_offering (offering_id, course_id, academic_year, term, faculty_id, section) "
               "VALUES (%s, %s, %s, %s, %s, %s)", (offering_id, course_id, academic_year, term, faculty_id, section))
    return offering_id


def add_students(db, offering_id: int, n: int, prefix: str | None = None) -> list[tuple[str, int]]:
    """n students enrolled in the class: [(usn, enrollment_id)]. New students are created."""
    prefix = prefix or f"1RV26T{offering_id % 100:02d}"
    usns = [f"{prefix}{i:03d}"[:12] for i in range(1, n + 1)]
    db.execute("INSERT INTO student (usn, name, admission_year) SELECT u, 'Student ' || u, 2026 "
               "FROM unnest(%s::text[]) u ON CONFLICT DO NOTHING", (usns,))
    rows = db.execute("INSERT INTO enrollment (offering_id, usn) SELECT %s, u FROM unnest(%s::text[]) u "
                      "RETURNING usn, enrollment_id", (offering_id, usns)).fetchall()
    return sorted(rows)


def add_paper(db, offering_id: int, kind: str, cie_no: int | None, questions: list[tuple[str, int, int]],
              name: str | None = None) -> tuple[int, dict[str, int]]:
    """A paper with questions [(q_no, max_marks, co_id)]: (assessment_id, {q_no: question_id})."""
    name = name or ({"QUIZ": f"Quiz {cie_no}", "TEST": f"Test {cie_no}"}.get(kind, "SEE"))
    aid = db.execute("INSERT INTO assessment (offering_id, type, cie_no, name, max_marks) "
                     "VALUES (%s, %s, %s, %s, %s) RETURNING assessment_id",
                     (offering_id, kind, cie_no, name, sum(q[1] for q in questions))).fetchone()[0]
    qids = {}
    for q_no, mx, co in questions:
        qids[q_no] = db.execute("INSERT INTO assessment_question (assessment_id, q_no, max_marks) "
                                "VALUES (%s, %s, %s) RETURNING question_id", (aid, q_no, mx)).fetchone()[0]
        db.execute("INSERT INTO question_co_map (question_id, co_id, weight) VALUES (%s, %s, 1)", (qids[q_no], co))
    return aid, qids


def set_marks(db, rows: list[tuple[int, int, float | None]]) -> None:
    """[(enrollment_id, question_id, marks or None for AB)] in one statement, as the API saves them."""
    if not rows:
        return
    e, q, m = (list(c) for c in zip(*rows))
    db.execute("INSERT INTO student_question_mark (enrollment_id, question_id, marks_obtained, is_absent) "
               "SELECT e, q, m, m IS NULL FROM unnest(%s::int[], %s::int[], %s::numeric[]) AS t(e, q, m)", (e, q, m))


def lock(db, assessment_id: int) -> None:
    db.execute("UPDATE assessment SET locked = true WHERE assessment_id = %s", (assessment_id,))


# ---------------------------------------------------------------- API client

@pytest.fixture
def client(db, mongo):
    """TestClient on copo_test. Logins: fac_a (faculty 1, teaches the worked example) and fac_b
    (faculty 2, no classes)."""
    from api import db as api_db
    from api.main import app

    add_faculty(db, 1, "fac_a", "Example Faculty")
    add_faculty(db, 2, "fac_b")
    app.state.dbname = TEST_DB
    app.state.mongo_name = TEST_DB
    with TestClient(app) as c:
        yield c
    api_db.close_pools()


def login(client, username: str) -> dict:
    r = client.post("/api/login", json={"username": username, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def plant_upstream_cause(db, seed: int = 11) -> dict:
    """An earlier prerequisite course UP101 (2024-25 odd, offering 5) taken by the worked example's 60
    students. Worked-example CO3 builds on UP101 CO2 (the planted cause: students weak in CO3 were
    weak there too) and UP101 CO1 (a decoy: random marks). Returns the CO ids."""
    import numpy as np

    rng = np.random.default_rng(seed)
    db.execute("INSERT INTO course (course_id, code, title, credits, semester, program_id) "
               "VALUES (2, 'UP101', 'Upstream Course', 3, 3, 1)")
    db.execute("INSERT INTO course_outcome (co_id, course_id, co_number, statement, bloom_level) VALUES "
               "(20, 2, 1, 'Upstream decoy outcome', 2), (21, 2, 2, 'Upstream planted outcome', 3)")
    db.execute("INSERT INTO co_po_map (co_id, po_id, strength) VALUES (20, 1, 2), (21, 1, 3)")
    db.execute("INSERT INTO course_prerequisite (course_id, prereq_course_id) VALUES (1, 2)")
    db.execute("INSERT INTO co_dependency (co_id, prereq_co_id, strength) VALUES (3, 21, 3), (3, 20, 3)")
    add_offering(db, 5, "2024-25", "odd", course_id=2)
    aid, q = add_paper(db, 5, "SEE", None, [("Q1", 10, 20), ("Q2", 10, 21)])
    rows = []
    for i in range(1, 61):
        usn = f"1RV25WX{i:03d}"
        eid = db.execute("INSERT INTO enrollment (offering_id, usn) VALUES (5, %s) RETURNING enrollment_id",
                         (usn,)).fetchone()[0]
        cause = 8 if i <= 27 else 3                            # CO3 attained by students 1-27
        rows += [(eid, q["Q1"], int(rng.integers(0, 11))),
                 (eid, q["Q2"], int(np.clip(cause + rng.integers(-1, 2), 0, 10)))]
    set_marks(db, rows)
    lock(db, aid)
    db.execute("CALL sp_compute_attainment(5)")
    return {"cause": 21, "decoy": 20, "weak": 3}
