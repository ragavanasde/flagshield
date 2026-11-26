"""Automated tests for the independent checkout demo application."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi.testclient import TestClient

from demo.app import app
from demo.flagsmith import (
    DemoFlagsmithSettings,
    EvaluatedFeatureStates,
    FlagsmithEvaluator,
    flagsmith_evaluator_dependency,
)


class StubEvaluator:
    def __init__(self, states: EvaluatedFeatureStates) -> None:
        self.states = states
        self.calls = 0

    async def evaluate(self) -> EvaluatedFeatureStates:
        self.calls += 1
        return self.states


def checkout_request(
    states: EvaluatedFeatureStates,
    subtotal: int = 1000,
) -> tuple[httpx.Response, StubEvaluator]:
    evaluator = StubEvaluator(states)

    async def override() -> AsyncIterator[StubEvaluator]:
        yield evaluator

    app.dependency_overrides[flagsmith_evaluator_dependency] = override
    try:
        with TestClient(app) as client:
            response = client.post("/checkout", json={"subtotal": subtotal})
    finally:
        app.dependency_overrides.clear()
    return response, evaluator


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    (
        "checkout_v2",
        "smart_discount",
        "express_delivery",
        "expected_discount",
        "expected_shipping",
        "expected_payable",
        "financially_correct_payable",
        "expected_version",
    ),
    [
        (False, False, False, 0, 0, 1000, 1000, "legacy"),
        (True, False, False, 0, 0, 1000, 1000, "v2"),
        (False, True, False, 100, 0, 900, 900, "legacy"),
        (False, False, True, 0, 100, 1100, 1100, "legacy"),
        (True, True, False, 200, 0, 800, 900, "v2"),
        (True, False, True, 0, 100, 1100, 1100, "v2"),
        (False, True, True, 100, 100, 1000, 1000, "legacy"),
        (True, True, True, 200, 100, 900, 1000, "v2"),
    ],
)
def test_all_boolean_configurations_have_independent_expected_values(
    checkout_v2: bool,
    smart_discount: bool,
    express_delivery: bool,
    expected_discount: int,
    expected_shipping: int,
    expected_payable: int,
    financially_correct_payable: int,
    expected_version: str,
) -> None:
    states = EvaluatedFeatureStates(
        checkout_v2=checkout_v2,
        smart_discount=smart_discount,
        express_delivery=express_delivery,
    )

    response, evaluator = checkout_request(states)

    assert response.status_code == 200
    assert response.json() == {
        "subtotal": 1000,
        "discount": expected_discount,
        "shipping_charge": expected_shipping,
        "payable_total": expected_payable,
        "checkout_version": expected_version,
        "feature_states": {
            "checkout_v2": checkout_v2,
            "smart_discount": smart_discount,
            "express_delivery": express_delivery,
        },
    }
    assert evaluator.calls == 1
    if checkout_v2 and smart_discount:
        assert expected_payable != financially_correct_payable
    else:
        assert expected_payable == financially_correct_payable


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"subtotal": 0},
        {"subtotal": -1},
        {"subtotal": 1.5},
        {"subtotal": "1000"},
        {"subtotal": True},
        {"subtotal": None},
        {"subtotal": 1000, "unexpected": "field"},
    ],
)
def test_checkout_rejects_invalid_input(body: dict[str, object]) -> None:
    evaluator = StubEvaluator(EvaluatedFeatureStates(False, False, False))

    async def override() -> AsyncIterator[StubEvaluator]:
        yield evaluator

    app.dependency_overrides[flagsmith_evaluator_dependency] = override
    try:
        with TestClient(app) as client:
            response = client.post("/checkout", json=body)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert evaluator.calls == 0


def test_discount_rounds_down_to_integer_minor_units() -> None:
    response, _evaluator = checkout_request(
        EvaluatedFeatureStates(False, True, False),
        subtotal=999,
    )

    assert response.status_code == 200
    assert response.json()["discount"] == 99
    assert response.json()["payable_total"] == 900


def test_flagsmith_connection_failure_returns_sanitized_503() -> None:
    def unavailable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async def override() -> AsyncIterator[FlagsmithEvaluator]:
        transport = httpx.MockTransport(unavailable)
        async with httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/", transport=transport
        ) as http_client:
            yield FlagsmithEvaluator(
                DemoFlagsmithSettings(
                    base_url="http://flagsmith.test/api/v1",
                    environment_key="environment-key",
                ),
                http_client=http_client,
            )

    app.dependency_overrides[flagsmith_evaluator_dependency] = override
    try:
        with TestClient(app) as client:
            response = client.post("/checkout", json={"subtotal": 1000})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Current checkout feature states are unavailable."
    }


def test_evaluator_uses_only_sdk_environment_authentication() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "feature": {"name": name, "type": "STANDARD"},
                    "enabled": False,
                    "feature_state_value": None,
                }
                for name in (
                    "checkout_v2",
                    "smart_discount",
                    "express_delivery",
                )
            ],
        )

    async def override() -> AsyncIterator[FlagsmithEvaluator]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/", transport=transport
        ) as http_client:
            yield FlagsmithEvaluator(
                DemoFlagsmithSettings(
                    base_url="http://flagsmith.test/api/v1",
                    environment_key="environment-key",
                ),
                http_client=http_client,
            )

    app.dependency_overrides[flagsmith_evaluator_dependency] = override
    try:
        with TestClient(app) as client:
            first = client.post("/checkout", json={"subtotal": 1000})
            second = client.post("/checkout", json={"subtotal": 1000})
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == second.status_code == 200
    assert len(requests) == 2
    assert all(request.url.path == "/api/v1/flags/" for request in requests)
    assert all(request.headers["X-Environment-Key"] == "environment-key" for request in requests)
    assert all("Authorization" not in request.headers for request in requests)
