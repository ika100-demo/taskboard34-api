"""Acceptance tests for spec 002: tasks in Postgres, outages, contract error bodies."""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard34_api.main import app

UNAVAILABLE = {
    "errors": [
        {
            "field": None,
            "rule": "database-unavailable",
            "message": "Tasks are unavailable. Please try again later.",
        }
    ]
}
TITLE_MESSAGE = "Title must be 1 to 200 characters"
CLOSED_PORT_DSN = "postgresql://u:p@127.0.0.1:1/x"


@pytest.fixture()
def instance(make_store: Any) -> Iterator[Any]:
    """Run the app against a fresh TaskStore(dsn); calling it again is a process restart."""
    from taskboard34_api.tasks import get_task_store

    def start(dsn: str | None = None) -> TestClient:
        fresh = make_store(dsn)
        app.dependency_overrides[get_task_store] = lambda: fresh
        return TestClient(app)

    try:
        yield start
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _list(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/tasks")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    return body


def test_tasks_survive_restart_in_order(instance: Any) -> None:  # AC-002.1
    first = instance()
    created = [
        first.post("/tasks", json=payload).json()
        for payload in (
            {"title": "A", "due_date": "2027-01-15"},
            {"title": "B"},
            {"title": "C"},
        )
    ]
    assert [t["title"] for t in created] == ["A", "B", "C"]
    assert created[0]["due_date"] == "2027-01-15"
    assert created[1]["due_date"] is None
    restarted = instance()
    assert _list(restarted) == created


def _tasks_table_exists(database_url: str) -> bool:
    import psycopg

    with psycopg.connect(database_url, autocommit=True) as conn:
        row = conn.execute("SELECT to_regclass('public.tasks') IS NOT NULL").fetchone()
    return bool(row and row[0])


def test_empty_database_lists_empty_array(instance: Any, database_url: str) -> None:  # AC-002.2
    client = instance()
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []
    assert _tasks_table_exists(database_url)


def test_empty_database_lists_empty_array_after_restart(  # AC-002.2
    instance: Any, database_url: str
) -> None:
    assert _list(instance()) == []
    assert _tasks_table_exists(database_url)
    assert _list(instance()) == []
    assert _tasks_table_exists(database_url)


def test_second_instance_sees_task_of_first(instance: Any) -> None:  # AC-002.3
    first = instance()
    created = first.post("/tasks", json={"title": "Shared", "due_date": "2027-05-06"})
    assert created.status_code == 201
    second = instance()
    assert _list(second) == [created.json()]


def test_ids_are_unique_across_instances(instance: Any) -> None:  # AC-002.3
    a = instance().post("/tasks", json={"title": "one"}).json()
    b = instance().post("/tasks", json={"title": "two"}).json()
    assert a["id"] != b["id"]
    assert [t["title"] for t in _list(instance())] == ["one", "two"]


def test_unreachable_database_refused_is_503(instance: Any) -> None:  # AC-002.4
    client = instance(CLOSED_PORT_DSN)
    for response in (client.get("/tasks"), client.post("/tasks", json={"title": "x"})):
        assert response.status_code == 503
        assert response.json() == UNAVAILABLE


def test_hanging_db_is_503_within_6s(client: TestClient, outage: Any) -> None:  # AC-002.4
    with outage():
        started = time.monotonic()
        posted = client.post("/tasks", json={"title": "lost"})
        post_seconds = time.monotonic() - started
        started = time.monotonic()
        listed = client.get("/tasks")
        list_seconds = time.monotonic() - started
    assert posted.status_code == 503
    assert posted.json() == UNAVAILABLE
    assert post_seconds <= 6
    assert listed.status_code == 503
    assert listed.json() == UNAVAILABLE
    assert list_seconds <= 6
    assert _list(client) == []


def test_ready_503_in_outage_then_recovers(client: TestClient, outage: Any) -> None:  # AC-002.5
    before = client.post("/tasks", json={"title": "before", "due_date": "2027-02-02"})
    assert before.status_code == 201
    with outage():
        ready = client.get("/ready")
        assert ready.status_code == 503
        assert ready.json() == UNAVAILABLE
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200
    after = client.post("/tasks", json={"title": "after"})
    assert after.status_code == 201
    assert _list(client) == [before.json(), after.json()]


def test_ready_is_503_when_port_is_closed(instance: Any) -> None:  # AC-002.5
    response = instance(CLOSED_PORT_DSN).get("/ready")
    assert response.status_code == 503
    assert response.json() == UNAVAILABLE


@pytest.mark.parametrize(
    ("payload", "rule"),
    [
        ({}, "title-required"),
        ({"due_date": "2027-01-15"}, "title-required"),
        ({"title": None}, "title-required"),
        ({"title": 42}, "title-required"),
        ({"title": True}, "title-required"),
        ({"title": ["x"]}, "title-required"),
        ({"title": {"a": 1}}, "title-required"),
        ({"title": ""}, "title-min-length"),
        ({"title": "   "}, "title-min-length"),
        ({"title": "\t\n "}, "title-min-length"),
        ({"title": "x" * 201}, "title-max-length"),
        ({"title": " " + "x" * 201 + " "}, "title-max-length"),
    ],
)
def test_invalid_title_is_422_with_rule(
    instance: Any, payload: dict[str, Any], rule: str
) -> None:  # AC-002.6
    client = instance()
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    expected = {"errors": [{"field": "title", "rule": rule, "message": TITLE_MESSAGE}]}
    assert response.json() == expected
    assert _list(client) == []


def test_invalid_title_is_422_while_database_is_down(instance: Any) -> None:  # AC-002.6
    response = instance(CLOSED_PORT_DSN).post("/tasks", json={"title": ""})
    assert response.status_code == 422
    body = response.json()
    assert "errors" in body
    assert body["errors"][0]["rule"] == "title-min-length"


@pytest.mark.parametrize(
    "due_date",
    ["15.01.2027", "2027-02-30", 42, "", "2027-1-5", "2027-01-15T10:00:00", True, ["x"]],
    ids=["dotted", "nonexistent", "int", "empty", "short", "datetime", "bool", "list"],
)
def test_invalid_due_date_is_422_with_rule(instance: Any, due_date: Any) -> None:  # AC-002.7
    client = instance()
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": due_date})
    assert response.status_code == 422
    assert response.json() == {
        "errors": [
            {
                "field": "due_date",
                "rule": "due-date-format",
                "message": "Due date must be a date in the form YYYY-MM-DD",
            }
        ]
    }
    assert _list(client) == []


def test_title_and_due_date_errors_are_both_reported(instance: Any) -> None:  # AC-002.7
    client = instance()
    response = client.post("/tasks", json={"title": "", "due_date": "nope"})
    assert response.status_code == 422
    assert "errors" in response.json()
    errors = response.json()["errors"]
    assert [(e["field"], e["rule"]) for e in errors] == [
        ("title", "title-min-length"),
        ("due_date", "due-date-format"),
    ]
    assert all(e["message"] for e in errors)
    assert _list(client) == []


@pytest.mark.parametrize(
    "body",
    [b"{not json", b"[]", b'"x"', b"1", b"null", b""],
    ids=["invalid-json", "array", "string", "int", "null", "empty"],
)
def test_non_object_body_is_422_body_json(instance: Any, body: bytes) -> None:  # AC-002.7
    client = instance()
    response = client.post("/tasks", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json() == {
        "errors": [
            {
                "field": "body",
                "rule": "body-json",
                "message": "Request body must be a JSON object",
            }
        ]
    }
    assert _list(client) == []
