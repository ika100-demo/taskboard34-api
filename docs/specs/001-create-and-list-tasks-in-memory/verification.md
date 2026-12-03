# Verification — 001 Create and list tasks in memory

**Result:** pass
**Commit:** 92244a4 · **Base:** 35b8034 · **Trace:** 7/7 criteria named by tests · **Cycle:** 3

| Criterion | Verdict | Tests | Implementation | Notes |
|---|---|---|---|---|
| AC-001.1 | met | `tests/test_tasks.py::test_create_task_with_due_date`, `tests/test_smoke_tasks.py::test_smoke_create_task` | `src/taskboard34_api/tasks.py:75-79`, `:55-59` | asserts 201, a non-empty string `id`, `title` `"Buy milk"` and `due_date` `"2027-01-15"` |
| AC-001.2 | met | `tests/test_tasks.py::test_create_task_without_due_date` | `src/taskboard34_api/tasks.py:23`, `:56` | asserts 201 and `due_date is None` |
| AC-001.3 | met | `tests/test_tasks.py::test_list_returns_tasks_in_creation_order`, `tests/test_smoke_tasks.py::test_smoke_list_tasks_in_creation_order` | `src/taskboard34_api/tasks.py:61-63`, `:82-84` | the list equals the creation responses in order A, B, C; the smoke test checks relative order and equality with the creation responses |
| AC-001.4 | met | `tests/test_tasks.py::test_list_is_empty_without_tasks` | `src/taskboard34_api/tasks.py:52`, `src/taskboard34_api/main.py:26` | fresh store through the dependency override; asserts `200` and `[]` |
| AC-001.5 | met | `tests/test_tasks.py::test_invalid_title_is_422`, `::test_title_of_200_chars_is_accepted`, `::test_title_limit_applies_after_trimming`, `::test_title_of_201_chars_after_trimming_is_rejected` | `src/taskboard34_api/tasks.py:22`, `:25-31` | missing, non-string (int, null, list), empty, whitespace-only and 201 characters (also 201 after trimming) give 422 with `title` in `loc` and an empty list. 200 characters, and 200 after trimming, are accepted. The title is stored and returned trimmed (`:31`), which matches amended A4 ("1 to 200 characters after trimming ... stored and returned trimmed"). The cycle-2 contradiction is resolved by the spec amendment in 92244a4. |
| AC-001.6 | met | `tests/test_tasks.py::test_invalid_due_date_is_422` | `src/taskboard34_api/tasks.py:33-41` | covers `"15.01.2027"`, `"2027-02-30"` and `42`, plus empty, short, datetime and bool; asserts 422, `due_date` in `loc` and an empty list |
| AC-001.7 | met | `tests/test_tasks.py::test_invalid_json_body_is_422`, `::test_non_object_body_is_422` | `src/taskboard34_api/tasks.py:75-76` (FastAPI body validation) | invalid JSON (`json_invalid`) and the bodies `[]`, `"x"`, `1` and `null` give 422 and leave the list empty |

## Non-goals

No persistence, single-task read/update/delete, filtering, sorting, pagination, authentication, due times or store limit was added. No template-owned files were changed. `main.py` only gains the store and the router (`src/taskboard34_api/main.py:26-27`). ✔

## Deviations from the plan

- `tests/test_tasks.py` and `tests/test_smoke_tasks.py` are in no task's `files`. Acceptable: they are the acceptance and smoke tests written before t1.
- Spec docs (`spec.md` A4 amendment and status, `design.md`, `plan.md`, `verification.md`): acceptable, workflow bookkeeping and the recorded amendment.
- Task t1 is `done: true`. ✔
- The plan note on A4 ("return the trimmed string") is now followed (`src/taskboard34_api/tasks.py:31`). ✔
- The spec changelog has no line for the A4 amendment in 92244a4. Acceptable: the content is correct; the history entry is missing.

## Contract

Matches `design.md`. The `title` rule ("after trimming, 1 to 200 characters; stored and returned trimmed") matches `src/taskboard34_api/tasks.py:25-31`. The 201 and 200 bodies, the FastAPI 422 body with `loc` naming the field, ignored unknown fields and uuid4 hex ids also match. No `contract/` copy exists for this spec. ✔

## Smoke

`tests/test_smoke_tasks.py::test_smoke_list_tasks_is_a_json_array` is the read-only check for staging and prod. It passes for any JSON array, so it does not prove AC-001.3 by itself; the writing smoke test and the in-process test do. Acceptable as designed (`design.md` § Smoke).

## Mutation check (report only)

14 of 16 mutants of the changed code were caught by the acceptance tests (88 %; spec 152, report only).

Survived (a test that names the criterion would fail if it checked this):
- `src/taskboard34_api/tasks.py:68 return value → None`
- `src/taskboard34_api/tasks.py:37 return value → None`
