"""Opt-in real mutation and restoration test for verified Sandbox only."""

from __future__ import annotations

import asyncio
import os

import pytest

from backend.app.config import FlagsmithSettings
from backend.app.flagsmith import FlagsmithClient
from backend.app.sandbox import temporary_sandbox_configuration


@pytest.mark.mutation_integration
def test_live_temporary_mutation_and_exception_restoration() -> None:
    if os.getenv("RUN_FLAGSMITH_MUTATION_INTEGRATION") != "1":
        pytest.skip(
            "Set RUN_FLAGSMITH_MUTATION_INTEGRATION=1 to run Sandbox mutation tests."
        )

    class IntentionalCallbackError(RuntimeError):
        pass

    async def evaluated_state(client: FlagsmithClient, name: str) -> bool:
        flags = await client.normalized_flags()
        matching = [flag for flag in flags if flag["name"] == name]
        assert len(matching) == 1
        enabled = matching[0]["enabled"]
        assert isinstance(enabled, bool)
        return enabled

    async def scenario() -> None:
        settings = FlagsmithSettings.from_env()
        async with FlagsmithClient(settings) as client:
            environment = await client.verify_environment()
            assert environment.name == "Sandbox"
            assert environment.id == 3
            assert environment.project_id == 1

            original = await evaluated_state(client, "checkout_v2")
            temporary = not original

            async with temporary_sandbox_configuration(
                client, {"checkout_v2": temporary}
            ) as session:
                assert session.snapshot.environment == environment
                assert await evaluated_state(client, "checkout_v2") is temporary
            assert session.restoration is not None
            assert session.restoration.succeeded
            assert await evaluated_state(client, "checkout_v2") is original

            with pytest.raises(IntentionalCallbackError):
                async with temporary_sandbox_configuration(
                    client, {"checkout_v2": temporary}
                ):
                    assert await evaluated_state(client, "checkout_v2") is temporary
                    raise IntentionalCallbackError("intentional restoration test")

            assert await evaluated_state(client, "checkout_v2") is original

            final_flags = await client.normalized_flags()
            final_by_name = {flag["name"]: flag["enabled"] for flag in final_flags}
            assert final_by_name["checkout_v2"] is original
            assert set(final_by_name) >= {
                "checkout_v2",
                "express_delivery",
                "smart_discount",
            }

    asyncio.run(scenario())
