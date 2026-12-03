# Design — 001 Create and list tasks in memory

## Decisions

- One new module `taskboard34_api/tasks.py` holds the request/response models, the in-memory store and an `APIRouter`; `main.py` only includes the router. This keeps `main.py` the wiring point it is today and gives the later persistence spec one module to swap.
- The store is a small class `TaskStore` (a list guarded by a `threading.Lock`, because FastAPI runs sync endpoints in a thread pool) held on `app.state.task_store` and reached through the dependency `get_task_store`. Tests get a fresh, empty store by overriding that dependency, so AC-001.4 ("no tasks since it started") is testable in-process without restarting.
- Ids are `uuid.uuid4().hex` strings (A2): opaque, non-empty, unique per instance without a counter.
- Validation errors use FastAPI's default `422` body (A5) rather than a custom error format: no new exception handlers, and the body already names the field in `loc`.
- `due_date` is validated as a strict string (regex `^\d{4}-\d{2}-\d{2}$`, then `datetime.date.fromisoformat`) and not as a Pydantic `date`: Pydantic's lax `date` accepts integers (Unix timestamps, so `42` would pass) and datetime strings, which AC-001.6 rejects. The stored and returned value is the string as sent, which is already canonical.
- `title` is a `StrictStr` (no coercion of numbers, AC-001.5) checked with a validator: `1 <= len(title.strip()) <= 200`; the original, untrimmed string is stored and returned (A4).
- Unknown fields are ignored (A7): the model keeps Pydantic's default `extra="ignore"`.
- No ADR: every choice here is local to this feature and is expected to change with the persistence spec.

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard34_api/tasks.py` | `TaskCreate`, `Task` models; `TaskStore`; `get_task_store`; `router` with `POST /tasks`, `GET /tasks` | new |
| `src/taskboard34_api/main.py` | `app.state.task_store = TaskStore()`; `app.include_router(tasks.router)` | changed |

Public interface of `tasks.py` (signatures only):

```python
class TaskCreate(BaseModel):          # request body
    title: StrictStr                  # validator: 1 <= len(title.strip()) <= 200
    due_date: StrictStr | None = None # validator: ^\d{4}-\d{2}-\d{2}$ and date.fromisoformat succeeds

class Task(BaseModel):                # response item
    id: str
    title: str
    due_date: str | None

class TaskStore:
    def add(self, data: TaskCreate) -> Task: ...   # assigns id, appends, returns the task
    def list(self) -> list[Task]: ...              # copy, creation order (oldest first)

def get_task_store(request: Request) -> TaskStore: ...  # returns request.app.state.task_store

router = APIRouter()
# POST /tasks  -> status_code=201, response_model=Task
# GET  /tasks  -> response_model=list[Task]
```

Test isolation (for testers): `app.dependency_overrides[get_task_store] = lambda: store` with `store = TaskStore()` created per test, cleared after the test.

## Contract

All bodies are `application/json`. Fields are snake_case (A1).

### `POST /tasks`

Request body (a JSON object; unknown fields ignored):

| Field | Type | Required | Rule |
|---|---|---|---|
| `title` | string | yes | after trimming surrounding whitespace, 1 to 200 characters; stored and returned exactly as sent |
| `due_date` | string or `null` | no | calendar date `YYYY-MM-DD` that exists (past dates accepted); absent or `null` means no due date |

Responses:

- `201` (AC-001.1, AC-001.2): `{"id": str, "title": str, "due_date": str | null}`. `id` is a non-empty opaque string (32 lowercase hex chars today; callers must not rely on the form). `due_date` is `null` when absent in the request.
- `422` invalid input (AC-001.5, AC-001.6, AC-001.7), FastAPI's validation body, and no task is stored:

  ```json
  {"detail": [{"type": "<str>", "loc": ["body", "<field>"], "msg": "<str>", "input": "<any>"}]}
  ```

  - `title` invalid (missing, not a string, empty, whitespace only, over 200 chars): one entry has `loc == ["body", "title"]`.
  - `due_date` invalid (wrong form such as `"15.01.2027"`, nonexistent date such as `"2027-02-30"`, non-string such as `42`): one entry has `loc == ["body", "due_date"]`.
  - Body not valid JSON: entry with `type == "json_invalid"`, `loc == ["body", <position>]`.
  - Body valid JSON but not an object (e.g. `[]`, `"x"`, `1`): entry with `loc == ["body"]`.

  Tests assert the status, and for field errors that some `detail[*].loc[-1]` equals the field name; they do not assert `msg` or `type` text except `json_invalid`.

### `GET /tasks`

- `200` (AC-001.3, AC-001.4): JSON array of task objects `{"id", "title", "due_date"}` exactly as returned at creation, oldest first, unpaginated; `[]` when none were created since start.

## Data

In memory only (non-goal: persistence): a Python list of `Task` in `TaskStore`, per process; lost on restart; no limit on size.

## Smoke

AC-001.1 and AC-001.3 are smoke criteria. Creating data marks those smoke tests `@pytest.mark.writes` (dev only), using titles `smoke-<uuid>`; the AC-001.3 smoke test checks that its own created tasks appear in order in the list (other data may exist). A read-only smoke check `GET /tasks` returns `200` with a JSON array keeps the endpoint checked in staging and prod.
