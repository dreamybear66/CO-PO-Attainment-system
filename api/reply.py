"""JSON replies as docs/api.md describes them: PostgreSQL numeric values as strings ("72.50"), so
no mark or percentage is rounded through a binary float on its way to the screen.

FastAPI's own encoder turns Decimal into float, so routes return `reply(...)`, a ready Response.
"""

import json
from datetime import date, datetime
from decimal import Decimal

from fastapi.responses import Response


def _default(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    raise TypeError(f"{type(value).__name__} is not JSON serialisable")


def reply(data, status_code: int = 200) -> Response:
    body = json.dumps(data, default=_default, ensure_ascii=False, separators=(",", ":"))
    return Response(body, status_code=status_code, media_type="application/json")
