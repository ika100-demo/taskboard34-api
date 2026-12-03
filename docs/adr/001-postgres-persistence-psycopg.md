# ADR-001: Postgres persistence psycopg

**Status:** Proposed (2026-12-03)

## Context

Spec 002 persists tasks in Postgres. The model is one table and two statements, and the runtime image is slim. A hung database must yield a 503 within 6 seconds, so the server must enforce a statement timeout.

## Decision

Persist service state in Postgres via psycopg 3 with plain SQL, one short-lived connection per request

## Consequences

No ORM and no migration tool: the table is created idempotently, and a later schema change brings a migration tool and an ADR. The `psycopg[binary]` wheel ships libpq, so the image needs no apt packages. Without a pool, each request pays for a connection, but `statement_timeout` is guaranteed. Tests need Docker (testcontainers).
