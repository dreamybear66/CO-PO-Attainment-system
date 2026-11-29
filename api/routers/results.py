"""Step 6: compute and read CO / PO attainment, try a what-if; step 8: the course file."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from api import db
from api.auth import current_user, database
from api.db import User
from api.reply import reply
from api.services import course_file, offerings, results, whatif

router = APIRouter(prefix="/api/offerings/{offering_id}")


class WhatIfIn(BaseModel):
    target_pct: Decimal = Field(ge=0, le=100)
    l3_pct: Decimal = Field(ge=0, le=100)
    l2_pct: Decimal = Field(ge=0, le=100)
    l1_pct: Decimal = Field(ge=0, le=100)


@router.post("/compute")
def compute(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.change(user, dbname, "Computed attainment", table="co_attainment",
                   key={"offering_id": offering_id}) as conn:
        offerings.own(conn, offering_id)
        results.compute(conn, offering_id)
        return reply(results.results(conn, offering_id))


@router.get("/results")
def get_results(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
        return reply(results.results(conn, offering_id))


@router.post("/whatif")
def run_whatif(offering_id: int, body: WhatIfIn, user: User = Depends(current_user), dbname=Depends(database)):
    whatif.check(body.target_pct, body.l3_pct, body.l2_pct, body.l1_pct)
    action = (f"Tried a what-if: target {body.target_pct}%, levels {body.l3_pct}/{body.l2_pct}/{body.l1_pct}%")
    with db.change(user, dbname, action, table="whatif_scenario", key={"offering_id": offering_id}) as conn:
        offerings.own(conn, offering_id)
        scenario_id = whatif.run(conn, offering_id, user.faculty_id, body.target_pct, body.l3_pct, body.l2_pct,
                                 body.l1_pct)
        return reply(whatif.compare(conn, offering_id, scenario_id))


@router.get("/course-file.pdf")
def course_file_pdf(offering_id: int, user: User = Depends(current_user), dbname=Depends(database)):
    with db.session(user, dbname) as conn:
        offerings.own(conn, offering_id)
        try:
            data = course_file.gather(conn, offering_id)
        except course_file.NoResults as exc:
            raise HTTPException(409, str(exc)) from None
    pdf = course_file.render(data)
    h = data["head"]
    name = f"{h['code']}-{h['academic_year']}-{h['term']}-{h['section']}-course-file.pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
