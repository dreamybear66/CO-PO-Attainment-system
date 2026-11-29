"""The HTTP API (docs/api.md) through FastAPI's TestClient against copo_test: a faculty member signs
in, adds a class, sets it up, saves and locks sittings, computes, reads results and students,
unlocks with a reason, enters EL and downloads the course file."""

import pytest

from tests.conftest import login, plant_upstream_cause

CIE1 = {"parts": [
    {"type": "QUIZ", "questions": [{"q_no": "Q1", "max_marks": "5", "co_number": 1, "bloom_level": 1},
                                   {"q_no": "Q2", "max_marks": "5", "co_number": 2, "bloom_level": 2}]},
    {"type": "TEST", "questions": [{"q_no": "Q3", "max_marks": "20", "co_number": 1, "bloom_level": 3},
                                   {"q_no": "Q4", "max_marks": "20", "cos": [1, 2], "bloom_level": 4}]}]}
SEE = {"parts": [{"type": "SEE", "questions": [{"q_no": "Q1", "max_marks": "50", "co_number": 1, "bloom_level": 3},
                                               {"q_no": "Q2", "max_marks": "50", "co_number": 2, "bloom_level": 4}]}]}
COS = [{"co_number": 1, "statement": "Explain how packets are routed", "bloom_level": 2, "map": {"1": 3}},
       {"co_number": 2, "statement": "Design a small network", "bloom_level": 3, "map": {"1": 1, "2": 3}}]
CLASS_LIST = "USN, Name\n1RV26IS001, Asha Rao\n1RV26IS002\tBharat Kumar\nnot a usn\n1RV26IS001, Asha again\n"


@pytest.fixture
def h(client):
    return login(client, "fac_a")


@pytest.fixture
def new_class(client, h):
    """A new course and class of faculty 1, set up with two COs and two students."""
    r = client.post("/api/offerings", headers=h, json={
        "code": "NW201", "title": "Computer Networks", "credits": "4", "semester": 5,
        "academic_year": "2026-27", "term": "odd", "section": "a"})
    assert r.status_code == 201, r.text
    oid = r.json()["offering_id"]
    assert client.put(f"/api/offerings/{oid}/cos", headers=h, json=COS).status_code == 200
    assert client.post(f"/api/offerings/{oid}/students", headers=h, json={"text": CLASS_LIST}).status_code == 200
    return oid


def save(client, h, oid, sitting, paper, sheets):
    return client.post(f"/api/offerings/{oid}/sittings/{sitting}/save", headers=h, json={"paper": paper, "sheets": sheets})


def finish_term(client, h, oid):
    """CIE 1 and the SEE saved and locked."""
    r = save(client, h, oid, "cie1", CIE1, [
        {"usn": "1RV26IS001", "marks": {"Q1": "5", "Q2": "4", "Q3": "18", "Q4": "15"}},
        {"usn": "1RV26IS002", "marks": {"Q1": "2", "Q2": "AB", "Q3": "6.5", "Q4": "4"}}])
    assert r.status_code == 200, r.text
    assert client.post(f"/api/offerings/{oid}/sittings/cie1/lock", headers=h).status_code == 200
    r = save(client, h, oid, "see", SEE, [{"usn": "1RV26IS001", "marks": {"Q1": "40", "Q2": "38"}},
                                          {"usn": "1RV26IS002", "marks": {"Q1": "20", "Q2": "12"}}])
    assert r.status_code == 200, r.text
    assert client.post(f"/api/offerings/{oid}/sittings/see/lock", headers=h).status_code == 200


# ---------------------------------------------------------------- sign in and reference data

