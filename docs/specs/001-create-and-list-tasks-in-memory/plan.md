---
spec_id: 001-create-and-list-tasks-in-memory
shape: service-python
spec_hash: d6cec91205ad
summary: In-memory POST /tasks and GET /tasks with title and optional due date validation
tasks:
  - id: t1
    title: Add in-memory tasks module and wire POST/GET /tasks into the app
    files: [src/taskboard34_api/tasks.py, src/taskboard34_api/main.py]
    covers: [AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7]
    parallel_safe: true
    depends_on: []
    done: true
---

# Plan — 001 Create and list tasks in memory

## t1 — Add in-memory tasks module and wire POST/GET /tasks into the app

**Files:** src/taskboard34_api/tasks.py, src/taskboard34_api/main.py
**Covers:** AC-001.1, AC-001.2, AC-001.3, AC-001.4, AC-001.5, AC-001.6, AC-001.7
**Goal:** Create `tasks.py` with the models, the thread-safe in-memory `TaskStore`, the `get_task_store` dependency and an `APIRouter` serving `POST /tasks` and `GET /tasks` exactly as the contract in `design.md` states, and include it in `main.py`. One task because the router is unreachable (and every acceptance test fails) until `main.py` includes it, and the whole change is small.

**Implementation notes:**
- `TaskCreate`: `title: StrictStr`, `due_date: StrictStr | None = None`; default `extra="ignore"` (A7).
- `title` validator: reject when `len(title.strip())` is 0 or over 200; return the original string unchanged (A4).
- `due_date` validator: when not `None`, require `re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)` and `date.fromisoformat(v)` to succeed; raise `ValueError` otherwise so the 422 entry's `loc` is `["body", "due_date"]`. Do not use Pydantic `date` (it accepts integers).
- `Task`: `id: str`, `title: str`, `due_date: str | None`.
- `TaskStore`: list plus `threading.Lock`; `add()` assigns `uuid.uuid4().hex`, appends and returns the `Task`; `list()` returns a copy in insertion order.
- `get_task_store(request: Request) -> TaskStore` returns `request.app.state.task_store`.
- Router: `POST /tasks` with `status_code=201`, `response_model=Task`; `GET /tasks` with `response_model=list[Task]`; both take the store via `Depends(get_task_store)`. Use sync `def` handlers like the existing endpoints.
- `main.py`: `app.state.task_store = TaskStore()` and `app.include_router(tasks.router)`; leave health, ready, ping, metrics untouched.
- No custom exception handler: FastAPI's default 422 body is the contract (A5); invalid JSON and non-object bodies are rejected by FastAPI before the handler runs, so nothing is stored (AC-001.7).
- Log task creation with structlog (`task_created`, `task_id`), never the title content beyond that event; mypy-clean type hints throughout.

**Done when:** all acceptance tests for AC-001.1 to AC-001.7 pass, and `devbox run ci` is green (lint, mypy, tests with coverage, security).
