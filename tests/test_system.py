"""How the system works: the activity feed (what the database did for each action, and what it
refused), the schema, the rules and the audit chain check."""

import pytest

from tests.conftest import add_offering, add_paper, add_students, login


@pytest.fixture
def h(client):
    return login(client, "fac_a")


@pytest.fixture
def open_cie(db):
    """Offering 2 of faculty 1 with two students and CIE 1 saved but not locked."""
    add_offering(db, 2)
    students = add_students(db, 2, 2)
    quiz, q = add_paper(db, 2, "QUIZ", 1, [("Q1", 5, 1), ("Q2", 5, 2)])
    db.execute("INSERT INTO student_question_mark (enrollment_id, question_id, marks_obtained, is_absent) "
               "SELECT e, q, 3, false FROM unnest(%s::int[]) e, unnest(%s::int[]) q",
               ([e for _, e in students], list(q.values())))
    return {"usn": students[0][0], "quiz": quiz}


def steps(entry, kind):
    return {(s["name"], s["table"]) for s in entry["steps"] if s["kind"] == kind}


def test_a_mark_correction_shows_its_triggers_and_row_changes(client, h, open_cie):
    r = client.put("/api/offerings/2/sittings/cie1/marks", headers=h, json=[{"usn": open_cie["usn"], "q_no": "Q1", "marks": "4"}])
    assert r.status_code == 200, r.text
    entry = client.get("/api/system/activity?limit=5", headers=h).json()[0]
    assert entry["action"] == "Corrected CIE 1 marks (1 change)"
    assert {("mark_guard", "student_question_mark"), ("evaluation_sync", "student_question_mark")} <= steps(entry, "trigger")
    changes = {(c["table"], c["op"]): c for c in entry["changes"]}
    mark = changes[("student_question_mark", "UPDATE")]
    assert mark["rows"] == 1 and mark["sample"]["before"]["marks_obtained"] == 3 and mark["sample"]["after"]["marks_obtained"] == 4
    assert changes[("evaluation", "UPDATE")]["sample"]["after"]["quiz_marks"] == 7


def test_a_refused_edit_of_a_locked_mark_is_recorded(client, h, open_cie):
    assert client.post("/api/offerings/2/sittings/cie1/lock", headers=h).status_code == 200
    r = client.put("/api/offerings/2/sittings/cie1/marks", headers=h, json=[{"usn": open_cie["usn"], "q_no": "Q1", "marks": "4"}])
    assert r.status_code == 409
    feed = client.get("/api/system/activity", headers=h).json()
    refused, locked = feed[0], feed[1]
    assert refused["action"] == "Corrected CIE 1 marks (1 change)" and refused["changes"][0]["op"] == "DENIED"
    rejected = [s for s in refused["steps"] if s["kind"] == "rejected"]
    assert rejected[0]["name"] == "mark_guard" and rejected[0]["detail"]["sqlstate"] == "CP001"
    assert locked["action"] == "Locked CIE 1" and ("assessment_lock", "assessment") in steps(locked, "trigger")


def test_unlock_and_compute_are_labelled(client, h, open_cie):
    client.post("/api/offerings/1/compute", headers=h)
    client.post("/api/offerings/1/sittings/see/unlock", headers=h, json={"reason": "Wrong mark for 1RV25WX017"})
    feed = client.get("/api/system/activity", headers=h).json()
    assert [e["action"] for e in feed[:2]] == ["Unlocked SEE: Wrong mark for 1RV25WX017", "Computed attainment"]
    assert ("sp_compute_attainment", "") in steps(feed[1], "procedure")
    assert {c["table"] for c in feed[0]["changes"]} >= {"unlock_log", "assessment", "co_attainment"}


def test_each_teacher_sees_only_their_own_activity(client, h, open_cie):
    client.post("/api/offerings/2/sittings/cie1/lock", headers=h)
    assert client.get("/api/system/activity", headers=login(client, "fac_b")).json() == []


def test_schema_lists_every_table_with_its_group(client, h):
    schema = client.get("/api/system/schema", headers=h).json()
    tables = {t["name"]: t for t in schema["tables"]}
    assert len(tables) == 31 and tables["evaluation"]["group"] == "marks"
    assert tables["enrollment"]["rows"] >= 0
    usn = next(c for c in tables["enrollment"]["columns"] if c["name"] == "usn")
    assert usn["fk"] == "student.usn" and not usn["pk"] and not usn["nullable"]
    rel = {(r["from"], r["to"]): r["cardinality"] for r in schema["relationships"]}
    assert rel[("enrollment.offering_id", "course_offering.offering_id")] == "many-to-one"
    assert rel[("app_user.faculty_id", "faculty.faculty_id")] == "one-to-one"


def test_triggers_have_a_purpose(client, h):
    rules = {t["name"]: t for t in client.get("/api/system/triggers", headers=h).json()}
    assert rules["mark_guard"]["table"] == "student_question_mark"
    assert (rules["mark_guard"]["timing"], rules["mark_guard"]["events"]) == ("BEFORE ROW", "INSERT OR UPDATE OR DELETE")
    assert rules["audit_row"]["table"].endswith("tables") and rules["sp_compute_attainment"]["events"] == "CALL"
    assert all(t["purpose"] for t in rules.values())


def test_audit_check_moves_pending_changes_and_verifies(client, h, mongo):
    first = client.get("/api/system/audit", headers=h).json()
    assert first["ok"] and first["pending"] == 0 and first["checked"] == first["head"]["seq"] > 0
    mongo.audit_log.update_one({"seq": 2}, {"$set": {"user": "someone-else"}})
    broken = client.get("/api/system/audit", headers=h).json()
    assert not broken["ok"] and broken["first_bad_seq"] == 2
