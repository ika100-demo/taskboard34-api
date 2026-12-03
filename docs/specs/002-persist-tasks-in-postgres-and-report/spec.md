---
spec_id: 002-persist-tasks-in-postgres-and-report
title: Persist tasks in Postgres and report database outages
status: done
priority: P1
shape: service-python
parent: ika100-demo/taskboard34-gitops:001-persistent-tasks-with-web-task-board
---

# 002 — Persist tasks in Postgres and report database outages

## Problem

The Task API keeps tasks in memory, so every restart or redeploy loses them and two running instances each show a different list. The only way to create or see tasks is to call the API directly; the freshly created website shows nothing about tasks. People who want to use taskboard34 as a task board need tasks that stay put and a page where they can see and add them.

## System context

Slice of the system plan `001-persistent-tasks-with-web-task-board` in `ika100-demo/taskboard34-gitops` for `taskboard34-api` (service-python). The system criteria and the contract below are binding: every criterion of this spec implements one of them and names it: `(system AC-<NNN>.<n>)`.

### System criteria

- **AC-001.1** Given a task created with `POST /tasks` on the Task API, when every Task API instance of that environment is restarted or replaced by a redeploy, then `GET /tasks` still returns the task with the same `id`, `title` and `due_date`, in the same position of the creation order.
- **AC-001.2** Given the Task API running with 2 instances in one environment, when a task is created through one instance, then a `GET /tasks` answered by either instance contains that task.
- **AC-001.3** Given the Task API cannot reach its database, when a client sends `POST /tasks` or `GET /tasks`, then the response is `503` with a JSON error body, no task is created, and the API's readiness endpoint answers `503` until the database is reachable again; once it is, both endpoints answer as before with no task lost.
- **AC-001.7** Given the create form, when a visitor submits a title that is empty, only whitespace or longer than 200 characters, then the page shows the message "Title must be 1 to 200 characters" at the title field, no task is created, and the entered values stay in the form.

### Contract

Provider: `taskboard34-api`. Consumer: `taskboard34-web` (server side, base URL from `API_URL`). JSON over HTTP, UTF-8,
no authentication (spec non-goal).

**Task object**

| Field | Type | Notes |
|---|---|---|
| `id` | string | opaque, server-assigned, non-empty, unique within the environment |
| `title` | string | 1 to 200 characters, stored and returned trimmed |
| `due_date` | string or null | calendar date `YYYY-MM-DD`, or `null` |

**`GET /tasks`**

- `200`: JSON array of task objects, every task ever created in the environment, creation order, oldest first,
  unpaginated. `[]` when none exist.
- `503`: the database is unreachable; error body below.

**`POST /tasks`**

- Request: `{"title": string, "due_date": string | null}`; `due_date` may be omitted (same as `null`); unknown fields
  are ignored.
- `201`: the created task object.
- `422`: invalid input; error body below; no task stored.
- `503`: the database is unreachable; error body below; no task stored.

**Probes:** `GET /health` answers `200` while the process runs. `GET /ready` answers `200` when the database answers a
trivial query, otherwise `503`.

### Rules

```yaml
rules:
  - id: title-required
    endpoint: POST /tasks
    field: title
    kind: required
    value: true
    provider: taskboard34-api
    consumers: [taskboard34-web]
  - id: title-min-length
    endpoint: POST /tasks
    field: title
    kind: min_length
    value: 1
    provider: taskboard34-api
    consumers: [taskboard34-web]
  - id: title-max-length
    endpoint: POST /tasks
    field: title
    kind: max_length
    value: 200
    provider: taskboard34-api
    consumers: [taskboard34-web]
```

- Title lengths count characters after trimming surrounding whitespace; a title of only whitespace violates
  `title-min-length`. The board applies the same check before sending (A7) and shows "Title must be 1 to 200
  characters" at the title field; the API sends that same text as `message` for all three title rules.
- `due_date`, when present and not null, is a calendar date `YYYY-MM-DD` (rule id `due-date-format`; `2027-02-30` is
  invalid). The board's date input produces this form or an empty value, which it sends as `null`.

### Errors

```yaml
errors:
  status: 422
  body:
    list: errors
    field: field
    rule: rule
    message: message
  unlisted:
    message: "The task could not be saved. Please try again."
```

Every error response of the API (`422` and `503`) has the body `{"errors": [{"field": ..., "rule": ..., "message": ...}]}`.

| Status | `field` | `rule` | `message` |
|---|---|---|---|
| 422 | `title` | `title-required`, `title-min-length`, `title-max-length` | `Title must be 1 to 200 characters` |
| 422 | `due_date` | `due-date-format` | `Due date must be a date in the form YYYY-MM-DD` |
| 422 | `body` | `body-json` | `Request body must be a JSON object` |
| 503 | `null` | `database-unavailable` | `Tasks are unavailable. Please try again later.` |

