"""Steps 2-5: CIE 1, CIE 2, CIE 3 and the SEE. Scan (OCR suggests), review, save, lock, unlock,
and small corrections in the register."""

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from api import db
from api.auth import current_user, database
from api.db import User
from api.ocr import reader
from api.reply import reply
from api.services import marks as mk
from api.services import offerings, questions, scan
from api.services import sittings as svc
from api.services import students as student_svc

router = APIRouter(prefix="/api/offerings/{offering_id}/sittings/{sitting}")
MAX_BYTES = 40 * 1024 * 1024
Sitting = Literal["cie1", "cie2", "cie3", "see"]
Cell = Decimal | int | float | str | None


class QuestionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    q_no: str = Field(pattern=r"^Q\d{1,2}[a-z]?$")
    max_marks: Decimal = Field(gt=0, le=100)
    co_number: int | None = Field(default=None, ge=1, le=9)
    cos: list[int] | None = Field(default=None, min_length=1, max_length=6)
    bloom_level: int | None = Field(default=None, ge=1, le=6)

    @model_validator(mode="after")
    def tagged(self):
        if not self.cos and self.co_number is None:
            raise ValueError(f"{self.q_no} needs a CO")
        return self

    def question(self) -> questions.Question:
        cos = tuple(dict.fromkeys(self.cos or [self.co_number]))
        return questions.Question(self.q_no, self.max_marks, cos, self.bloom_level)


class PartIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: Literal["QUIZ", "TEST", "SEE"]
    questions: list[QuestionIn] = Field(min_length=1, max_length=40)


class PaperIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    parts: list[PartIn] = Field(min_length=1, max_length=2)


class SheetIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    usn: str = Field(max_length=20)
    marks: dict[str, Cell] = Field(default_factory=dict, max_length=40)
    absent: bool = False


class SaveIn(BaseModel):
    paper: PaperIn
    sheets: list[SheetIn] = Field(max_length=reader.MAX_PAGES)


class CellIn(BaseModel):
    usn: str = Field(max_length=20)
    q_no: str = Field(max_length=5)
    marks: Cell = None
    absent: bool = False


class UnlockIn(BaseModel):
    reason: str = Field(max_length=500)


def problems_reply(exc: mk.MarkProblems) -> JSONResponse:
    return JSONResponse({"detail": f"{len(exc.problems)} problem(s) in the marks; nothing was saved.",
                         "errors": exc.problems}, status_code=400)


def reason_of(body: UnlockIn) -> str:
    reason = " ".join(body.reason.split())
    if len(reason) < 5:
        raise HTTPException(400, "Please give a reason (at least 5 characters) for unlocking.")
    return reason


@router.get("")
def get_sitting(offering_id: int, sitting: Sitting, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
        return reply(svc.view(conn, offering_id, sitting))


@router.post("/scan")
def scan_sitting(offering_id: int, sitting: Sitting, file: UploadFile = File(...),
                 user: User = Depends(current_user), dbname=Depends(database)):
    """OCR suggestion only; nothing is saved. A plain def: OCR takes seconds, so it runs in the
    threadpool and does not hold up other requests."""
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(400, f"The PDF is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    with db.session(user, dbname) as conn:
        offering = offerings.own(conn, offering_id)
        papers = svc.papers(conn, offering_id, sitting)
        if papers and all(p["locked"] for p in papers):
            raise HTTPException(409, f"{svc.label(sitting)} is locked. Unlock it (with a reason) before scanning again.")
        course_cos = set(svc.course_cos(conn, offering["course_id"]))
        enrolled = sorted(mk.students(conn, offering_id))
        threshold = float(svc.review_confidence(conn, offering_id) or reader.DEFAULT_REVIEW_CONFIDENCE)
    try:                                       # OCR runs outside the transaction
        raw = reader.read_pdf(data, fallback=scan.fallback(papers))
        return reply(scan.suggest(raw, sitting, course_cos, enrolled, threshold, offering["code"]))
    except (reader.OcrError, scan.ScanError) as exc:
        raise HTTPException(400, str(exc)) from None


@router.post("/save")
def save_sitting(offering_id: int, sitting: Sitting, body: SaveIn, user: User = Depends(current_user),
                 dbname=Depends(database)):
    parts = [svc.Part(p.type, [q.question() for q in p.questions]) for p in body.paper.parts]
    sheets = [svc.Sheet(s.usn, s.marks, s.absent) for s in body.sheets]
    names = " + ".join(svc.kinds(sitting)[p.type] for p in parts if p.type in svc.kinds(sitting))
    action = f"Saved {svc.label(sitting)} marks" + (f" ({names})" if sitting != "see" else "")
    try:
        with db.change(user, dbname, action, table="student_question_mark",
                       key={"offering_id": offering_id, "sitting": sitting},
                       detail={"sheets": len(sheets)}) as conn:
            offering = offerings.own(conn, offering_id)
            svc.save(conn, offering, sitting, parts, sheets)
            return reply(svc.view(conn, offering_id, sitting))
    except mk.MarkProblems as exc:
        return problems_reply(exc)


@router.put("/marks")
def correct_marks(offering_id: int, sitting: Sitting, body: list[CellIn], user: User = Depends(current_user),
                  dbname=Depends(database)):
    if not body or len(body) > 2000:
        raise HTTPException(400, "Send between 1 and 2000 corrections at once.")
    action = f"Corrected {svc.label(sitting)} marks ({len(body)} change{'s' if len(body) != 1 else ''})"
    key = {"offering_id": offering_id, "usn": body[0].usn.upper(), "q_no": body[0].q_no}
    try:
        with db.change(user, dbname, action, table="student_question_mark", key=key) as conn:
            offerings.own(conn, offering_id)
            svc.correct(conn, offering_id, sitting, [c.model_dump() for c in body])
            return reply(svc.view(conn, offering_id, sitting))
    except mk.MarkProblems as exc:
        return problems_reply(exc)


@router.post("/lock")
def lock_sitting(offering_id: int, sitting: Sitting, background: BackgroundTasks,
                 user: User = Depends(current_user), dbname=Depends(database)):
    with db.change(user, dbname, f"Locked {svc.label(sitting)}", table="assessment",
                   key={"offering_id": offering_id, "sitting": sitting}) as conn:
        offerings.own(conn, offering_id)
        changed = svc.lock(conn, offering_id, sitting)
        view = svc.view(conn, offering_id, sitting)
    if changed and sitting != "see":            # a newly locked CIE refreshes the early warning (best effort)
        background.add_task(student_svc.refresh_after_lock, user, dbname, offering_id)
    return reply(view)


@router.post("/unlock")
def unlock_sitting(offering_id: int, sitting: Sitting, body: UnlockIn, user: User = Depends(current_user),
                   dbname=Depends(database)):
    reason = reason_of(body)
    with db.change(user, dbname, f"Unlocked {svc.label(sitting)}: {reason}", table="assessment",
                   key={"offering_id": offering_id, "sitting": sitting}) as conn:
        offerings.own(conn, offering_id)
        svc.unlock(conn, offering_id, sitting, reason, user.faculty_id)
        return reply(svc.view(conn, offering_id, sitting))
