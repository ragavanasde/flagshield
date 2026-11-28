"""FastAPI contract tests for M5 task creation and polling."""

from __future__ import annotations

import asyncio
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from backend.app.flagsmith import flagsmith_client_dependency
from backend.app.main import app, run_registry_dependency
from backend.app.runs import RunRegistry
from backend.tests.approval_helpers import StubApprovalClient, approved_request


def test_run_api_returns_id_and_supports_polling() -> None:
    async def executor(run, _profile):
        run.status = "passed"
        return run

    registry = RunRegistry(executor=executor)
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/tests/run",
                json=approved_request(["checkout_v2"]),
            )
            assert response.status_code == 202
            run_id = response.json()["run_id"]
            polled = client.get(f"/api/tests/runs/{run_id}")
            assert polled.status_code == 200
            assert polled.json()["planned_configuration_count"] == 2
            missing = client.get("/api/tests/runs/not-a-run")
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_run_api_returns_409_while_an_execution_is_active() -> None:
    async def executor(run, _profile):
        run.status = "running"
        await asyncio.sleep(60)
        return run

    registry = RunRegistry(executor=executor)
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            first = client.post(
                "/api/tests/run",
                json=approved_request(["checkout_v2"]),
            )
            assert first.status_code == 202
            second = client.post(
                "/api/tests/run",
                json=approved_request(["smart_discount"]),
            )
            assert second.status_code == 409
            client.portal.call(registry.shutdown)
    finally:
        app.dependency_overrides.clear()


def test_run_api_rejects_unknown_profiles_and_duplicate_flags() -> None:
    registry = RunRegistry()
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            unknown = client.post(
                "/api/tests/run",
                json=approved_request(["checkout_v2"], profile="unknown"),
            )
            assert unknown.status_code == 422
            duplicate = client.post(
                "/api/tests/run",
                json=approved_request(["checkout_v2", "checkout_v2"]),
            )
            assert duplicate.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_run_api_rejects_missing_approval_without_starting_execution() -> None:
    execution_started = False

    async def executor(run, _profile):
        nonlocal execution_started
        execution_started = True
        return run

    registry = RunRegistry(executor=executor)
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/tests/run",
                json={"profile": "checkout", "flags": ["checkout_v2"]},
            )
            assert response.status_code == 422
            assert registry.list_runs() == ()
            assert execution_started is False
    finally:
        app.dependency_overrides.clear()


def test_run_api_rejects_unacknowledged_approval_without_starting_execution() -> None:
    registry = RunRegistry()
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    request = approved_request(["checkout_v2"])
    request["approval"]["acknowledged"] = False  # type: ignore[index]
    try:
        with TestClient(app) as client:
            response = client.post("/api/tests/run", json=request)
            assert response.status_code == 422
            assert registry.list_runs() == ()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("profile",), "different-profile"),
        (("selected_flags",), ["smart_discount"]),
        (("planned_configuration_count",), 8),
        (("target", "environment_id"), 99),
        (("target", "environment_name"), "Development"),
        (("target", "project_id"), 99),
    ],
)
def test_run_api_rejects_mismatched_approval_scope(
    path: tuple[str, ...], value: object
) -> None:
    registry = RunRegistry()
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    request = deepcopy(approved_request(["checkout_v2"]))
    scope = request["approval"]["scope"]  # type: ignore[index]
    if len(path) == 1:
        scope[path[0]] = value  # type: ignore[index]
    else:
        scope[path[0]][path[1]] = value  # type: ignore[index]
    try:
        with TestClient(app) as client:
            response = client.post("/api/tests/run", json=request)
            assert response.status_code == 422
            assert "does not match" in response.json()["detail"]
            assert registry.list_runs() == ()
    finally:
        app.dependency_overrides.clear()
