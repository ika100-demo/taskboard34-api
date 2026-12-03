---
spec_id: 001-create-and-list-tasks-in-memory
title: Create and list tasks in memory
status: done
priority: P1
shape: service-python
---

# 001 — Create and list tasks in memory

## Problem

The Task API offers nothing but health and metrics endpoints today, so no client can record a task or see the tasks already recorded. Callers need the smallest useful task store: create a task with a title and an optional due date, and list what was created. Keeping tasks in memory gets the API usable now and leaves persistence to a later spec.

## Stories

As an API client, I want to create a task with a title and an optional due date, so that I can record what needs doing and by when.

As an API client, I want to list all tasks, so that I can see what has been recorded.

## Acceptance criteria

- **AC-001.1** Given a running service, when a client sends `POST /tasks` with JSON `{"title": "Buy milk", "due_date": "2027-01-15"}`, then the response is `201` with a JSON object holding a server-assigned non-empty string `id`, `title` `"Buy milk"` and `due_date` `"2027-01-15"`. (smoke)
- **AC-001.2** Given a running service, when a client sends `POST /tasks` with JSON `{"title": "Call Bob"}` (no `due_date`), then the response is `201` and the returned task has `due_date` `null`.
- **AC-001.3** Given tasks created in the order A, B, C, when a client sends `GET /tasks`, then the response is `200` with a JSON array that contains A, B and C, each with `id`, `title` and `due_date` as returned at creation, A before B before C. (smoke)
- ~~**AC-001.4**~~ superseded by AC-002.2 on 2026-12-03: Given a service with no tasks created since it started, when a client sends `GET /tasks`, then the response is `200` with an empty JSON array `[]`.
- **AC-001.5** Given a `POST /tasks` whose `title` is missing, not a string, empty, only whitespace, or longer than 200 characters, when the service handles it, then the response is `422` with an error body naming the field `title`, and no task is added to the list.
- **AC-001.6** Given a `POST /tasks` whose `due_date` is present but is not a calendar date in the form `YYYY-MM-DD` (for example `"15.01.2027"`, `"2027-02-30"` or `42`), when the service handles it, then the response is `422` with an error body naming the field `due_date`, and no task is added to the list.
- **AC-001.7** Given a `POST /tasks` whose body is not valid JSON or not a JSON object, when the service handles it, then the response is `422` and no task is added to the list.

## Non-goals

- Persistence: tasks are lost when the service restarts, and each running instance keeps its own list.
- Reading, updating, completing or deleting a single task.
- Filtering, sorting options, search and pagination of the list.
- Authentication, users and per-user task lists: anyone who can reach the service may create and list tasks, in every environment it is deployed to (decided 2026-12-03; possible follow-up spec).
- Due times and time zones (a due date is a calendar date only).
- A limit on the number of stored tasks.

## Assumptions

- **A1** The endpoints are `POST /tasks` and `GET /tasks`, and fields use snake_case: `id`, `title`, `due_date` (other option: `/api/v1/tasks`, camelCase `dueDate`; affects AC-001.1 to AC-001.7).
- **A2** `id` is an opaque server-assigned string, unique within a running instance (other option: incrementing integer; affects AC-001.1, AC-001.3).
- **A3** A due date is an ISO 8601 calendar date `YYYY-MM-DD`; dates in the past are accepted (other option: reject past dates; affects AC-001.1, AC-001.6).
- **A4** A title is 1 to 200 characters after trimming surrounding whitespace and is stored and returned trimmed (other option: store the title exactly as sent, or a different maximum length; affects AC-001.5).
- **A5** Invalid input is answered with `422` and an error body naming the offending field, as the framework's validation errors do (other option: `400`; affects AC-001.5, AC-001.6, AC-001.7).
- **A6** The list is returned in creation order, oldest first, unpaginated (other option: newest first, or ordered by due date; affects AC-001.3).
- **A7** Unknown fields in a create request are ignored (other option: reject with `422`; affects AC-001.1).
- **A8** No created timestamp or status field is part of a task in this spec (other option: add `created_at` and `done`; affects AC-001.1, AC-001.3).

## Open questions

- ~~May anyone who can reach the service create and list tasks, without authentication? (suggested: yes, no authentication in this spec, which leaves the service open in every environment it is deployed to; affects AC-001.1, AC-001.3)~~ Answered 2026-12-03: yes, no authentication; the service is open in every environment it is deployed to. Folded into Non-goals.

<!-- Priority levels (spec 196) for the product-manager's PRIORITY line: P0 an outage, data loss, a security problem, or something that blocks all other work; P1 a normal bug or feature; the fallback when nothing signals urgency; P2 cosmetic, a convenience, or something with an easy workaround. A reason is "P<n>: <phrase>", one of: P0: outage, data loss, security problem, blocks all other work; P1: normal bug or feature; P2: cosmetic, convenience, easy workaround. -->

## Changelog

- 2026-12-03 created
- 2026-12-03 priority P1 proposed: P1: normal bug or feature
- 2026-12-03 amended: open question on authentication answered (no authentication, open in every deployed environment), folded into Non-goals
- 2026-12-03 approved
- 2026-12-03 building
- 2026-12-03 done
- 2026-12-03 AC-001.4 superseded by AC-002.2
