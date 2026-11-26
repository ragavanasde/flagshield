"""Opt-in checkout demo test using real Sandbox evaluation and M3 restoration."""

from __future__ import annotations

import asyncio
import os

import httpx
import pytest

from backend.app.config import FlagsmithSettings
from backend.app.flagsmith import FlagsmithClient, FlagsmithError, SandboxSnapshot
from backend.app.sandbox import temporary_sandbox_configuration
from demo.app import app

FEATURE_NAMES = ("checkout_v2", "smart_discount", "express_delivery")


async def _restore_if_needed(
    client: FlagsmithClient,
    snapshot: SandboxSnapshot,
) -> None:
    original = {flag.name: flag.enabled for flag in snapshot.flags}
    try:
        await client.verify_boolean_configuration(
            original,
            expected_environment=snapshot.environment,
        )
        return
    except FlagsmithError:
        pass

    failures: list[str] = []
    for flag in snapshot.flags:
        try:
            await client.set_snapshot_flag_enabled(
                snapshot.environment,
                flag,
                flag.enabled,
            )
        except FlagsmithError:
            failures.append(flag.name)
    await client.verify_boolean_configuration(
        original,
        expected_environment=snapshot.environment,
    )
    assert not failures, f"Emergency restoration failed for: {failures}"


@pytest.mark.demo_integration
def test_real_checkout_configurations_and_restoration() -> None:
    if os.getenv("RUN_DEMO_INTEGRATION") != "1":
        pytest.skip("Set RUN_DEMO_INTEGRATION=1 to run real checkout tests.")

    cases = [
        (
            "all_off",
            {
                "checkout_v2": False,
                "smart_discount": False,
                "express_delivery": False,
            },
            1000,
            1000,
        ),
        (
            "checkout_v2_only",
            {
                "checkout_v2": True,
                "smart_discount": False,
                "express_delivery": False,
            },
            1000,
            1000,
        ),
        (
            "smart_discount_only",
            {
                "checkout_v2": False,
                "smart_discount": True,
                "express_delivery": False,
            },
            900,
            900,
        ),
        (
            "checkout_v2_and_smart_discount",
            {
                "checkout_v2": True,
                "smart_discount": True,
                "express_delivery": False,
            },
            800,
            900,
        ),
    ]

    async def scenario() -> None:
        settings = FlagsmithSettings.from_env()
        async with FlagsmithClient(settings) as management_client:
            original_snapshot = await management_client.capture_boolean_snapshot(
                FEATURE_NAMES
            )
            assert original_snapshot.environment.name == "Sandbox"
            assert original_snapshot.environment.id == 3
            assert original_snapshot.environment.project_id == 1
            original = {
                flag.name: flag.enabled for flag in original_snapshot.flags
            }

            demo_transport = httpx.ASGITransport(app=app)
            try:
                async with httpx.AsyncClient(
                    transport=demo_transport,
                    base_url="http://demo.test",
                ) as demo_client:
                    for name, configuration, expected_demo, expected_correct in cases:
                        async with temporary_sandbox_configuration(
                            management_client,
                            configuration,
                        ):
                            response = await demo_client.post(
                                "/checkout", json={"subtotal": 1000}
                            )
                            assert response.status_code == 200
                            payload = response.json()
                            actual = payload["payable_total"]
                            print(
                                f"configuration={name} actual={actual} "
                                f"expected_demo={expected_demo} "
                                f"financially_correct={expected_correct}"
                            )
                            assert actual == expected_demo
                            assert payload["feature_states"] == configuration
                            if name == "checkout_v2_and_smart_discount":
                                assert actual != expected_correct
                            else:
                                assert actual == expected_correct

                        await management_client.verify_boolean_configuration(
                            original,
                            expected_environment=original_snapshot.environment,
                        )
            finally:
                await _restore_if_needed(management_client, original_snapshot)

            final_flags = await management_client.normalized_flags()
            final = {flag["name"]: flag["enabled"] for flag in final_flags}
            assert {name: final[name] for name in FEATURE_NAMES} == original

    asyncio.run(scenario())
