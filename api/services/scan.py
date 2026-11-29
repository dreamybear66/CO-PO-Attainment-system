"""Turn what OCR read from a sitting's PDF into a suggestion for the review screen.

Page 1 is the question paper (on a CIE paper, Part A is the quiz and Part B the test); every later
page is one student's cover page with the examiner's marks. Nothing here is saved: the teacher
corrects the suggestion and sends it back to `save`. Questions keep the paper's numbers, which are
also the rows of the cover page.
"""

import re

from api.ocr import layout, reader

PART_TYPE = {"A": "QUIZ", "B": "TEST"}
CLEAN, UNSURE = 0.95, 0.5          # a question line read cleanly / one with a problem to check
COURSE_CODE = re.compile(r"\b[A-Z]{2}\d{3}[A-Z0-9]{1,3}\b")   # IS352IA, MA231TC, ...
HEADER_LINES = 6                    # the course code is printed in the paper's heading


class ScanError(ValueError):
    """The PDF cannot give a suggestion; the message says why."""


def _plain(code: str) -> str:
    """A course code with the letters OCR confuses with digits folded together (O/0, I/l/1, S/5)."""
    return code.upper().translate(str.maketrans("OILS", "0115"))


def check_course(text: str | None, code: str) -> None:
    """Refuse a question paper printed for another course (for example the Software Engineering
    CIE uploaded to a DBMS class). Silent when page 1 shows no course code at all."""
    header = "\n".join((text or "").splitlines()[:HEADER_LINES]).upper()
    found = COURSE_CODE.findall(header)
    if not found or any(_plain(f) == _plain(code) for f in found):
        return
    raise ScanError(f"This question paper is for {found[0]}, but this class is {code}. "
                    "Check that you picked the right PDF.")


def fallback(papers: list[dict]) -> list[dict]:
    """The saved questions of the sitting, used when page 1 cannot be read at all."""
    return [{"q_no": q["q_no"], "text": "", "max_marks": int(q["max_marks"]),
             "cos": [c["co_number"] for c in q["cos"]] or [1], "bloom": q["bloom_level"],
             "part": "A" if p["type"] == "QUIZ" else "B"} for p in papers for q in p["questions"]]


def _questions(paper: dict, warnings: list[str]) -> list[dict]:
    questions = paper["questions"]
    beyond = [q["q_no"] for q in questions if reader.cover_row(q) is None]
    if beyond:
        warnings.append(f"The cover page has rows for Q1-Q{layout.MAX_QUESTIONS} only, so {', '.join(beyond)} "
                        "cannot be read from the sheets.")
    questions = [q for q in questions if reader.cover_row(q) is not None]
    if not questions:
        raise ScanError("No question lines could be read on page 1. Check that page 1 is the question paper.")
    return questions


def _part_of(q: dict, sitting: str) -> str:
    return "SEE" if sitting == "see" else PART_TYPE.get(q["part"], "TEST")


def _question(q: dict, course_cos: set[int]) -> dict:
    problems = [f"CO{c} is not a course outcome of this course" for c in q["cos"] if c not in course_cos]
    if not 0 < q["max_marks"] <= 99:
        problems.append("Max marks must be 1 to 99 to fit the two mark boxes")
    return {"q_no": q["q_no"], "max_marks": q["max_marks"], "co_number": q["cos"][0], "cos": q["cos"],
            "bloom_level": q["bloom"], "confidence": UNSURE if problems else CLEAN, "problems": problems}


def _parts(questions: list[dict], sitting: str, course_cos: set[int], warnings: list[str]) -> list[dict]:
    if sitting == "see" and any(q["part"] == "A" for q in questions):
        warnings.append("The SEE paper has a Part A heading; the SEE has no quiz, so every question counts in the SEE.")
    if sitting != "see" and any(q["part"] is None for q in questions):
        warnings.append("Some questions are not under a 'Part A - Quiz' or 'Part B - Test' heading; they are put "
                        "in the test. Check each question's part.")
    order = ["QUIZ", "TEST", "SEE"]
    parts: dict[str, list[dict]] = {}
    for q in questions:
        parts.setdefault(_part_of(q, sitting), []).append(_question(q, course_cos))
    return [{"type": t, "questions": parts[t]} for t in order if t in parts]


def _sheet(item: dict) -> dict:
    return {"page": item["page"], "usn": item["usn"], "usn_confidence": item["usn_confidence"],
            "usn_image": item.get("usn_image"),
            "marks": {m["q_no"]: {"value": m["value"], "confidence": m["confidence"], "check": m["check"],
                                  "image": m["image"]} for m in item["marks"]},
            "absent": False, "check": item["check"], "problems": item["problems"]}


def suggest(raw: dict, sitting: str, course_cos: set[int], enrolled: list[str], threshold: float,
            course_code: str | None = None) -> dict:
    paper = raw["paper"]
    if course_code:
        check_course(paper.get("header"), course_code)
    warnings = list(paper["warnings"])
    questions = _questions(paper, warnings)
    total = sum(q["max_marks"] for q in questions)
    if paper["paper_max"] is not None and paper["paper_max"] != total:
        warnings.append(f"Page 1 says max. marks {paper['paper_max']}; the questions add up to {total}.")
    parts = _parts(questions, sitting, course_cos, warnings)
    review = reader.review(raw, questions, enrolled, threshold)
    if review["absent"]:
        warnings.append(f"{len(review['absent'])} student(s) have no sheet; they are saved as absent (AB) unless "
                        "they already have marks.")
    return {"paper": {"parts": parts, "paper_max": paper["paper_max"]},
            "sheets": [_sheet(s) for s in review["sheets"]], "absent": review["absent"],
            "warnings": warnings, "threshold": threshold}
