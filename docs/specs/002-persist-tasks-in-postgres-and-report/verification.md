# Verification — 002 Persist tasks in Postgres and report database outages

**Result:** pass
**Commit:** 4b1c866 · **Base:** 48c4abe · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-002.1 | met | `tests/test_persistence.py::test_tasks_survive_restart_in_order` | `src/taskboard34_api/tasks.py:86-118` (INSERT, `SELECT ... ORDER BY seq`), `src/taskboard34_api/db.py:54-58` (`seq` identity column) | Creates A (`2027-01-15`), B (no date), C; a fresh `TaskStore` on the same database (the store holds only the DSN, as design.md specifies for a restart) lists exactly the created objects in order. |
| AC-002.2 | met | `tests/test_persistence.py::test_empty_database_lists_empty_array`, `::test_empty_database_lists_empty_array_after_restart`; `tests/conftest.py::_empty_tasks_table` drops the table before each test | `src/taskboard34_api/tasks.py:63-72,105-109` (lazy schema creation then SELECT), `src/taskboard34_api/db.py:47-64` | Asserts `200` and `[]` on a database without the table, the service creating it, and `[]` again after a restart. |
| AC-002.3 | met | `tests/test_persistence.py::test_second_instance_sees_task_of_first`, `::test_ids_are_unique_across_instances` | `src/taskboard34_api/tasks.py:86-103` (uuid4 id, shared table) | Second instance lists the first instance's task, equal in `id`, `title`, `due_date`. |
| AC-002.4 | met | `tests/test_persistence.py::test_hanging_db_is_503_within_6s`, `::test_unreachable_database_refused_is_503` | `src/taskboard34_api/db.py:27-44` (connect timeout, statement timeout, error translation), `src/taskboard34_api/tasks.py:98-102,111-115`, `src/taskboard34_api/errors.py:57-61,66` | Paused container: POST and GET each `503` with the exact body and `<= 6` s; after unpause `GET /tasks` is `[]` (attempted task absent). Refused port: same body. |
| AC-002.5 | met | `tests/test_persistence.py::test_ready_503_in_outage_then_recovers`, `::test_ready_is_503_when_port_is_closed` | `src/taskboard34_api/main.py:53-67`, `src/taskboard34_api/db.py:67-81` | During outage `/ready` `503`, `/health` `200 {"status":"ok"}`; after recovery `/ready` `200`, POST `201`, list holds the pre-outage and new task. |
| AC-002.6 | met | `tests/test_persistence.py::test_invalid_title_is_422_with_rule` (12 cases), `::test_invalid_title_is_422_while_database_is_down` | `src/taskboard34_api/errors.py:25-35,41-54`, `src/taskboard34_api/tasks.py:26-36` | Exact body per rule (`title-required`, `title-min-length`, `title-max-length`, incl. >200 after trimming), and the list stays `[]`. |
| AC-002.7 | met | `tests/test_persistence.py::test_invalid_due_date_is_422_with_rule` (8 cases), `::test_non_object_body_is_422_body_json` (6 cases), `::test_title_and_due_date_errors_are_both_reported` | `src/taskboard34_api/errors.py:36-38,47-54`, `src/taskboard34_api/tasks.py:38-46` | `due_date` entries rule `due-date-format`, non-object/invalid/empty bodies rule `body-json`, non-empty messages, no task stored. |

## Non-goals

The spec lists no non-goals. No template-owned layout or unrelated behaviour changed: `/health`, `/ping`, `/metrics` are untouched; `/ready` changed as AC-002.5 requires. ✔

## Deviations from the plan

- `CONNECT_TIMEOUT_S = 2` (`src/taskboard34_api/db.py:15`), where the contract and design say 3 s; acceptable: libpq applies the timeout per resolved address, so 2 s keeps a dual-stack connect within the binding 6 s bound of AC-002.4. The reason is in a code comment; the design.md constant could be updated to match.
- `TaskStore._retry_if_table_missing` (`src/taskboard34_api/tasks.py:77-84`) is not in the design; acceptable: it recreates the table if it disappears after the schema flag was set (as the test fixture does), and does not change the contract.
- Files outside every task's `files`: `tests/*` (acceptance-test phase), `contract/001-persistent-tasks-with-web-task-board.json` (copy written by `/component:spec --from-plan`), `docs/adr/001-postgres-persistence-psycopg.md` + `docs/adr/README.md` (the ADR design.md asks the orchestrator to create), `docs/specs/001-.../spec.md` (AC-001.4 struck as superseded, as AC-002.2 says "replaces AC-001.4"), `docs/backlog.md` (generated index); all acceptable. The backlog row still shows 002 as `approved`, not `building`: cosmetic, the next `cplat spec index` regenerates it.
- All tasks t0, t1, t2 have `done: true`. No `ux.md` (service).

## Contract

Matches `design.md` and the spec's contract: error body `{"errors": [{"field", "rule", "message"}]}` for every 422 and 503 (including `/ready`), rule ids and messages as in the error table, `422` ahead of the database (validation runs first, tested by `test_invalid_title_is_422_while_database_is_down`). ✔

## Mutation check (report only)

5 of 20 mutants tested in 90 s (time budget of 90 s, `--budget`); the score covers the tested ones.

4 of 5 mutants of the changed code were caught by the acceptance tests (80 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard34_api/db.py:17 2 → 3`