def test_login_me_and_catalog(client, h):
    r = client.post("/api/login", json={"username": "fac_a", "password": "wrong"})
    assert r.status_code == 401 and r.json() == {"detail": "Wrong username or password."}
    assert client.get("/api/me").status_code == 401
    me = client.get("/api/me", headers=h).json()
    assert (me["username"], me["faculty_id"], me["name"], me["department"]) == (
        "fac_a", 1, "Example Faculty", "Worked Example Department")
    cat = client.get("/api/catalog", headers=h).json()
    assert cat["program"]["program_id"] == 1 and [p["code"] for p in cat["pos"]] == ["PO1", "PO2"]
    assert cat["courses"][0]["code"] == "WX101" and cat["courses"][0]["credits"] == "4.0"
    assert cat["rules"]["target_pct"] == "60.00" and cat["rules"]["component_weights"] == {"QUIZ": 20, "TEST": 30, "SEE": 50}
    assert set(cat["current_term"]) == {"academic_year", "term"}


# ---------------------------------------------------------------- my classes and setup

def test_new_class_setup_and_steps(client, h, new_class):
    oid = new_class
    setup = client.get(f"/api/offerings/{oid}/setup", headers=h).json()
    assert [c["map"] for c in setup["cos"]] == [{"1": 3}, {"1": 1, "2": 3}]
    assert [s["usn"] for s in setup["students"]] == ["1RV26IS001", "1RV26IS002"] and setup["editable"]
    item = client.get(f"/api/offerings/{oid}", headers=h).json()
    assert item["code"] == "NW201" and item["section"] == "A" and item["students"] == 2
    assert item["steps"] == {"setup": "done", "cie1": "todo", "cie2": "todo", "cie3": "todo", "see": "todo",
                             "el": "todo", "results": "todo"}
    assert item["next_step"] == "cie1" and item["el_max"] == "20.00"
    listed = client.get("/api/offerings", headers=h).json()
    assert [o["offering_id"] for o in listed] == [oid, 1]                  # newest term first


def test_class_list_paste_reports_bad_lines(client, h, new_class):
    r = client.post(f"/api/offerings/{new_class}/students", headers=h,
                    json={"text": "1RV26IS002, Bharat Kumar\n1RV26IS003, Chitra\nshort, x"})
    assert r.json() == {"added": 1, "already_there": 1,
                        "errors": [{"line": 3, "message": "'short' is not a USN (6-12 letters and digits)."}]}
    assert client.delete(f"/api/offerings/{new_class}/students/1RV26IS003", headers=h).status_code == 204
    assert client.delete(f"/api/offerings/{new_class}/students/1RV26IS003", headers=h).status_code == 404


def test_outcomes_freeze_once_marks_are_locked(client, h):
    r = client.put("/api/offerings/1/cos", headers=h, json=COS)               # the seed's SEE is locked
    assert r.status_code == 409
    assert not client.get("/api/offerings/1/setup", headers=h).json()["editable"]


def test_bad_input_is_a_plain_400(client, h, new_class):
    r = client.post("/api/offerings", headers=h, json={"academic_year": "2026", "term": "odd", "section": "A",
                                                        "course_id": 1})
    assert r.status_code == 400 and "academic_year" in r.json()["detail"]
    bad = [{"co_number": 1, "statement": "x x x", "bloom_level": 2, "map": {"99": 2}}]
    assert client.put(f"/api/offerings/{new_class}/cos", headers=h, json=bad).status_code == 400


# ---------------------------------------------------------------- sittings

def test_save_creates_quiz_and_test_with_the_register(client, h, new_class):
    oid = new_class
    r = save(client, h, oid, "cie1", CIE1, [{"usn": "1RV26IS001", "marks": {"Q1": "5", "Q2": "4", "Q3": "18", "Q4": "15"}}])
    assert r.status_code == 200, r.text
    s = r.json()
    assert (s["label"], s["status"]) == ("CIE 1", "saved")
    assert [(p["type"], p["name"], p["max_marks"]) for p in s["papers"]] == [("QUIZ", "Quiz 1", "10.00"),
                                                                              ("TEST", "Test 1", "40.00")]
    q4 = s["papers"][1]["questions"][1]
    assert [(c["co_number"], c["weight"]) for c in q4["cos"]] == [(1, "0.500"), (2, "0.500")]
    one, two = s["register"]
    assert (one["quiz"], one["test"], one["total"], one["max"]) == ("9.00", "33.00", "42.00", "50.00")
    assert one["marks"] == {"Q1": "5.00", "Q2": "4.00", "Q3": "18.00", "Q4": "15.00"}
    assert two["absent"] and set(two["marks"].values()) == {"AB"}           # no sheet, no marks: absent


