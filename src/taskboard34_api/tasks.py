"""Tasks: models, Postgres-backed store and the /tasks router."""

from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, TypeVar

import psycopg
import structlog
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StrictStr, field_validator

from taskboard34_api import db

logger = structlog.get_logger()
T = TypeVar("T")

MAX_TITLE_LENGTH = 200
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class TaskCreate(BaseModel):
    title: StrictStr
    due_date: StrictStr | None = None

    @field_validator("title")
    @classmethod
    def _check_title(cls, v: str) -> str:
        trimmed = v.strip()
        if len(trimmed) == 0 or len(trimmed) > MAX_TITLE_LENGTH:
            raise ValueError(f"title must be 1 to {MAX_TITLE_LENGTH} non-blank characters")
        return trimmed

    @field_validator("due_date")
    @classmethod
    def _check_due_date(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not _DATE_RE.fullmatch(v):
            raise ValueError("due_date must be a date in the form YYYY-MM-DD")
        date.fromisoformat(v)  # raises ValueError for impossible dates
        return v


class Task(BaseModel):
    id: str
    title: str
    due_date: str | None


class TaskStore:
    """Tasks in the Postgres `tasks` table; holds the DSN only, one connection per call."""

    def __init__(self, dsn: str | None = None) -> None:
        self.dsn = dsn
        self._schema_ready = False
        self._lock = threading.Lock()

    def ensure_schema(self) -> None:
        with db.connect(self.dsn) as conn:
            self._ensure_schema(conn)

    def _ensure_schema(self, conn: psycopg.Connection[Any]) -> None:
        with self._lock:
            if self._schema_ready:
                return
            db.ensure_schema(conn)
            self._schema_ready = True

    def ping(self) -> bool:
        return db.ping(self.dsn)

    def _retry_if_table_missing(self, action: Callable[[], T]) -> T:
        """Run `action`; if the table vanished, forget the schema flag and retry once."""
        try:
            return action()
        except psycopg.errors.UndefinedTable:
            with self._lock:
                self._schema_ready = False
            return action()

    def add(self, data: TaskCreate) -> Task:
        task = Task(id=uuid.uuid4().hex, title=data.title, due_date=data.due_date)
        due = date.fromisoformat(data.due_date) if data.due_date else None

        def insert() -> None:
            with db.connect(self.dsn) as conn:
                self._ensure_schema(conn)
                conn.execute(
                    "INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)",
                    (task.id, task.title, due),
                )

        try:
            self._retry_if_table_missing(insert)
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            logger.warning("database_unavailable", error=type(exc).__name__)
            raise db.DatabaseUnavailableError from exc
        return task

    def list(self) -> list[Task]:
        def select() -> list[tuple[Any, ...]]:
            with db.connect(self.dsn) as conn:
                self._ensure_schema(conn)
                return conn.execute("SELECT id, title, due_date FROM tasks ORDER BY seq").fetchall()

        try:
            rows = self._retry_if_table_missing(select)
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            logger.warning("database_unavailable", error=type(exc).__name__)
            raise db.DatabaseUnavailableError from exc
        return [
            Task(id=r[0], title=r[1], due_date=r[2].isoformat() if r[2] else None) for r in rows
        ]


def get_task_store(request: Request) -> TaskStore:
    store: TaskStore = request.app.state.task_store
    return store


StoreDep = Annotated[TaskStore, Depends(get_task_store)]
router = APIRouter()


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(data: TaskCreate, store: StoreDep) -> Task:
    task = store.add(data)
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: StoreDep) -> list[Task]:
    return store.list()
