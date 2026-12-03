"""Smoke tests for spec 001 (AC-001.1, AC-001.3); they reach the service only by its base URL."""

from __future__ import annotations

import uuid

import httpx
import pytest


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(
        smoke_base_url + "/tasks", json={"title": title, "due_date": "2027-01-15"}, timeout=10
    )
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str) and body["id"]
    assert body["title"] == title
    assert body["due_date"] == "2027-01-15"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_tasks_in_creation_order(smoke_base_url: str) -> None:  # AC-001.3
    created = []
    for _ in range(3):
        response = httpx.post(
            smoke_base_url + "/tasks", json={"title": f"smoke-{uuid.uuid4()}"}, timeout=10
        )
        assert response.status_code == 201
        created.append(response.json())
    listing = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert listing.status_code == 200
    ids = [t["id"] for t in listing.json()]
    positions = [ids.index(t["id"]) for t in created]
    assert positions == sorted(positions)
    by_id = {t["id"]: t for t in listing.json()}
    for task in created:
        assert by_id[task["id"]] == task


@pytest.mark.smoke
def test_smoke_list_tasks_is_a_json_array(smoke_base_url: str) -> None:  # AC-001.3
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    assert isinstance(response.json(), list)
