---
spec_id: 002-persist-tasks-in-postgres-and-report
shape: service-python
spec_hash: 5eb389229e10
summary: Tasks persisted in Postgres via psycopg, contract error bodies (422/503) and a database-aware readiness probe
tasks:
  - id: t0
    title: Add the psycopg and testcontainers dependencies
    files: [pyproject.toml, uv.lock]
    covers: []
    parallel_safe: true
    depends_on: []
    done: true
  - id: t1
    title: Persist tasks in Postgres behind the existing TaskStore interface
    files: [src/taskboard34_api/db.py, src/taskboard34_api/tasks.py, docs/env-vars.md]
    covers: [AC-002.1, AC-002.2, AC-002.3, AC-002.4]
    parallel_safe: true
    depends_on: [t0]
    done: true
  - id: t2
    title: Contract error bodies (422, 503), startup schema and database-aware /ready
    files: [src/taskboard34_api/errors.py, src/taskboard34_api/main.py]
    covers: [AC-002.4, AC-002.5, AC-002.6, AC-002.7]
    parallel_safe: true
    depends_on: [t1]
    done: true
---

# Plan — 002 Persist tasks in Postgres and report database outages

Contract, data model and test setup: [design.md](design.md). Two serial tasks: t2 imports `DatabaseUnavailableError` and `TaskStore.ping`/`ensure_schema` from t1, and the test suite's Postgres fixture needs the `testcontainers` dev dependency t1 adds, so t2 cannot pass its checks without t1.

## t0 — Add the psycopg and testcontainers dependencies

**Files:** pyproject.toml, uv.lock
**Covers:** none
**Goal:** Add `psycopg[binary]>=3.2` to `dependencies` and `testcontainers[postgres]>=4.8` to the `dev` extra, and refresh `uv.lock` through `devbox run` (its init hook runs `uv sync`), so the acceptance tests import and fail on missing behaviour (the system ship's answer to the red-tests escalation).
**Done when:** `uv.lock` lists both packages and the tests import without `ModuleNotFoundError`.

## t1 — Persist tasks in Postgres behind the existing TaskStore interface

**Files:** src/taskboard34_api/db.py, src/taskboard34_api/tasks.py, docs/env-vars.md
**Covers:** AC-002.1, AC-002.2, AC-002.3, AC-002.4
**Goal:** Replace the in-memory list with the `tasks` table so tasks survive restarts and are shared by instances, keeping `TaskStore`'s public interface (`add`, `list`) and `get_task_store` so `main.py` and the router stay untouched. Every database failure surfaces as `DatabaseUnavailableError` with bounded timeouts (the `503` mapping is t2).

**Implementation notes:**
- Dependencies (`psycopg[binary]`, `testcontainers[postgres]`) and `uv.lock` come from t0.
- `db.py` per design.md: `connect()` with `connect_timeout=3`, `options="-c statement_timeout=3000"`, `application_name="taskboard34-api"`; DSN `None` reads `os.environ.get("DATABASE_URL", "")` at call time (empty lets libpq use `PG*`).
- Translate `psycopg.OperationalError` and `psycopg.InterfaceError` raised while connecting or executing into `DatabaseUnavailableError` (chain with `from exc`); log `database_unavailable` with the exception class only, never the DSN.
- `ensure_schema(conn)`: one transaction, `SELECT pg_advisory_xact_lock(340002)`, then the `CREATE TABLE IF NOT EXISTS tasks` from design.md.
- `ping(dsn)`: connect with a 2 s connect timeout and 2000 ms statement timeout, `SELECT 1`, `True`; `False` on `DatabaseUnavailableError`.
- `TaskStore(dsn: str | None = None)`: no connection held; a `threading.Lock`-guarded `_schema_ready` flag; `ensure_schema()` sets it after success; `add`/`list` open one connection per call (`with db.connect(self._dsn) as conn`) and call `db.ensure_schema` first while the flag is unset.
- `add`: id `uuid.uuid4().hex`, `INSERT INTO tasks (id, title, due_date) VALUES (%s, %s, %s)` with `due_date` as `date.fromisoformat(...)` or `None`; commit on leaving the `with`; return the `Task`. `list`: `SELECT id, title, due_date FROM tasks ORDER BY seq`, `due_date.isoformat()` or `None`.
- Keep `TaskCreate`, `Task`, the validators and the router as they are; update the module docstring; mypy-strict types (`psycopg.Connection[tuple[Any, ...]]`).
- `docs/env-vars.md`: a "Database" section with `DATABASE_URL` (required in deployments, injected by the gitops `uses: postgres`) and the `PG*` fallback.

**Done when:** the acceptance tests for AC-002.1, AC-002.2 and AC-002.3 pass against the testcontainers Postgres, the store raises `DatabaseUnavailableError` within about 3 s on a paused or unreachable database (the AC-002.4 `503` assertions pass after t2), and `devbox run quality` is green.

## t2 — Contract error bodies (422, 503), startup schema and database-aware /ready

**Files:** src/taskboard34_api/errors.py, src/taskboard34_api/main.py
**Covers:** AC-002.4, AC-002.5, AC-002.6, AC-002.7
**Goal:** Answer every error in the contract's `{"errors": [...]}` shape: validation failures as `422` with the contract rule ids, database outages as `503 database-unavailable`; create the table at startup best-effort; make `/ready` follow the database while `/health` stays `200`.

**Implementation notes:**
- `errors.py`: `error_body(field, rule, message)`, message constants from the spec's error table, and `register_error_handlers(app)` installing both handlers below.
- `RequestValidationError` handler: map each Pydantic error exactly as the design's mapping pseudocode (title by `type`/`input`, any `due_date` error, everything else `body-json`); deduplicate to one entry per field, order `title`, `due_date`, `body`; respond `422`.
- `DatabaseUnavailableError` handler: `503` with the `database-unavailable` body (`field: null`).
- `main.py`: call `register_error_handlers(app)`; add a lifespan that calls `app.state.task_store.ensure_schema()` and on `DatabaseUnavailableError` logs `schema_init_deferred` and continues (the process must start with the database down).
- `/ready`: `200 {"status": "ready"}` when `app.state.task_store.ping()` is true, else `JSONResponse(503, error_body(None, "database-unavailable", ...))`; keep it a sync `def` so the 2 s ping runs in the thread pool. `/health`, `/ping`, `/metrics` unchanged.
- Keep `app` module-level and `app.state.task_store = tasks.TaskStore()`; no import-time database access.

**Done when:** the acceptance tests for AC-002.4 to AC-002.7 pass (including the outage tests that pause the Postgres container), `tests/test_contract.py` passes for all three title rules, and `devbox run ci` is green.
