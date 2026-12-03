"""Postgres access: short-lived connections, schema creation and a readiness ping."""

from __future__ import annotations

import os
from typing import Any

import psycopg
import structlog

logger = structlog.get_logger()

# libpq applies connect_timeout to each resolved address (localhost = ::1 and 127.0.0.1),
# so 2 s keeps a dual-stack connect attempt under 6 s (worst case 4 s).
CONNECT_TIMEOUT_S = 2
STATEMENT_TIMEOUT_MS = 3000
READY_TIMEOUT_S = 2
READY_STATEMENT_TIMEOUT_MS = 2000

_SCHEMA_LOCK_KEY = 340002


class DatabaseUnavailableError(Exception):
    """The database is unreachable, timed out or the connection was lost."""


def connect(
    dsn: str | None = None,
    *,
    timeout_s: int = CONNECT_TIMEOUT_S,
    statement_timeout_ms: int = STATEMENT_TIMEOUT_MS,
) -> psycopg.Connection[tuple[Any, ...]]:
    """Open one connection; an empty DSN lets libpq use the PG* variables."""
    conninfo = dsn if dsn is not None else os.environ.get("DATABASE_URL", "")
    try:
        return psycopg.connect(
            conninfo,
            connect_timeout=timeout_s,
            options=f"-c statement_timeout={statement_timeout_ms}",
            application_name="taskboard34-api",
        )
    except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
        logger.warning("database_unavailable", error=type(exc).__name__)
        raise DatabaseUnavailableError from exc


def ensure_schema(conn: psycopg.Connection[Any]) -> None:
    """Create the tasks table in one transaction, serialised across instances."""
    try:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_KEY,))
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    seq      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    id       text NOT NULL UNIQUE,
                    title    text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
                    due_date date
                )
                """
            )
    except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
        logger.warning("database_unavailable", error=type(exc).__name__)
        raise DatabaseUnavailableError from exc


def ping(dsn: str | None = None) -> bool:
    """True when `SELECT 1` succeeds within the readiness timeouts."""
    try:
        with connect(
            dsn,
            timeout_s=READY_TIMEOUT_S,
            statement_timeout_ms=READY_STATEMENT_TIMEOUT_MS,
        ) as conn:
            conn.execute("SELECT 1")
    except DatabaseUnavailableError:
        return False
    except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
        logger.warning("database_unavailable", error=type(exc).__name__)
        return False
    return True