def test_save_reports_every_bad_mark_and_saves_nothing(client, h, new_class):
    r = save(client, h, new_class, "cie1", CIE1, [
        {"usn": "1RV26IS001", "marks": {"Q1": "6", "Q2": "x"}}, {"usn": "1RV99XX999", "marks": {}}])
    assert r.status_code == 400
    assert [(e["usn"], e["q_no"]) for e in r.json()["errors"]] == [("1RV26IS001", "Q1"), ("1RV26IS001", "Q2"),
                                                                   ("1RV99XX999", None)]
    assert client.get(f"/api/offerings/{new_class}/sittings/cie1", headers=h).json()["status"] == "todo"
    wrong_part = {"parts": [{"type": "SEE", "questions": CIE1["parts"][0]["questions"]}]}
    assert save(client, h, new_class, "cie1", wrong_part, []).status_code == 400


def test_lock_compute_results_students_unlock(client, h, new_class):
    oid = new_class
    finish_term(client, h, oid)
    item = client.get(f"/api/offerings/{oid}", headers=h).json()
    assert (item["steps"]["cie1"], item["steps"]["see"], item["steps"]["results"]) == ("locked", "locked", "todo")
    before = client.get(f"/api/offerings/{oid}/results", headers=h).json()
    assert (before["computed"], before["cos"], before["pos"], before["map"]) == (False, [], [], [])
    assert before["rules"]["l3_pct"] == "70.00"

    res = client.post(f"/api/offerings/{oid}/compute", headers=h).json()
    assert res["computed"] and [c["co_number"] for c in res["cos"]] == [1, 2]
    assert all(c["students"] == 2 and c["level"] in (0, 1, 2, 3) for c in res["cos"])
    assert [p["code"] for p in res["pos"]] == ["PO1", "PO2"] and len(res["map"]) == 3

    st = client.get(f"/api/offerings/{oid}/students", headers=h).json()
    row = st["rows"][0]
    cie1 = row["cie"]["1"]                                  # marks out of quiz + test maximum, not a %
    assert float(cie1["got"]) <= float(cie1["max"]) and cie1["pct"] == "84.00"
    assert float(cie1["got"]) / float(cie1["max"]) == 0.84
    assert row["cie"]["2"] is None and row["cie"]["3"] is None and row["see"] == "78.00"
    assert row["dropped_cies"] == [] and row["el"] is None
    detail = client.get(f"/api/offerings/{oid}/students/1RV26IS002", headers=h).json()
    assert [c["co_number"] for c in detail["cos"]] == [1, 2] and not detail["cos"][0]["met"]
    assert detail["cos"][1]["missed_questions"][0] == {"paper": "SEE", "q_no": "Q2", "got": "12.00", "max": "50.00"}
    assert client.get(f"/api/offerings/{oid}/students/1RV26IS009", headers=h).status_code == 404

    wi = client.post(f"/api/offerings/{oid}/whatif", headers=h,
                     json={"target_pct": 30, "l3_pct": 70, "l2_pct": 60, "l1_pct": 50}).json()
    # Target 30 %: both students reach CO1; only one reaches CO2 (50 % of the class -> level 1).
    assert [(c["official_level"], c["whatif_level"]) for c in wi["cos"]] == [(1, 3), (1, 1)]
    assert client.post(f"/api/offerings/{oid}/whatif", headers=h,
                       json={"target_pct": 30, "l3_pct": 50, "l2_pct": 60, "l1_pct": 50}).status_code == 400

    r = client.post(f"/api/offerings/{oid}/sittings/see/unlock", headers=h, json={"reason": "oops"})
    assert r.status_code == 400
    r = client.post(f"/api/offerings/{oid}/sittings/see/unlock", headers=h, json={"reason": "Wrong mark for 1RV26IS002"})
    assert r.status_code == 200 and r.json()["status"] == "saved"
    assert client.get(f"/api/offerings/{oid}/results", headers=h).json()["computed"] is False
    assert client.post(f"/api/offerings/{oid}/compute", headers=h).status_code == 409


