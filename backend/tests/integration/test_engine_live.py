"""Opt-in real M5 engine test against Flagsmith Sandbox and demo port 8082."""

from __future__ import annotations

import asyncio
import json
import os

import pytest

from backend.app.checkout_profile import CHECKOUT_PROFILE
from backend.app.config import FlagsmithSettings
from backend.app.engine import CombinationTestEngine, create_test_run
from backend.app.flagsmith import FlagsmithClient, FlagsmithError, SandboxSnapshot
from backend.app.reports import build_risk_report, export_risk_report_json

FEATURE_NAMES = ("checkout_v2", "smart_discount", "express_delivery")


def _print_run_diagnostics(run) -> None:
    """Print only sanitized engine state when a live assertion fails."""
    print(
        "run_summary="
        f"status={run.status} planned={run.planned_configuration_count} "
        f"executed={run.executed_configuration_count} passed={run.passed_count} "
        f"failed={run.failed_count} errored={run.errored_count} "
        f"untested={run.untested_count} reason={run.failure_reason!r} "
        f"started_at={run.started_at} completed_at={run.completed_at}"
    )
    print(
        "restoration="
        f"attempted={run.restoration.attempted} "
        f"verified={run.restoration.verified} "
        f"restored_flags={run.restoration.restored_flags} "
        f"failed_flags={run.restoration.failed_flags}"
    )
    for index, item in enumerate(run.configurations):
        assertions = [
            {
                "field": assertion.field,
                "expected": assertion.expected,
                "actual": assertion.actual,
                "passed": assertion.passed,
                "reason": assertion.reason,
            }
            for assertion in item.assertions
        ]
        print(
            f"configuration_index={index} configuration={item.configuration} "
            f"status={item.status} stage={item.execution_stage} "
            f"evaluated={item.actual_evaluated_states} "
            f"http_status={item.http_status} duration_ms={item.response_duration_ms} "
            f"reason={item.failure_reason!r} assertions={assertions}"
        )


async def _emergency_restore(
    client: FlagsmithClient, snapshot: SandboxSnapshot
) -> None:
    original = {flag.name: flag.enabled for flag in snapshot.flags}
    try:
        await client.verify_boolean_configuration(
            original, expected_environment=snapshot.environment
        )
        return
    except FlagsmithError:
        pass
    for flag in snapshot.flags:
        await client.set_snapshot_flag_enabled(
            snapshot.environment, flag, flag.enabled
        )
    await client.verify_boolean_configuration(
        original, expected_environment=snapshot.environment
    )


@pytest.mark.engine_integration
def test_real_exhaustive_checkout_run_and_restoration() -> None:
    if os.getenv("RUN_FLAGSHIELD_ENGINE_INTEGRATION") != "1":
        pytest.skip(
            "Set RUN_FLAGSHIELD_ENGINE_INTEGRATION=1 to run the real M5 engine test."
        )

    async def scenario() -> None:
        settings = FlagsmithSettings.from_env()
        async with FlagsmithClient(settings) as client:
            original_snapshot = await client.capture_boolean_snapshot(FEATURE_NAMES)
            assert original_snapshot.environment.id == 3
            assert original_snapshot.environment.name == "Sandbox"
            assert original_snapshot.environment.project_id == 1
            original = {
                flag.name: flag.enabled for flag in original_snapshot.flags
            }
            try:
                run = create_test_run(CHECKOUT_PROFILE, list(FEATURE_NAMES))
                await CombinationTestEngine(client).execute(run, CHECKOUT_PROFILE)

                _print_run_diagnostics(run)

                assert run.status == "completed_with_failures"
                assert run.planned_configuration_count == 8
                assert run.executed_configuration_count == 8
                assert run.passed_count == 6
                assert run.failed_count == 2
                assert run.errored_count == 0
                assert run.untested_count == 0
                assert run.restoration.verified is True

                report = build_risk_report(run)
                report_data = report.to_dict()
                assert report.release_recommendation.decision == "BLOCK"
                assert report_data["counts"] == {
                    "planned": 8,
                    "executed": 8,
                    "passed": 6,
                    "failed": 2,
                    "errored": 0,
                    "untested": 0,
                }
                assert report_data["restoration"]["verified"] is True
                top_interaction = report.suspected_flag_interactions[0]
                assert top_interaction.conditions == {
                    "checkout_v2": True,
                    "smart_discount": True,
                }
                assert top_interaction.matching_failures == 2
                assert top_interaction.matching_passes == 0
                assert json.loads(export_risk_report_json(run)) == report_data
                print(
                    "risk_report="
                    f"recommendation={report.release_recommendation.decision} "
                    f"top_interaction={top_interaction.conditions} "
                    f"matching_failures={top_interaction.matching_failures} "
                    f"matching_passes={top_interaction.matching_passes}"
                )

                failed = []
                for item in run.configurations:
                    payable = next(
                        assertion
                        for assertion in item.assertions
                        if assertion.field == "payable_total"
                    )
                    print(
                        "configuration="
                        f"{item.configuration} actual={payable.actual} "
                        f"expected={payable.expected} status={item.status} "
                        f"http_status={item.http_status}"
                    )
                    if item.status == "failed":
                        failed.append(item)

                assert len(failed) == 2
                assert all(item.configuration["checkout_v2"] for item in failed)
                assert all(item.configuration["smart_discount"] for item in failed)
                assert {item.http_status for item in failed} == {200}
            finally:
                await _emergency_restore(client, original_snapshot)

            evaluated = await client.normalized_flags()
            final = {str(item["name"]): bool(item["enabled"]) for item in evaluated}
            assert {name: final[name] for name in FEATURE_NAMES} == original

    asyncio.run(scenario())
