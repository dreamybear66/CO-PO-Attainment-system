"""Answer-sheet OCR: reading the question paper and cover pages (api/ocr), and the sittings
endpoints that turn a scan into a suggestion and save what the teacher confirms.

Most API tests replace the PDF reader with a fixed reading. The real-scan test reads a synthetic
PDF (datagen/ocr_samples.py) and needs Tesseract and the trained digit model
(python -m scripts.train_digits); it is skipped when either is missing.
"""

import shutil
from pathlib import Path

import numpy as np
import pytest

from api import config
from api.ocr import digits, paper, reader
from tests.conftest import login

needs_ocr = pytest.mark.skipif(
    not digits.MODEL_PATH.exists()
    or not (Path(config.tesseract_cmd()).exists() or shutil.which(config.tesseract_cmd())),
    reason="needs Tesseract and models/digits.joblib (python -m scripts.train_digits)")


# ---------------------------------------------------------------- reading the question paper

def test_question_lines_are_read_through_ocr_confusions():
    text = """RV College of Engineering, Bengaluru
    IS243 Database Management Systems
    CIE Test 1    Max. marks: 50
    Q.No Question Marks CO BL
    Qi Explain the three-schema architecture 10 coli L2
    Q2 Normalise the relation to BCNF 15 Cco2 L3
    Q3 Write SQL for the given queries 10 C02,CO03 L3
    Q4 Compare B+ tree and hash indexes 15 CO4 1
    Q5 Define a candidate key 2 cot L1"""
    r = paper.parse(text)
    assert r["paper_max"] == 50
    assert [(q["q_no"], q["max_marks"], q["cos"], q["bloom"]) for q in r["questions"]] == [
        ("Q1", 10, [1], 2), ("Q2", 15, [2], 3), ("Q3", 10, [2, 3], 3), ("Q4", 15, [4], 1), ("Q5", 2, [1], 1)]
    assert r["warnings"] == []


def test_bloom_field_read_as_lt_is_level_one():
    # Read on its own, a Bloom field Tesseract garbled as "14" in the full line comes back as "Lt".
    q = paper.parse("Q8 Write SQL for the given queries 10 CO5 Lt")["questions"][0]
    assert (q["q_no"], q["max_marks"], q["cos"], q["bloom"]) == ("Q8", 10, [5], 1)
    assert paper.BLOOM_WORD.match("Lt") and paper.BLOOM_WORD.match("L4") and not paper.BLOOM_WORD.match("14")


def test_question_paper_of_another_course_is_refused():
    # A Software Engineering CIE uploaded to a DBMS class must not be saved as DBMS marks.
    from api.services.scan import ScanError, check_course
    heading = "RV College of Engineering, Bengaluru\nDepartment of ISE\nIS354TA Software Engineering\nCIE 1 Max. marks: 60"
    with pytest.raises(ScanError, match="IS354TA.*IS352IA"):
        check_course(heading, "IS352IA")
    check_course(heading.replace("IS354TA", "IS352IA"), "IS352IA")      # its own course passes
    check_course(heading.replace("IS354TA", "IS352lA"), "IS352IA")      # OCR reading I as l still matches
    check_course("CIE 1 Max. marks: 60", "IS352IA")                     # no code printed: nothing to check


def test_part_headings_tag_each_question_through_ocr_noise():
    text = """IS243 Database Management Systems
    CIE 1    Max. marks: 60
    PartA — Quiz
    Q1 Define a candidate key 2 CO1 L1
    Q2 Name two isolation levels 2 CO2 L1
    Part 8: Test
    Q3 Normalise the relation to BCNF 10 CO2 L3
    Q4 Write SQL for the given queries 10 CO3 L3"""
    r = paper.parse(text)
    assert [(q["q_no"], q["part"]) for q in r["questions"]] == [("Q1", "A"), ("Q2", "A"), ("Q3", "B"), ("Q4", "B")]
    assert r["paper_max"] == 60 and r["warnings"] == []
    for heading in ("Part A - Quiz", "Part A: Quiz", "PART - A", "part a quiz"):
        assert paper.parse(f"{heading}\nQ1 Define 2 CO1 L1")["questions"][0]["part"] == "A", heading
    # A paper with no headings (an SEE) leaves the part open.
    assert paper.parse("Q1 Explain 10 CO1 L2")["questions"][0]["part"] is None