def test_locked_marks_are_refused_with_a_plain_message(client, h, new_class):
    finish_term(client, h, new_class)
    r = client.put(f"/api/offerings/{new_class}/sittings/cie1/marks", headers=h,
                   json=[{"usn": "1RV26IS001", "q_no": "Q1", "marks": "4"}])
    assert r.status_code == 409
    assert r.json() == {"detail": "These marks are locked. Unlock them (with a reason) to make a change."}
    r = client.post(f"/api/offerings/{new_class}/students", headers=h, json={"text": "1RV26IS005, Late"})
    assert r.status_code == 409 and "unlock" in r.json()["detail"]


def test_el_save_lock_unlock(client, h, new_class):
    oid = new_class
    r = client.put(f"/api/offerings/{oid}/el", headers=h, json={"el_max": 25, "rows": [
        {"usn": "1RV26IS001", "marks": "21"}, {"usn": "1RV26IS002", "marks": "30"}]})
    assert r.status_code == 400 and r.json()["errors"][0]["usn"] == "1RV26IS002"
    assert client.post(f"/api/offerings/{oid}/el/lock", headers=h).status_code == 409      # nothing entered yet
    el = client.put(f"/api/offerings/{oid}/el", headers=h, json={"el_max": 25, "rows": [
        {"usn": "1RV26IS001", "marks": "21"}, {"usn": "1RV26IS002", "absent": True}]}).json()
    assert el["el_max"] == "25.00" and [r["marks"] for r in el["rows"]] == ["21.00", None]
    assert client.post(f"/api/offerings/{oid}/el/lock", headers=h).json()["locked"]
    assert client.put(f"/api/offerings/{oid}/el", headers=h, json={"rows": [{"usn": "1RV26IS001", "marks": 5}]}).status_code == 409
    assert client.post(f"/api/offerings/{oid}/el/unlock", headers=h, json={"reason": "Project re-marked"}).json()["locked"] is False
    assert client.get(f"/api/offerings/{oid}", headers=h).json()["steps"]["el"] == "saved"


def test_course_file_pdf(client, h, new_class):
    assert client.get(f"/api/offerings/{new_class}/course-file.pdf", headers=h).status_code == 409
    finish_term(client, h, new_class)
    client.post(f"/api/offerings/{new_class}/compute", headers=h)
    r = client.get(f"/api/offerings/{new_class}/course-file.pdf", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 5000


def test_results_name_a_likely_cause_for_a_co_below_target(client, h, db):
    plant_upstream_cause(db)
    res = client.post("/api/offerings/1/compute", headers=h).json()
    co3 = res["cos"][2]
    assert (co3["level"], co3["met"]) == (0, False)
    assert [(c["course_code"], c["co_number"], c["rank"]) for c in co3["likely_causes"]] == [("UP101", 2, 1)]
    assert res["cos"][0]["likely_causes"] == []


# ---------------------------------------------------------------- another teacher's classes

def test_another_teacher_gets_nothing(client, h, new_class):
    other = login(client, "fac_b")
    assert client.get("/api/offerings", headers=other).json() == []
    for path in (f"/api/offerings/{new_class}", f"/api/offerings/{new_class}/setup",
                 f"/api/offerings/{new_class}/sittings/cie1", "/api/offerings/1/results", "/api/offerings/1/students"):
        assert client.get(path, headers=other).status_code == 404, path
    assert client.post("/api/offerings/1/compute", headers=other).status_code == 404
    assert save(client, other, new_class, "cie1", CIE1, []).status_code == 404


def test_delete_only_an_empty_class(client, h, new_class):
    assert client.delete("/api/offerings/1", headers=h).status_code == 409
    assert client.delete(f"/api/offerings/{new_class}", headers=h).status_code == 204
    assert client.get(f"/api/offerings/{new_class}", headers=h).status_code == 404
