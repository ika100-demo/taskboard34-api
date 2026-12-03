"""Shared pytest fixtures, including the real Postgres the task tests run against (spec 002)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard34_api.main import app


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[Any]:
    """A throwaway Postgres 16; DATABASE_URL points at it for the whole session."""
    from testcontainers.postgres import PostgresContainer

    previous = os.environ.get("DATABASE_URL")
    with PostgresContainer("postgres:16-alpine") as container:
        os.environ["DATABASE_URL"] = container.get_connection_url(driver=None)
        try:
            yield container
        finally:
            if previous is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = previous


@pytest.fixture(scope="session")
def database_url(postgres_container: Any) -> str:
    """The `postgresql://` URL of the test database."""
    return str(postgres_container.get_connection_url(driver=None))


@pytest.fixture(autouse=True)
def _empty_tasks_table(request: pytest.FixtureRequest) -> None:
    """Start every test with an empty tasks table (smoke tests talk to a deployed service)."""
    if request.node.get_closest_marker("smoke") is not None:
        return
    import psycopg

    from taskboard34_api.tasks import TaskStore

    url = request.getfixturevalue("database_url")
    TaskStore(url).ensure_schema()
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("TRUNCATE tasks RESTART IDENTITY")


@pytest.fixture()
def client(database_url: str) -> TestClient:
    """A TestClient for the FastAPI application (database fixture included)."""
    return TestClient(app)


@pytest.fixture()
def outage(postgres_container: Any) -> Any:
    """A context manager that pauses the database container: it accepts TCP, never answers."""
    wrapped = postgres_container.get_wrapped_container()

    @contextmanager
    def _outage() -> Iterator[None]:
        wrapped.pause()
        try:
            yield
        finally:
            try:
                wrapped.unpause()
            except Exception:  # already running
                pass

    return _outage