def test_unreadable_question_line_is_reported_not_dropped():
    r = paper.parse("Q1 Explain 10 CO1 L2\nQ2 smudged line with no codes\nQ1 again 5 CO2 L1")
    assert [q["q_no"] for q in r["questions"]] == ["Q1"]
    assert any("Q2 smudged" in w for w in r["warnings"])
    assert any("more than once" in w for w in r["warnings"])
    # A stray mark that turns Q10 into Q1i0 (110, beyond the cover page) gives back the expected Q10;
    # a plausible number is kept as read.
    lines = "\n".join(f"Q{i} Explain {i} 5 CO1 L2" for i in range(1, 10))
    r = paper.parse(lines + "\nQ1i0 Compare indexes 5 CO4 L2\nQ12 Trace the log 5 CO2 L3")
    assert [q["q_no"] for q in r["questions"]][-2:] == ["Q10", "Q12"]


# ---------------------------------------------------------------- cover-page layout

def test_cover_page_has_twenty_rows_that_fit_on_a4_without_overlapping():
    from api.ocr import layout
    assert layout.MAX_QUESTIONS == 20
    rows = [layout.mark_boxes(i) for i in range(layout.MAX_QUESTIONS)]
    boxes = [*layout.USN_YEAR, *layout.USN_ROLL, *(b for r in rows for b in r), *layout.TOTAL]
    top = layout.FIDUCIALS["tl"][1] + layout.FIDUCIAL
    bottom = layout.FIDUCIALS["bl"][1]
    for b in boxes:                       # inside the corner squares, so alignment covers them
        assert layout.FIDUCIALS["tl"][0] + layout.FIDUCIAL < b.x and b.x + b.w < layout.FIDUCIALS["tr"][0]
        assert top < b.y and b.y + b.h < bottom
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a.x + a.w <= b.x or b.x + b.w <= a.x or a.y + a.h <= b.y or b.y + b.h <= a.y, (a, b)
    # Q1-Q10 down the left column, Q11-Q20 down the right; the total sits below both.
    assert rows[0][0].x == rows[9][0].x < rows[10][0].x == rows[19][0].x
    assert rows[0][0].y == rows[10][0].y and rows[9][0].y == rows[19][0].y
    assert layout.TOTAL[0].y > rows[9][0].y + layout.BOX_H
    assert layout.USN_YEAR[0].y + layout.BOX_H < rows[0][0].y


# ---------------------------------------------------------------- choosing values

def onehot(d, p=0.9):
    v = np.full(10, (1 - p) / 9)
    v[d] = p
    return v


def test_mark_is_chosen_within_the_question_maximum():
    # The units box looks most like 9 but a little like 4; the question is out of 5, so 4 wins.
    units = np.full(10, 0.01)
    units[9], units[4] = 0.6, 0.3
    assert digits.best_number([None, units], 5)[0] == 4
    assert digits.best_number([None, units], 10)[0] == 9


def test_blank_boxes_mean_nothing_written_and_a_blank_tens_box_means_one_digit():
    assert digits.best_number([None, None], 10) == (None, 1.0)
    value, confidence = digits.best_number([None, onehot(7)], 10)
    assert value == 7 and confidence > 0.85
    assert digits.best_number([onehot(1), onehot(0)], 15)[0] == 10


def test_usn_is_chosen_among_enrolled_students():
    # Boxes read 2,5 / 0,0,7 but the 7 is unsure between 7 and 1; only ...001 is enrolled.
    roll = np.full(10, 0.01)
    roll[7], roll[1] = 0.55, 0.4
    probas = [onehot(2), onehot(5), onehot(0), onehot(0), roll]
    i, conf = digits.best_of(probas, ["25001", "25010"])
    assert i == 0 and conf > 0.9


# ---------------------------------------------------------------- reading whole sheets

def fake_raw(n_paper_questions=3, rows=None, aligned=True, part=lambda i: "A" if i <= 5 else "B"):
    """What reader.read_pdf returns, without a PDF: every mark row reads as `rows[i]` (units digit)."""
    rows = rows or [1, 2, 3, 4, 5, 6, 7, 8, 9, 0] * 2
    sheet = {"page": 2, "aligned": aligned, "image": "x"}
    if aligned:
        sheet |= {"usn": {"probas": [onehot(2), onehot(5), onehot(0), onehot(0), onehot(1)], "image": "u"},
                  "marks": {i: {"probas": [None, onehot(v)], "image": f"r{i}"} for i, v in enumerate(rows)},
                  "total": {"probas": [None, None, None], "image": "t"}}
    qs = [{"q_no": f"Q{i}", "text": "", "max_marks": 9, "cos": [1], "bloom": 2, "part": part(i)}
          for i in range(1, n_paper_questions + 1)]
    return {"paper": {"questions": qs, "paper_max": None, "warnings": []}, "sheets": [sheet]}


