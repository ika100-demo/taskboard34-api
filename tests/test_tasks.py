"""Acceptance tests for spec 001: create and list tasks in memory."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard34_api.main import app


@pytest.fixture()
def store() -> Iterator[Any]:
    """A fresh, empty TaskStore wired in through the dependency override."""
    from taskboard34_api.tasks import TaskStore, get_task_store

    fresh = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: fresh
    try:
        yield fresh
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _locs(response: Any) -> list[Any]:
    return [entry["loc"][-1] for entry in response.json()["detail"]]


def _list(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/tasks")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    return body


def test_create_task_with_due_date(client: TestClient, store: Any) -> None:  # AC-001.1
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": "2027-01-15"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2027-01-15"


def test_create_task_without_due_date(client: TestClient, store: Any) -> None:  # AC-001.2
    response = client.post("/tasks", json={"title": "Call Bob"})
    assert response.status_code == 201
    assert response.json()["due_date"] is None


def test_list_returns_tasks_in_creation_order(client: TestClient, store: Any) -> None:  # AC-001.3
    created = [
        client.post("/tasks", json=payload).json()
        for payload in (
            {"title": "A", "due_date": "2027-01-01"},
            {"title": "B"},
            {"title": "C", "due_date": "2027-03-03"},
        )
    ]
    assert _list(client) == created
    assert [t["title"] for t in created] == ["A", "B", "C"]


def test_list_is_empty_without_tasks(client: TestClient, store: Any) -> None:  # AC-001.4
    response = client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"due_date": "2027-01-15"},
        {"title": 42},
        {"title": None},
        {"title": ["x"]},
        {"title": ""},
        {"title": "   "},
        {"title": "\t\n "},
        {"title": "x" * 201},
    ],
    ids=["missing", "missing-date", "int", "null", "list", "empty", "spaces", "ws", "too-long"],
)
def test_invalid_title_is_422(client: TestClient, store: Any, payload: dict) -> None:  # AC-001.5
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    assert "title" in _locs(response)
    assert _list(client) == []


def test_title_of_200_chars_is_accepted(client: TestClient, store: Any) -> None:  # AC-001.5
    response = client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200


def test_title_limit_applies_after_trimming(client: TestClient, store: Any) -> None:  # AC-001.5
    response = client.post("/tasks", json={"title": " " + "x" * 200 + " "})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200
    assert [t["title"] for t in _list(client)] == ["x" * 200]


def test_title_of_201_chars_after_trimming_is_rejected(
    client: TestClient, store: Any
) -> None:  # AC-001.5
    response = client.post("/tasks", json={"title": " " + "x" * 201 + " "})
    assert response.status_code == 422
    assert "title" in _locs(response)
    assert _list(client) == []


@pytest.mark.parametrize(
    "due_date",
    ["15.01.2027", "2027-02-30", 42, "", "2027-1-5", "2027-01-15T10:00:00", True],
    ids=["dotted", "nonexistent", "int", "empty", "short", "datetime", "bool"],
)
def test_invalid_due_date_is_422(client: TestClient, store: Any, due_date: Any) -> None:  # AC-001.6
    response = client.post("/tasks", json={"title": "Buy milk", "due_date": due_date})
    assert response.status_code == 422
    assert "due_date" in _locs(response)
    assert _list(client) == []


def test_invalid_json_body_is_422(client: TestClient, store: Any) -> None:  # AC-001.7
    response = client.post(
        "/tasks", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert any(entry["type"] == "json_invalid" for entry in response.json()["detail"])
    assert _list(client) == []


@pytest.mark.parametrize(
    "body",
    [b"[]", b'"x"', b"1", b"null"],
    ids=["array", "string", "int", "null"],
)
def test_non_object_body_is_422(client: TestClient, store: Any, body: bytes) -> None:  # AC-001.7
    response = client.post("/tasks", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert _list(client) == []
