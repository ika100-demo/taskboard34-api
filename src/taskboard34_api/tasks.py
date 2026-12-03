"""In-memory tasks: models, store and the /tasks router."""

from __future__ import annotations

import re
import threading
import uuid
from datetime import date
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StrictStr, field_validator

logger = structlog.get_logger()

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
    def __init__(self) -> None:
        self._tasks: list[Task] = []
        self._lock = threading.Lock()

    def add(self, data: TaskCreate) -> Task:
        task = Task(id=uuid.uuid4().hex, title=data.title, due_date=data.due_date)
        with self._lock:
            self._tasks.append(task)
        return task

    def list(self) -> list[Task]:
        with self._lock:
            return self._tasks.copy()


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