def test_marks_follow_question_numbers_not_list_position():
    from api.ocr import reader
    # Page 1's Q3 line could not be read: Q4 must still come from the Q4 row, not the Q3 row.
    qs = [{"q_no": "Q1", "max_marks": 9}, {"q_no": "Q2", "max_marks": 9}, {"q_no": "Q4", "max_marks": 9}]
    r = reader.review(fake_raw(), qs, ["1RV25WX001"], 0.9)
    assert [(m["q_no"], m["value"]) for m in r["sheets"][0]["marks"]] == [("Q1", 1), ("Q2", 2), ("Q4", 4)]


def test_an_unreadable_page_gets_one_empty_input_per_question():
    from api.ocr import reader
    qs = [{"q_no": "Q1", "max_marks": 9}, {"q_no": "Q2", "max_marks": 9}]
    s = reader.review(fake_raw(aligned=False), qs, ["1RV25WX001"], 0.9)["sheets"][0]
    assert s["check"] and [(m["q_no"], m["value"], m["check"]) for m in s["marks"]] == [("Q1", None, True), ("Q2", None, True)]


# ---------------------------------------------------------------- scan -> review -> save through the API

@pytest.fixture
def h(client):
    return login(client, "fac_a")


def scan(client, h, data, sitting="cie1", offering=1):
    return client.post(f"/api/offerings/{offering}/sittings/{sitting}/scan", headers=h,
                       files={"file": ("s.pdf", data, "application/pdf")})


def save_body(suggestion):
    """What the review screen sends after the teacher confirms everything as read."""
    return {"paper": suggestion["paper"],
            "sheets": [{"usn": s["usn"], "marks": {q: m["value"] for q, m in s["marks"].items()}}
                       for s in suggestion["sheets"]]}


@pytest.fixture
def fake_pdf(monkeypatch):
    def use(raw):
        monkeypatch.setattr(reader, "read_pdf", lambda data, fallback=None: raw)
    return use


def test_suggestion_splits_the_paper_into_quiz_and_test(client, h, fake_pdf):
    fake_pdf(fake_raw(7))
    r = scan(client, h, b"%PDF")
    assert r.status_code == 200, r.text
    body = r.json()
    parts = body["paper"]["parts"]
    assert [(p["type"], [q["q_no"] for q in p["questions"]]) for p in parts] == [
        ("QUIZ", ["Q1", "Q2", "Q3", "Q4", "Q5"]), ("TEST", ["Q6", "Q7"])]
    q1 = parts[0]["questions"][0]
    assert (q1["max_marks"], q1["co_number"], q1["cos"], q1["bloom_level"], q1["confidence"]) == (9, 1, [1], 2, 0.95)
    sheet = body["sheets"][0]
    assert sheet["usn"] == "1RV25WX001" and sheet["marks"]["Q6"]["value"] == 6 and not sheet["absent"]
    assert len(body["absent"]) == 59 and any("59 student(s) have no sheet" in w for w in body["warnings"])


def test_saving_the_suggestion_creates_quiz_n_and_test_n(client, db, h, fake_pdf):
    fake_pdf(fake_raw(7))
    r = client.post("/api/offerings/1/sittings/cie3/save", headers=h, json=save_body(scan(client, h, b"%PDF", "cie3").json()))
    assert r.status_code == 200, r.text
    assert db.execute("SELECT name, type::text, cie_no, max_marks::int FROM assessment WHERE offering_id = 1 "
                      "AND cie_no IS NOT NULL ORDER BY type").fetchall() == [("Quiz 3", "QUIZ", 3, 45), ("Test 3", "TEST", 3, 18)]
    register = {row["usn"]: row for row in r.json()["register"]}
    one = register["1RV25WX001"]
    assert (one["quiz"], one["test"], one["marks"]["Q7"]) == ("15.00", "13.00", "7.00")
    assert register["1RV25WX002"]["absent"]                              # no sheet: absent
    assert client.post("/api/offerings/1/sittings/cie3/lock", headers=h).status_code == 200


