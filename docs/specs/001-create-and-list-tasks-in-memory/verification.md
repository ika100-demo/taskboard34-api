# Verification — 001 Create and list tasks in memory

**Result:** fail
**Commit:** f8ebfa7 · **Base:** 35b8034 · **Trace:** 7/7 criteria named by tests

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard34_api/tasks.py:74`, `:55` | asserts 201, non-empty string `id`, `title` and `due_date` as stated |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date` | `src/taskboard34_api/tasks.py:23`, `:55` | asserts 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks.py::test_list_returns_tasks_in_creation_order`, `tests/test_smoke_tasks.py::test_smoke_list_tasks_in_creation_order` | `src/taskboard34_api/tasks.py:60`, `:81` | list equals the creation responses in order A, B, C; smoke checks relative order and equality |
| AC-001.4 | met | `tests/test_tasks.py::test_list_is_empty_without_tasks` | `src/taskboard34_api/tasks.py:51`, `src/taskboard34_api/main.py:26` | fresh store via dependency override, asserts `200` and `[]` |
| AC-001.5 | partial | `tests/test_tasks.py::test_invalid_title_is_422`, `::test_title_of_200_chars_is_accepted` | `src/taskboard34_api/tasks.py:28` | every listed rejection case returns 422 naming `title` with nothing stored, but the length limit is applied to the untrimmed title (`len(v) > MAX_TITLE_LENGTH`). A4, the design contract and the plan define the limit as 1 to 200 characters *after trimming*, so e.g. `" " + "x"*200` (200 after trimming) is wrongly rejected. No test covers a padded title near the limit. Fix: `len(v.strip()) > MAX_TITLE_LENGTH` |
| AC-001.6 | met | `tests/test_tasks.py::test_invalid_due_date_is_422` | `src/taskboard34_api/tasks.py:37-39` | covers `"15.01.2027"`, `"2027-02-30"`, `42`, plus empty, short, datetime, bool; asserts 422, `due_date` in `loc`, empty list |
| AC-001.7 | met | `tests/test_tasks.py::test_invalid_json_body_is_422`, `::test_non_object_body_is_422` | `src/taskboard34_api/tasks.py:75` (FastAPI body validation) | invalid JSON (`json_invalid`) and `[]`, `"x"`, `1`, `null` give 422 with an empty list afterwards |

## Non-goals

No persistence, single-task read/update/delete, filtering, pagination, authentication, due times or store limit was added. No template-owned layout touched; `main.py` only gains the store and router (`src/taskboard34_api/main.py:26-27`). ✔

## Deviations from the plan

- `tests/test_tasks.py`, `tests/test_smoke_tasks.py` are in no task's `files`: acceptable, they are the acceptance and smoke tests written before t1.
- Spec docs (`spec.md` status, `design.md`, `plan.md`): acceptable, workflow bookkeeping.
- Task t1 is `done: true`. ✔

## Contract

Differs from `design.md` in one point: the `title` rule "after trimming surrounding whitespace, 1 to 200 characters" is implemented as "non-blank and at most 200 characters untrimmed" (`src/taskboard34_api/tasks.py:28`). Not acceptable: it contradicts A4 and the contract, and is the reason AC-001.5 is `partial`. Everything else (201/200 bodies, 422 FastAPI body with `loc` naming the field, unknown fields ignored, uuid4 hex ids) matches.

## Smoke

`tests/test_smoke_tasks.py::test_smoke_list_tasks_is_a_json_array` is the read-only check for staging and prod; it passes for any JSON array and does not prove AC-001.3 by itself (the writing smoke test does). Acceptable as designed.
