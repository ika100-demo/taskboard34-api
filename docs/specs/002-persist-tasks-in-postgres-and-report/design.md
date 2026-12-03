# Design — 002 Persist tasks in Postgres and report database outages

## Decisions

- **Driver: psycopg 3 (`psycopg[binary]`), plain SQL, no ORM.** One table and two statements do not justify SQLAlchemy; the binary wheel ships libpq, so the slim runtime image needs no apt packages. This is the service's persistence technology beyond this feature. ADR pending: `cplat adr add postgres-persistence-psycopg --decision "Persist service state in Postgres via psycopg 3 with plain SQL, one short-lived connection per request"` (the architect run had no shell; the orchestrator creates it).
- **One short-lived connection per request, no pool.** The contract demands a `503` within 6 s also when the database *hangs* (AC-002.4). libpq gives a client-side bound only for connecting (`connect_timeout`); `statement_timeout` is enforced by the server, so a statement on an already-open pooled connection to a hung server blocks forever. Opening the connection per request makes `connect_timeout=3` + `statement_timeout=3000` a hard bound of about 6 s, and it makes "reconnects by itself" trivial: there is no stale connection to recover. Cost: one connect per request (a few ms in-cluster), acceptable for a task board.
- **Schema created by the service, idempotent and race-safe**: `CREATE TABLE IF NOT EXISTS` inside a transaction holding `pg_advisory_xact_lock(340002)`, because two instances starting at once can otherwise collide on the catalog (`pg_type` unique violation). It runs best-effort at startup (lifespan; failure is logged, the process still starts so `/health` is `200` and `/ready` is `503`) and lazily before the first statement of each `TaskStore` until it once succeeds. The lazy path is needed because `TestClient(app)` without a `with` block (the contract check) never runs the lifespan, and because a database that is down at startup must not need a restart.
- **Creation order** is a `bigint GENERATED ALWAYS AS IDENTITY` column `seq`; `GET /tasks` orders by it (AC-002.1). Ids stay `uuid.uuid4().hex`, generated in the app, now unique across instances (AC-002.3).
- **`DATABASE_URL` is read at connect time, not at import**: `TaskStore()` without a DSN reads `os.environ["DATABASE_URL"]` on every connect; unset, it passes an empty conninfo so libpq falls back to the injected `PG*` variables. Importing the app never needs a database, which keeps lint, mypy and tests that do not touch tasks independent of Postgres.
- **One exception type for outages**: the store turns `psycopg.OperationalError` and `psycopg.InterfaceError` (connect failure, connect timeout, `QueryCanceled` from the statement timeout, connection lost) into `DatabaseUnavailableError`; one app-level handler maps it to the contract `503`. Other `psycopg.Error`s are bugs and stay `500`.
- **422 body**: a `RequestValidationError` handler replaces FastAPI's `detail` list with the contract's `errors` list. The title rule is derived from the Pydantic error's `type` and `input`, so `TaskCreate` and its validators stay as they are.
- **`/ready` 503 uses the contract error body** too ("every error response of the API"); its `200` body stays `{"status": "ready"}`.
- Notes for the architect: the spec has none; the design follows every bullet of "Notes for this repo".

## Modules

| Module | Responsibility | New / changed |
|---|---|---|
| `src/taskboard34_api/db.py` | connection settings, `connect()`, `ensure_schema()`, `ping()`, `DatabaseUnavailableError` | new |
| `src/taskboard34_api/tasks.py` | `TaskStore` backed by Postgres (same public interface as in 001); models and router unchanged | changed |
| `src/taskboard34_api/errors.py` | contract error body, `RequestValidationError` and `DatabaseUnavailableError` handlers, `register_error_handlers(app)` | new |
| `src/taskboard34_api/main.py` | registers error handlers, lifespan runs `ensure_schema` best-effort, `/ready` pings the database | changed |
| `pyproject.toml`, `uv.lock` | `psycopg[binary]>=3.2`; dev: `testcontainers[postgres]>=4.8` | changed |
| `docs/env-vars.md` | `DATABASE_URL`, `PG*` | changed |

Public interface (signatures only):

```python
# db.py
CONNECT_TIMEOUT_S = 3
STATEMENT_TIMEOUT_MS = 3000
READY_TIMEOUT_S = 2

class DatabaseUnavailableError(Exception): ...

def connect(dsn: str | None = None, *, timeout_s: int = CONNECT_TIMEOUT_S,
            statement_timeout_ms: int = STATEMENT_TIMEOUT_MS) -> psycopg.Connection[tuple[Any, ...]]:
    # dsn None -> os.environ.get("DATABASE_URL", "")
    # psycopg.connect(dsn, connect_timeout=timeout_s,
    #                 options=f"-c statement_timeout={statement_timeout_ms}",
    #                 application_name="taskboard34-api")
    # psycopg.OperationalError / InterfaceError -> raise DatabaseUnavailableError from exc

def ensure_schema(conn: psycopg.Connection[Any]) -> None:   # advisory xact lock + CREATE TABLE IF NOT EXISTS
def ping(dsn: str | None = None) -> bool:                    # connect(timeout_s=READY_TIMEOUT_S, statement_timeout_ms=2000); SELECT 1; False on DatabaseUnavailableError

# tasks.py
class TaskStore:
    def __init__(self, dsn: str | None = None) -> None: ...  # holds dsn and a "schema ready" flag + lock, no connection
    def add(self, data: TaskCreate) -> Task: ...             # INSERT; raises DatabaseUnavailableError
    def list(self) -> list[Task]: ...                        # SELECT ... ORDER BY seq; raises DatabaseUnavailableError
    def ensure_schema(self) -> None: ...                     # connect + db.ensure_schema, sets the flag
    def ping(self) -> bool: ...                              # db.ping(self.dsn)

def get_task_store(request: Request) -> TaskStore: ...       # unchanged

# errors.py
def error_body(field: str | None, rule: str, message: str) -> dict[str, list[dict[str, str | None]]]
def register_error_handlers(app: FastAPI) -> None
```

