"""Opt-in read-only integration test for the local Flagsmith server."""

from __future__ import annotations

import asyncio
import os

import pytest

from backend.app.config import FlagsmithSettings
from backend.app.flagsmith import FlagsmithClient


@pytest.mark.integration
def test_live_sandbox_connection_and_flags() -> None:
    if os.getenv("RUN_FLAGSMITH_INTEGRATION") != "1":
        pytest.skip("Set RUN_FLAGSMITH_INTEGRATION=1 to run the local integration test.")

    async def scenario() -> tuple[dict[str, object], list[dict[str, object]]]:
        settings = FlagsmithSettings.from_env()
        async with FlagsmithClient(settings) as client:
            status = await client.connection_status()
            flags = await client.normalized_flags()
        return status, flags

    status, flags = asyncio.run(scenario())

    assert status == {
        "connected": True,
        "project_id": 1,
        "environment": "Sandbox",
    }
    assert all(isinstance(flag["enabled"], bool) for flag in flags)
    assert all(flag["name"] for flag in flags)
