"""Safety tests for temporary Sandbox feature configurations."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
import pytest

from backend.app.config import FlagsmithSettings
from backend.app.flagsmith import (
    EnvironmentVerificationError,
    FlagsmithClient,
    UnsupportedFeatureError,
    UnknownFeatureError,
)
from backend.app.sandbox import (
    ConcurrentExecutionError,
    InvalidBooleanConfigurationError,
    PartialUpdateError,
    RestorationError,
    TemporaryConfigurationSession,
    temporary_sandbox_configuration,
)


def settings() -> FlagsmithSettings:
    return FlagsmithSettings(
        base_url="http://flagsmith.test/api/v1",
        project_id=1,
        sandbox_name="Sandbox",
        environment_key="sandbox-environment-key",
        management_api_key="management-api-key",
    )


class FakeFlagsmith:
    """Stateful read/write HTTPX mock with controllable failures."""

    def __init__(self) -> None:
        self.environment = {"id": 7, "name": "Sandbox", "project": 1}
        self.features = [
            {
                "id": 11,
                "uuid": "feature-uuid-11",
                "name": "checkout_v2",
                "type": "STANDARD",
                "project": 1,
                "is_archived": False,
            },
            {
                "id": 12,
                "uuid": "feature-uuid-12",
                "name": "smart_discount",
                "type": "STANDARD",
                "project": 1,
                "is_archived": False,
            },
        ]
        self.states: dict[int, dict[str, Any]] = {
            101: {
                "id": 101,
                "feature": 11,
                "environment": 7,
                "identity": None,
                "feature_segment": None,
                "enabled": False,
                "feature_state_value": "preserve-checkout-value",
                "multivariate_feature_state_values": [{"id": 1001}],
            },
            102: {
                "id": 102,
                "feature": 12,
                "environment": 7,
                "identity": None,
                "feature_segment": None,
                "enabled": False,
                "feature_state_value": "preserve-discount-value",
                "multivariate_feature_state_values": [{"id": 1002}],
            },
        }
        self.patch_requests: list[tuple[int, dict[str, Any]]] = []
        self.fail_patch: Callable[[int, bool, int], bool] = (
            lambda _state_id, _enabled, _call: False
        )
        self.flags_calls = 0
        self.mismatched_evaluation_calls: set[int] = set()

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        if path == "/api/v1/environments/sandbox-environment-key/" and method == "GET":
            return httpx.Response(200, json=self.environment)
        if path == "/api/v1/projects/1/features/" and method == "GET":
            return httpx.Response(
                200,
                json={
                    "count": len(self.features),
                    "next": None,
                    "previous": None,
                    "results": self.features,
                },
            )
        if (
            path
            == "/api/v1/environments/sandbox-environment-key/featurestates/"
            and method == "GET"
        ):
            return httpx.Response(
                200,
                json={
                    "count": len(self.states),
                    "next": None,
                    "previous": None,
                    "results": list(self.states.values()),
                },
            )
        prefix = "/api/v1/environments/sandbox-environment-key/featurestates/"
        if path.startswith(prefix) and path.endswith("/"):
            state_id = int(path.removeprefix(prefix).removesuffix("/"))
            state = self.states[state_id]
            if method == "GET":
                return httpx.Response(200, json=state)
            if method == "PATCH":
                body = json.loads(request.content)
                self.patch_requests.append((state_id, body))
                enabled = body.get("enabled")
                if self.fail_patch(state_id, enabled, len(self.patch_requests)):
                    return httpx.Response(500, json={"detail": "sensitive failure"})
                state["enabled"] = enabled
                return httpx.Response(
                    200,
                    json={"feature": state["feature"], "enabled": enabled},
                )
        if path == "/api/v1/flags/" and method == "GET":
            self.flags_calls += 1
            mismatch = self.flags_calls in self.mismatched_evaluation_calls
            flags = []
            for index, feature in enumerate(self.features):
                state = next(
                    state
                    for state in self.states.values()
                    if state["feature"] == feature["id"]
                )
                enabled = state["enabled"]
                if mismatch and index == 0:
                    enabled = not enabled
                flags.append(
                    {
                        "feature": {
                            "id": feature["id"],
                            "name": feature["name"],
                            "type": feature["type"],
                        },
                        "enabled": enabled,
                        "feature_state_value": state["feature_state_value"],
                    }
                )
            return httpx.Response(200, json=flags)
        raise AssertionError(f"Unexpected request: {method} {path}")


async def execute(
    fake: FakeFlagsmith,
    configuration: dict[str, Any],
    callback: Callable[[FlagsmithClient, TemporaryConfigurationSession], Awaitable[None]]
    | None = None,
) -> TemporaryConfigurationSession:
    transport = httpx.MockTransport(fake.handler)
    async with httpx.AsyncClient(
        base_url="http://flagsmith.test/api/v1/", transport=transport
    ) as http_client:
        client = FlagsmithClient(settings(), http_client=http_client)
        async with temporary_sandbox_configuration(client, configuration) as session:
            if callback is not None:
                await callback(client, session)
        return session


def test_successful_mutation_and_restoration() -> None:
    fake = FakeFlagsmith()

    async def verify_active(
        _client: FlagsmithClient, session: TemporaryConfigurationSession
    ) -> None:
        assert fake.states[101]["enabled"] is True
        assert session.applied == ("checkout_v2",)

    session = asyncio.run(
        execute(fake, {"checkout_v2": True}, callback=verify_active)
    )

    assert fake.states[101]["enabled"] is False
    assert session.restoration is not None
    assert session.restoration.succeeded is True
    assert session.restoration.restored == ("checkout_v2",)


def test_unchanged_flag_requires_no_write() -> None:
    fake = FakeFlagsmith()

    session = asyncio.run(execute(fake, {"checkout_v2": False}))

    assert session.applied == ()
    assert fake.patch_requests == []
    assert session.restoration is not None and session.restoration.verified


def test_feature_state_identifier_is_resolved_dynamically() -> None:
    fake = FakeFlagsmith()
    fake.features[0]["id"] = 44
    state = fake.states.pop(101)
    state["id"] = 909
    state["feature"] = 44
    fake.states[909] = state

    asyncio.run(execute(fake, {"checkout_v2": True}))

    assert [state_id for state_id, _body in fake.patch_requests] == [909, 909]


def test_patch_preserves_feature_value_and_metadata() -> None:
    fake = FakeFlagsmith()
    original_value = fake.states[101]["feature_state_value"]
    original_multivariate = list(fake.states[101]["multivariate_feature_state_values"])

    asyncio.run(execute(fake, {"checkout_v2": True}))

    assert all(body.keys() == {"enabled"} for _state_id, body in fake.patch_requests)
    assert fake.states[101]["feature_state_value"] == original_value
    assert fake.states[101]["multivariate_feature_state_values"] == original_multivariate


@pytest.mark.parametrize("environment_name", ["Production", "Development"])
def test_non_sandbox_environment_is_rejected(environment_name: str) -> None:
    fake = FakeFlagsmith()
    fake.environment["name"] = environment_name

    with pytest.raises(EnvironmentVerificationError):
        asyncio.run(execute(fake, {"checkout_v2": True}))

    assert fake.patch_requests == []


def test_wrong_feature_state_environment_is_rejected() -> None:
    fake = FakeFlagsmith()
    fake.states[101]["environment"] = 2

    with pytest.raises(EnvironmentVerificationError):
        asyncio.run(execute(fake, {"checkout_v2": True}))

    assert fake.patch_requests == []


def test_unknown_and_unsupported_features_are_rejected() -> None:
    fake = FakeFlagsmith()
    with pytest.raises(UnknownFeatureError):
        asyncio.run(execute(fake, {"missing_flag": True}))

    fake.features[0]["type"] = "MULTIVARIATE"
    with pytest.raises(UnsupportedFeatureError):
        asyncio.run(execute(fake, {"checkout_v2": True}))

    assert fake.patch_requests == []


def test_invalid_boolean_configuration_is_rejected() -> None:
    fake = FakeFlagsmith()

    with pytest.raises(InvalidBooleanConfigurationError):
        asyncio.run(execute(fake, {"checkout_v2": 1}))

    assert fake.patch_requests == []


def test_restoration_occurs_after_callback_exception() -> None:
    fake = FakeFlagsmith()

    class CallbackFailure(RuntimeError):
        pass

    async def fail_callback(
        _client: FlagsmithClient, _session: TemporaryConfigurationSession
    ) -> None:
        assert fake.states[101]["enabled"] is True
        raise CallbackFailure("intentional test failure")

    with pytest.raises(CallbackFailure, match="intentional"):
        asyncio.run(
            execute(fake, {"checkout_v2": True}, callback=fail_callback)
        )

    assert fake.states[101]["enabled"] is False


def test_partially_applied_configuration_is_restored() -> None:
    fake = FakeFlagsmith()
    fake.fail_patch = (
        lambda state_id, enabled, _call: state_id == 102 and enabled is True
    )

    with pytest.raises(PartialUpdateError) as exc_info:
        asyncio.run(
            execute(fake, {"checkout_v2": True, "smart_discount": True})
        )

    assert exc_info.value.applied == ("checkout_v2",)
    assert fake.states[101]["enabled"] is False
    assert fake.states[102]["enabled"] is False


def test_restoration_verification_failure_is_reported() -> None:
    fake = FakeFlagsmith()
    fake.mismatched_evaluation_calls.add(3)

    with pytest.raises(RestorationError) as exc_info:
        asyncio.run(execute(fake, {"checkout_v2": True}))

    assert exc_info.value.report.verified is False
    assert fake.states[101]["enabled"] is False


def test_restoration_continues_after_individual_failure() -> None:
    fake = FakeFlagsmith()
    fake.fail_patch = (
        lambda state_id, enabled, _call: state_id == 101 and enabled is False
    )

    with pytest.raises(RestorationError) as exc_info:
        asyncio.run(
            execute(fake, {"checkout_v2": True, "smart_discount": True})
        )

    assert exc_info.value.report.failed == ("checkout_v2",)
    assert fake.states[101]["enabled"] is True
    assert fake.states[102]["enabled"] is False
    assert (102, {"enabled": False}) in fake.patch_requests


def test_concurrent_execution_is_rejected() -> None:
    fake = FakeFlagsmith()

    async def scenario() -> None:
        transport = httpx.MockTransport(fake.handler)
        async with httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/", transport=transport
        ) as http_client:
            client = FlagsmithClient(settings(), http_client=http_client)
            async with temporary_sandbox_configuration(
                client, {"checkout_v2": True}
            ):
                with pytest.raises(ConcurrentExecutionError):
                    async with temporary_sandbox_configuration(
                        client, {"smart_discount": True}
                    ):
                        pytest.fail("Concurrent context unexpectedly started.")

    asyncio.run(scenario())

    assert fake.states[101]["enabled"] is False
    assert fake.states[102]["enabled"] is False


def test_task_cancellation_still_restores_original_state() -> None:
    fake = FakeFlagsmith()

    async def scenario() -> None:
        transport = httpx.MockTransport(fake.handler)
        active = asyncio.Event()
        async with httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/", transport=transport
        ) as http_client:
            client = FlagsmithClient(settings(), http_client=http_client)

            async def worker() -> None:
                async with temporary_sandbox_configuration(
                    client, {"checkout_v2": True}
                ):
                    active.set()
                    await asyncio.Future()

            task = asyncio.create_task(worker())
            await active.wait()
            assert fake.states[101]["enabled"] is True
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(scenario())

    assert fake.states[101]["enabled"] is False
