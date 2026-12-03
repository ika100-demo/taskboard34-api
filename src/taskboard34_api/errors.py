"""Contract error bodies: 422 for invalid input, 503 when the database is unavailable."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .db import DatabaseUnavailableError

TITLE_MESSAGE = "Title must be 1 to 200 characters"
DUE_DATE_MESSAGE = "Due date must be a date in the form YYYY-MM-DD"
BODY_MESSAGE = "Request body must be a JSON object"
DATABASE_UNAVAILABLE_MESSAGE = "Tasks are unavailable. Please try again later."

_FIELD_ORDER = ("title", "due_date", "body")


def error_body(field: str | None, rule: str, message: str) -> dict[str, Any]:
    return {"errors": [{"field": field, "rule": rule, "message": message}]}


def _classify(error: dict[str, Any]) -> tuple[str, str, str]:
    """Map one Pydantic error to (field, rule, message)."""
    loc = error.get("loc", ())
    name = loc[1] if len(loc) > 1 and loc[0] == "body" else None
    if name == "title":
        value = error.get("input")
        if error.get("type") == "missing" or not isinstance(value, str):
            return "title", "title-required", TITLE_MESSAGE
        if value.strip() == "":
            return "title", "title-min-length", TITLE_MESSAGE
        return "title", "title-max-length", TITLE_MESSAGE
    if name == "due_date":
        return "due_date", "due-date-format", DUE_DATE_MESSAGE
    return "body", "body-json", BODY_MESSAGE


async def _validation_handler(_request: Request, exc: Exception) -> JSONResponse:
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    found: dict[str, tuple[str, str, str]] = {}
    for error in errors:
        item = _classify(dict(error))
        found.setdefault(item[0], item)
    entries = [
        {"field": found[f][0], "rule": found[f][1], "message": found[f][2]}
        for f in _FIELD_ORDER
        if f in found
    ]
    if not entries:
        return JSONResponse(status_code=422, content=error_body("body", "body-json", BODY_MESSAGE))
    return JSONResponse(status_code=422, content={"errors": entries})


async def _database_unavailable_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content=error_body(None, "database-unavailable", DATABASE_UNAVAILABLE_MESSAGE),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_handler)
    app.add_exception_handler(DatabaseUnavailableError, _database_unavailable_handler)
