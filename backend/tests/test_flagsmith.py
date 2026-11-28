"""Tests for the read-only Flagsmith integration."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.config import ConfigurationError, FlagsmithSettings
from backend.app.flagsmith import (
    EnvironmentVerificationError,
    FlagsmithAuthenticationError,
    FlagsmithClient,
    FlagsmithUnavailableError,
    flagsmith_client_dependency,
)
from backend.app.main import app


def settings(**overrides: Any) -> FlagsmithSettings:
    values = {
        "base_url": "http://flagsmith.test/api/v1",
        "project_id": 1,
        "sandbox_name": "Sandbox",
        "environment_key": "sandbox-environment-key",
        "management_api_key": "management-api-key",
    }
    values.update(overrides)
    return FlagsmithSettings(**values)


def run_with_transport(
    handler: Callable[[httpx.Request], httpx.Response],
    operation: Callable[[FlagsmithClient], Coroutine[Any, Any, Any]],
) -> Any:
    async def scenario() -> Any:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/", transport=transport
        ) as http_client:
            client = FlagsmithClient(settings(), http_client=http_client)
            return await operation(client)

    return asyncio.run(scenario())


def environment_payload(name: str = "Sandbox", project: int = 1) -> dict[str, Any]:
    return {"id": 7, "name": name, "project": project}


def test_successful_connection() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/environments/sandbox-environment-key/"
        assert request.headers["Authorization"] == "Api-Key management-api-key"
        return httpx.Response(200, json=environment_payload())

    result = run_with_transport(handler, lambda client: client.connection_status())

    assert result == {
        "connected": True,
        "environment_id": 7,
        "project_id": 1,
        "environment": "Sandbox",
    }


def test_flag_discovery_is_paginated_and_normalized() -> None:
    features = [
        {
            "id": 11,
            "uuid": "feature-uuid-11",
            "name": "checkout_v2",
            "type": "STANDARD",
        },
        {
            "id": 12,
            "uuid": "feature-uuid-12",
            "name": "smart_discount",
            "type": "STANDARD",
        },
        {
            "id": 13,
            "uuid": "feature-uuid-13",
            "name": "express_delivery",
            "type": "STANDARD",
        },
    ]
    states = [
        {"id": 101, "feature": 11, "environment": 7, "enabled": False},
        {"id": 102, "feature": 12, "environment": 7, "enabled": False},
        {"id": 103, "feature": 13, "environment": 7, "enabled": False},
    ]
    flags = [
        {
            "feature": {"id": feature["id"], "name": feature["name"], "type": "STANDARD"},
            "enabled": False,
            "feature_state_value": None,
        }
        for feature in features
    ]
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.method == "GET"
        path = request.url.path
        if path == "/api/v1/environments/sandbox-environment-key/":
            return httpx.Response(200, json=environment_payload())
        if path == "/api/v1/projects/1/features/":
            assert request.headers["Authorization"] == "Api-Key management-api-key"
            if request.url.params["page"] == "1":
                return httpx.Response(
                    200,
                    json={"count": 3, "next": "page=2", "previous": None, "results": features[:2]},
                )
            return httpx.Response(
                200,
                json={"count": 3, "next": None, "previous": "page=1", "results": features[2:]},
            )
        if path == "/api/v1/environments/sandbox-environment-key/featurestates/":
            if request.url.params["page"] == "1":
                return httpx.Response(
                    200,
                    json={"count": 3, "next": "page=2", "previous": None, "results": states[:1]},
                )
            return httpx.Response(
                200,
                json={"count": 3, "next": None, "previous": "page=1", "results": states[1:]},
            )
        if path == "/api/v1/flags/":
            assert request.headers["X-Environment-Key"] == "sandbox-environment-key"
            assert "Authorization" not in request.headers
            return httpx.Response(200, json=flags)
        raise AssertionError(f"Unexpected request path: {path}")

    result = run_with_transport(handler, lambda client: client.normalized_flags())

    assert [flag["name"] for flag in result] == [
        "checkout_v2",
        "express_delivery",
        "smart_discount",
    ]
    assert all(flag["enabled"] is False for flag in result)
    assert {flag["feature_id"] for flag in result} == {11, 12, 13}
    assert {flag["feature_state_id"] for flag in result} == {101, 102, 103}
    assert all(request.method == "GET" for request in requests)


def test_invalid_credentials_are_sanitized() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"detail": "secret upstream detail"})

    with pytest.raises(
        FlagsmithAuthenticationError,
        match="rejected the configured credentials",
    ):
        run_with_transport(handler, lambda client: client.connection_status())


def test_server_unavailable_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(FlagsmithUnavailableError, match="service is unavailable"):
        run_with_transport(handler, lambda client: client.connection_status())


def test_missing_configuration_is_rejected() -> None:
    with pytest.raises(ConfigurationError, match="FLAGSMITH_BASE_URL"):
        FlagsmithSettings.from_env(environ={})


@pytest.mark.parametrize(
    ("name", "project"),
    [("Development", 1), ("Sandbox", 999)],
)
def test_environment_mismatch_fails_closed(name: str, project: int) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=environment_payload(name=name, project=project))

    with pytest.raises(EnvironmentVerificationError):
        run_with_transport(handler, lambda client: client.connection_status())


def test_production_is_rejected_as_a_testing_target() -> None:
    with pytest.raises(ConfigurationError, match="exactly 'Sandbox'"):
        settings(sandbox_name="Production")


def test_fastapi_endpoints_return_sanitized_data() -> None:
    class StubClient:
        settings = settings()

        async def connection_status(self) -> dict[str, object]:
            return {
                "connected": True,
                "environment_id": 7,
                "project_id": 1,
                "environment": "Sandbox",
            }

        async def normalized_flags(self) -> list[dict[str, object]]:
            return [
                {
                    "feature_id": 11,
                    "feature_uuid": "feature-uuid-11",
                    "feature_state_id": 101,
                    "name": "checkout_v2",
                    "enabled": False,
                }
            ]

    async def override_client() -> Any:
        yield StubClient()

    app.dependency_overrides[flagsmith_client_dependency] = override_client
    try:
        with TestClient(app) as client:
            status_response = client.get("/api/flagsmith/status")
            flags_response = client.get("/api/flagsmith/flags")
    finally:
        app.dependency_overrides.clear()

    assert status_response.status_code == 200
    assert status_response.json() == {
        "connected": True,
        "environment_id": 7,
        "project_id": 1,
        "environment": "Sandbox",
    }
    assert flags_response.status_code == 200
    assert flags_response.json()["flags"][0]["name"] == "checkout_v2"


def test_fastapi_missing_configuration_response_is_sanitized() -> None:
    async def missing_configuration() -> Any:
        raise ConfigurationError("sensitive configuration detail")
        yield

    app.dependency_overrides[flagsmith_client_dependency] = missing_configuration
    try:
        with TestClient(app) as client:
            response = client.get("/api/flagsmith/status")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Flagsmith integration is not configured correctly."
    }
