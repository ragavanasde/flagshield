"""FastAPI contract tests for M5 task creation and polling."""

from __future__ import annotations

import asyncio

from fastapi.testclient import TestClient

from backend.app.main import app, run_registry_dependency
from backend.app.runs import RunRegistry


def test_run_api_returns_id_and_supports_polling() -> None:
    async def executor(run, _profile):
        run.status = "passed"
        return run

    registry = RunRegistry(executor=executor)
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/tests/run",
                json={"profile": "checkout", "flags": ["checkout_v2"]},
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
    try:
        with TestClient(app) as client:
            first = client.post(
                "/api/tests/run",
                json={"profile": "checkout", "flags": ["checkout_v2"]},
            )
            assert first.status_code == 202
            second = client.post(
                "/api/tests/run",
                json={"profile": "checkout", "flags": ["smart_discount"]},
            )
            assert second.status_code == 409
            client.portal.call(registry.shutdown)
    finally:
        app.dependency_overrides.clear()


def test_run_api_rejects_unknown_profiles_and_duplicate_flags() -> None:
    registry = RunRegistry()
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    try:
        with TestClient(app) as client:
            unknown = client.post(
                "/api/tests/run",
                json={"profile": "unknown", "flags": ["checkout_v2"]},
            )
            assert unknown.status_code == 422
            duplicate = client.post(
                "/api/tests/run",
                json={
                    "profile": "checkout",
                    "flags": ["checkout_v2", "checkout_v2"],
                },
            )
            assert duplicate.status_code == 422
    finally:
        app.dependency_overrides.clear()
