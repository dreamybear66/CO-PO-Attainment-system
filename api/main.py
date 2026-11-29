"""FastAPI application for faculty members (contract: docs/api.md).

  uvicorn api.main:app --reload            API on http://localhost:8000 (docs at /docs)
The built web app (web/dist) is served from the same origin when present.
"""

from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from api import config, db
from api.errors import database_error
from api.routers import account, el, offerings, results, setup, sittings, students, system


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    db.close_pools()


app = FastAPI(title="CO-PO Attainment Management System", lifespan=lifespan)
app.add_exception_handler(psycopg.Error, database_error)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"],
                   allow_headers=["*"])


def _field(loc) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path")]
    return " > ".join(parts)


@app.exception_handler(RequestValidationError)
async def bad_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    """400 with a plain sentence about the first problem (docs/api.md: errors are {"detail": ...})."""
    first = exc.errors()[0] if exc.errors() else {}
    where = _field(first.get("loc", ()))
    what = str(first.get("msg", "invalid value")).removeprefix("Value error, ")
    return JSONResponse({"detail": f"{where}: {what}" if where else what}, status_code=400)


for r in (account, offerings, setup, sittings, el, results, students, system):
    app.include_router(r.router)

DIST = config.ROOT / "web" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    ROOT_DIST = DIST.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        """A file of the built app, or index.html for client-side routes. The path is resolved
        and must stay inside web/dist: '..' segments or an absolute path (C:/...) never reach
        other files. An unknown /api/ path is a 404, not the app's page."""
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")
        target = (ROOT_DIST / path).resolve()
        if path and target.is_relative_to(ROOT_DIST) and target.is_file():
            return FileResponse(target)
        return FileResponse(ROOT_DIST / "index.html")