The board shows the `message` of each `422` entry whose `field` is `title` or `due_date` at that form field. Anything
else on `POST /tasks` (a `422` without such an entry, `503`, any other status, a body that does not parse, no answer, a
timeout) is unlisted: the board shows "The task could not be saved. Please try again." above the form and keeps the
entered values. On `GET /tasks`, anything but `200` with a JSON array, including no answer and a timeout, shows "Tasks
could not be loaded. Please try again later." where the list would be; the page itself still renders with `200`.

### Timeouts

- Board to API, `GET /tasks`: 5 seconds, no retry (the visitor reloads). Down or slow: the load-failure message above.
- Board to API, `POST /tasks`: 5 seconds, no retry (a retry could create a duplicate). Down or slow: the save-failure
  message, values kept.
- API to database: connect timeout 3 seconds, statement timeout 3 seconds, so a task endpoint answers `503` within 6
  seconds when the database is down or hangs. `/ready` checks with a 2 second timeout. The API reconnects by itself once
  the database is back; no restart is needed.
- While every API pod is unready, the Kubernetes Service has no endpoint and the board gets a connection error, which it
  treats as "down" above.

### Contract rules

Copy: `contract/001-persistent-tasks-with-web-task-board.json`, from plan `001-persistent-tasks-with-web-task-board` at `ika100-demo/taskboard34-gitops@e9837d5`. The repo's contract check reads it.

| Rule | Endpoint | Field | Kind | Value | Status | Role |
|---|---|---|---|---|---|---|
| title-max-length | POST /tasks | title | max_length | 200 | 422 | provider |
| title-min-length | POST /tasks | title | min_length | 1 | 422 | provider |
| title-required | POST /tasks | title | required | True | 422 | provider |

Errors: status 422; body `errors[]` of objects with `field`, `rule`, `message`; responses the contract does not list: show "The task could not be saved. Please try again.".

### Provided by the system

The gitops part of this plan wires these for this repo; rely on them, do not ask for them again:

- resource `postgres`: env `DATABASE_URL`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`
- replicas `2` in `dev`

### Notes for this repo

The service creates its table at startup if missing (idempotent, safe with two instances starting at once); a
sequence column keeps creation order. Connection from `DATABASE_URL` (injected by the gitops `uses: postgres`).
Local tests run against a real Postgres (testcontainers or a devbox service), not a mock, for the restart and
two-instance criteria. The 422 body moves from FastAPI's default `detail` list to the contract's `errors` list.

## Stories

<!-- As a <persona>, I want <goal>, so that <benefit>. -->

## Acceptance criteria

- **AC-002.1** Given tasks A (due `2027-01-15`), B (no due date) and C created with `POST /tasks` against the database named by `DATABASE_URL`, when the service process is stopped and a new one is started on the same database, then `GET /tasks` returns `200` with A, B, C in that order, each with the `id`, `title` and `due_date` returned at creation (system AC-001.1)
- **AC-002.2** Given a database in which no task was ever created, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`, also after the service restarts (system AC-001.1) (replaces AC-001.4)
- **AC-002.3** Given two service instances using the same database, when a task is created with `POST /tasks` on the first, then `GET /tasks` on the second returns that task with the same `id`, `title` and `due_date` (system AC-001.2)
- **AC-002.4** Given the database is unreachable, when a client sends `POST /tasks` with a valid body or `GET /tasks`, then the response arrives within 6 seconds with status `503` and the JSON body `{"errors": [{"field": null, "rule": "database-unavailable", "message": "Tasks are unavailable. Please try again later."}]}`, and once the database is reachable again the attempted task is not in `GET /tasks` (system AC-001.3)
- **AC-002.5** Given the database is unreachable, when `GET /ready` is called, then it answers `503` while `GET /health` answers `200`; when the database is reachable again, then `GET /ready` answers `200` and `POST /tasks` and `GET /tasks` answer `201` and `200` with every task created before the outage still listed (system AC-001.3)
- **AC-002.6** Given a `POST /tasks` whose `title` is missing, not a string, empty, only whitespace or longer than 200 characters after trimming, when the service handles it, then the response is `422` with the body `{"errors": [{"field": "title", "rule": "<rule id of the contract>", "message": "Title must be 1 to 200 characters"}]}` and no task is stored (system AC-001.7)
- **AC-002.7** Given a `POST /tasks` whose `due_date` is present but not a `YYYY-MM-DD` calendar date, or whose body is not a JSON object, when the service handles it, then the response is `422` with an `errors` list whose entry has `field` `due_date` (rule `due-date-format`) or `body` (rule `body-json`) and a non-empty `message`, and no task is stored (system AC-001.7)

## Non-goals

## Assumptions

<!-- Spec 149: decisions taken by default, approved with the spec. One bullet each: - **A1** <the decision> (other option: <…>; affects AC-…). A revised one is struck through (~~…~~), never deleted. -->

## Open questions

<!-- Only what may not be decided by default (spec 149): security or access, money, destroying or migrating data, or a request too ambiguous to build. Approval is refused while any is open. Strike answered ones (~~…~~) and fold the answer into the criteria. -->

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-03 created from the system plan, with its criteria (spec 147)
- 2026-12-03 approved
- 2026-12-03 building
- 2026-12-03 done