def test_saving_again_keeps_marks_of_students_without_a_new_sheet(client, db, h, fake_pdf):
    fake_pdf(fake_raw(7))
    body = save_body(scan(client, h, b"%PDF").json())
    body["sheets"].append({"usn": "1RV25WX002", "marks": {f"Q{i}": "1" for i in range(1, 8)}})
    assert client.post("/api/offerings/1/sittings/cie1/save", headers=h, json=body).status_code == 200
    body["sheets"] = body["sheets"][:1]                                   # a second scan without 1RV25WX002
    r = client.post("/api/offerings/1/sittings/cie1/save", headers=h, json=body)
    assert {row["usn"]: row for row in r.json()["register"]}["1RV25WX002"]["quiz"] == "5.00"


def test_unreadable_or_locked_scans_are_refused(client, db, h, fake_pdf):
    assert scan(client, h, b"not a pdf").status_code == 400                # the real reader
    assert scan(client, h, b"%PDF", "see").status_code == 409             # the seed's SEE is locked
    assert scan(client, h, b"%PDF", "cie4").status_code == 400
    fake_pdf({"paper": {"questions": [], "paper_max": None, "warnings": []}, "sheets": []})
    r = scan(client, h, b"%PDF")
    assert r.status_code == 400 and "page 1" in r.json()["detail"]
    assert scan(client, login(client, "fac_b"), b"%PDF").status_code == 404


def test_questions_beyond_the_cover_page_and_missing_headings_are_reported(client, db, h, fake_pdf):
    fake_pdf(fake_raw(22, part=lambda i: None))
    db.execute("UPDATE attainment_config SET ocr_review_confidence = 0.55")
    body = scan(client, h, b"%PDF").json()
    assert [q["q_no"] for q in body["paper"]["parts"][0]["questions"]] == [f"Q{i}" for i in range(1, 21)]
    assert body["paper"]["parts"][0]["type"] == "TEST"
    assert any("Q21, Q22" in w for w in body["warnings"])
    assert any("'Part A - Quiz' or 'Part B - Test' heading" in w for w in body["warnings"])
    assert body["threshold"] == 0.55                                       # from the rule version, not .env


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    """A real synthetic scan: a CIE 1 paper (Part A quiz Q1-Q3, Part B test Q4-Q6) and 15 cover pages
    for the worked-example class (60 enrolled, so 45 have no sheet)."""
    samples = pytest.importorskip("datagen.ocr_samples")
    stems = getattr(samples, "STEMS", None) or ["Explain the idea"] * 6
    p = samples.Paper("WX101", "Worked Example", "CIE 1", 36,
                      [samples.Question(q, m, cos, bl, stems[i], part) for i, (q, m, cos, bl, part) in enumerate(PAPER)])
    usns = [f"1RV25WX{i:03d}" for i in range(1, 16)]
    key = samples.random_key(p, usns, np.random.default_rng(11), absent_share=0)
    out = samples.build_pdf(key, tmp_path_factory.mktemp("ocr") / "cie1.pdf", seed=11)
    return out.read_bytes(), key


PAPER = [("Q1", 2, [1], 1, "A"), ("Q2", 2, [2], 2, "A"), ("Q3", 2, [3], 1, "A"),
         ("Q4", 10, [1], 2, "B"), ("Q5", 10, [2], 3, "B"), ("Q6", 10, [2, 3], 4, "B")]


@needs_ocr
def test_a_real_scan_is_read_and_saved(client, db, h, scanned):
    data, key = scanned
    r = scan(client, h, data)
    assert r.status_code == 200, r.text
    body = r.json()
    got = [(q["q_no"], q["max_marks"], q["cos"], q["bloom_level"], p["type"])
           for p in body["paper"]["parts"] for q in p["questions"]]
    assert got == [(q, m, cos, bl, "QUIZ" if part == "A" else "TEST") for q, m, cos, bl, part in PAPER]
    assert len(body["sheets"]) == 15 and len(body["absent"]) == 45
    truth = {s.usn: s for s in key.sheets}
    right = 0
    for sheet in body["sheets"]:
        ok = sheet["usn"] in truth
        right += ok
        assert ok or sheet["check"], f"page {sheet['page']}: wrong USN not flagged"
        for q, m in sheet["marks"].items():
            good = ok and m["value"] == truth[sheet["usn"]].marks[q]
            assert good or m["check"] or sheet["check"], f"page {sheet['page']} {q}: wrong mark not flagged"
    assert right >= 14
    saved = client.post("/api/offerings/1/sittings/cie1/save", headers=h, json=save_body(body))
    assert saved.status_code == 200, saved.text
    assert client.post("/api/offerings/1/sittings/cie1/lock", headers=h).status_code == 200