Every log line about the database names the event and the exception class (`database_unavailable`, `error=<class name>`), never the DSN or password.

## Contract

The system contract in `spec.md` is binding; this pins what the testers assert. All bodies `application/json`.

### `POST /tasks`

Request and `201` body unchanged from 001: `{"title": str, "due_date": str | null}` in, `{"id": str, "title": str, "due_date": str | null}` out; `title` trimmed; unknown fields ignored.

Error body, for every `422` and `503`:

```json
{"errors": [{"field": "<str> | null", "rule": "<str>", "message": "<str>"}]}
```

`422` entries (AC-002.6, AC-002.7), at most one per field, in the order `title`, `due_date`, `body`; nothing is stored:

| Input | `field` | `rule` | `message` |
|---|---|---|---|
| `title` missing, `null`, or not a string (number, list, bool, object) | `title` | `title-required` | `Title must be 1 to 200 characters` |
| `title` a string that is empty or only whitespace | `title` | `title-min-length` | `Title must be 1 to 200 characters` |
| `title` a string longer than 200 characters after trimming | `title` | `title-max-length` | `Title must be 1 to 200 characters` |
| `due_date` present, not `null`, and not an existing `YYYY-MM-DD` date (wrong form, `2027-02-30`, `""`, number, bool, datetime string) | `due_date` | `due-date-format` | `Due date must be a date in the form YYYY-MM-DD` |
| body not valid JSON, or valid JSON but not an object (`[]`, `"x"`, `1`, `null`), or missing | `body` | `body-json` | `Request body must be a JSON object` |

Mapping in the handler (pseudocode): for each Pydantic error, `loc[1]` if present names the field. `title`: `type == "missing"` or `input` not a `str` -> `title-required`; `input.strip() == ""` -> `title-min-length`; else `title-max-length`. `due_date`: any error -> `due-date-format`. Anything else (`loc == ("body",)`, `json_invalid` with `loc == ("body", <pos>)`) -> `body-json`.

`503` (AC-002.4): database unreachable, connect or statement timed out, or connection lost; answered within 6 s; nothing stored:

```json
{"errors": [{"field": null, "rule": "database-unavailable", "message": "Tasks are unavailable. Please try again later."}]}
```

A `POST` with an invalid body answers `422` even while the database is down (validation runs first).

### `GET /tasks`

`200`: array of task objects, oldest first by creation (`seq`), across all instances and restarts; `[]` on an empty table (AC-002.1 to AC-002.3). `503`: body above (AC-002.4).

### Probes

- `GET /health`: `200 {"status": "ok"}` always, no database access (AC-002.5).
- `GET /ready`: `200 {"status": "ready"}` when `SELECT 1` succeeds within a 2 s connect timeout; otherwise `503` with the `database-unavailable` body above (AC-002.5). Recovers on the next call once the database is back; no restart.

## Data

```sql
CREATE TABLE IF NOT EXISTS tasks (
    seq      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id       text NOT NULL UNIQUE,
    title    text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    due_date date
);
```

`due_date` is returned as `date.isoformat()` (`YYYY-MM-DD`) or `null`. No migration tool: the table is new and created idempotently; a later schema change brings one (and an ADR).

## Test setup (for testers)

- Postgres for tests: a session-scoped `testcontainers.postgres.PostgresContainer("postgres:16-alpine")` fixture in `tests/conftest.py` that sets `os.environ["DATABASE_URL"]` (`get_connection_url(driver=None)`, i.e. a `postgresql://` URL) before any request, so the module-level `app` and the default `contract_send` use it. An autouse fixture empties the table between tests (`TRUNCATE tasks RESTART IDENTITY` after `TaskStore().ensure_schema()`). Docker must be running locally; GitHub's Ubuntu runners have it.
- Restart (AC-002.1, AC-002.2): a fresh `TaskStore(dsn)` wired in via `app.dependency_overrides[get_task_store]` holds no state but the DSN, so replacing it is a process restart for the API; a uvicorn subprocess on the same `DATABASE_URL` is the stronger variant if wanted.
- Two instances (AC-002.3): two `TaskStore(dsn)` objects (or two subprocesses) on the same database.
- Outage (AC-002.4, AC-002.5): pause the container (`container.get_wrapped_container().pause()` / `.unpause()`); a paused server accepts TCP but never answers, which exercises the timeout path (`503` within 6 s). A store on a closed port (`postgresql://u:p@127.0.0.1:1/x`) exercises the refused path quickly.
- Spec 001's `tests/test_tasks.py` must follow the new error body: field checks read `errors[*].field` instead of `detail[*].loc[-1]`, the invalid-JSON check asserts `rule == "body-json"`, its `store` fixture builds `TaskStore(dsn)` on the test database, and the AC-001.4 test goes (superseded by AC-002.2). `tests/test_health.py::test_ready_returns_ready` needs the database fixture.
