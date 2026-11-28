"""Focused M5 tests for combinations, profiles, execution, and restoration."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from backend.app.checkout_profile import CHECKOUT_PROFILE, expected_payable_total
from backend.app.engine import (
    ApprovalEvidence,
    ApprovedExecutionScope,
    ApprovedTarget,
    CombinationTestEngine,
    DEFAULT_APPLICATION_REQUEST_TIMEOUT_SECONDS,
    FlagSelectionError,
    create_test_run,
    generate_boolean_combinations,
)
from backend.app.flagsmith import FlagsmithClient
from backend.app.profiles import (
    AssertionContext,
    JsonFieldAssertion,
    LiteralExpected,
    ProfileValidationError,
    TestProfile as AppTestProfile,
)
from backend.tests.test_sandbox import FakeFlagsmith, settings


class ThreeFlagFlagsmith(FakeFlagsmith):
    def __init__(self) -> None:
        super().__init__()
        self.features.append(
            {
                "id": 13,
                "uuid": "feature-uuid-13",
                "name": "express_delivery",
                "type": "STANDARD",
                "project": 1,
                "is_archived": False,
            }
        )
        self.states[103] = {
            "id": 103,
            "feature": 13,
            "environment": 7,
            "identity": None,
            "feature_segment": None,
            "enabled": False,
            "feature_state_value": None,
            "multivariate_feature_state_values": [],
        }

    def enabled_states(self) -> dict[str, bool]:
        return {
            feature["name"]: next(
                state["enabled"]
                for state in self.states.values()
                if state["feature"] == feature["id"]
            )
            for feature in self.features
        }


def checkout_handler(fake: ThreeFlagFlagsmith) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("http://127.0.0.1:8082/checkout")
        subtotal = json.loads(request.content)["subtotal"]
        states = fake.enabled_states()
        discount = subtotal * 10 // 100 if states["smart_discount"] else 0
        payable = subtotal - discount
        if states["checkout_v2"] and states["smart_discount"]:
            payable -= discount  # Reproduce the isolated M4 application defect.
        shipping = 100 if states["express_delivery"] else 0
        return httpx.Response(
            200,
            json={
                "subtotal": subtotal,
                "discount": discount,
                "shipping_charge": shipping,
                "payable_total": payable + shipping,
                "checkout_version": "v2" if states["checkout_v2"] else "v1",
                "feature_states": states,
            },
        )

    return handler


async def execute(
    flags: list[str],
    *,
    fake: ThreeFlagFlagsmith | None = None,
    application_handler: Any | None = None,
    profile: AppTestProfile = CHECKOUT_PROFILE,
    approval: ApprovalEvidence | None = None,
):
    fake = fake or ThreeFlagFlagsmith()
    flag_transport = httpx.MockTransport(fake.handler)
    app_transport = httpx.MockTransport(
        application_handler or checkout_handler(fake)
    )
    async with (
        httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/", transport=flag_transport
        ) as flags_http,
        httpx.AsyncClient(transport=app_transport) as app_http,
    ):
        client = FlagsmithClient(settings(), http_client=flags_http)
        run = create_test_run(profile, flags, approval)
        await CombinationTestEngine(
            client,
            app_http,
            request_timeout_seconds=0.1,
            execution_timeout_seconds=5,
        ).execute(run, profile)
    return run, fake


@pytest.mark.parametrize("count", [1, 3, 6])
def test_generates_exact_unique_combinations(count: int) -> None:
    names = [f"flag_{index}" for index in range(count)]
    combinations = generate_boolean_combinations(names)
    assert len(combinations) == 2**count
    assert len({tuple(item.items()) for item in combinations}) == 2**count
    assert combinations[0] == {name: False for name in names}
    assert combinations[-1] == {name: True for name in names}
    assert combinations == generate_boolean_combinations(names)


@pytest.mark.parametrize(
    "names",
    [[], ["flag"] * 2, [" flag"], [f"flag_{index}" for index in range(7)]],
)
def test_invalid_flag_selections_are_rejected(names: list[str]) -> None:
    with pytest.raises(FlagSelectionError):
        generate_boolean_combinations(names)


def test_unknown_flag_stops_before_mutation() -> None:
    run, fake = asyncio.run(execute(["unknown_flag"]))
    assert run.status == "errored"
    assert run.executed_configuration_count == 0
    assert run.untested_count == 2
    assert fake.patch_requests == []


def test_changed_target_is_rejected_before_any_mutation() -> None:
    flags = ["checkout_v2"]
    approval = ApprovalEvidence(
        acknowledged_at="2026-01-01T00:00:00+00:00",
        scope=ApprovedExecutionScope(
            profile="checkout",
            selected_flags=tuple(flags),
            planned_configuration_count=2,
            target=ApprovedTarget(
                environment_id=99,
                environment_name="Sandbox",
                project_id=1,
            ),
        ),
    )
    run, fake = asyncio.run(execute(flags, approval=approval))
    assert run.status == "errored"
    assert run.executed_configuration_count == 0
    assert "no longer matches" in (run.failure_reason or "")
    assert fake.patch_requests == []
    assert run.restoration.verified is True


def test_expected_checkout_value_is_independent_and_uses_evaluated_states() -> None:
    context = AssertionContext(
        request_body={"subtotal": 1001},
        configuration={"checkout_v2": True},
        evaluated_states={"smart_discount": True, "express_delivery": True},
    )
    assert expected_payable_total(context) == 1001 - 100 + 100


def test_all_configurations_continue_after_http_200_assertion_failures() -> None:
    run, fake = asyncio.run(
        execute(["checkout_v2", "smart_discount", "express_delivery"])
    )
    assert run.status == "completed_with_failures"
    assert (run.planned_configuration_count, run.executed_configuration_count) == (8, 8)
    assert (run.passed_count, run.failed_count, run.errored_count, run.untested_count) == (
        6,
        2,
        0,
        0,
    )
    failed = [item for item in run.configurations if item.status == "failed"]
    assert all(item.configuration["checkout_v2"] for item in failed)
    assert all(item.configuration["smart_discount"] for item in failed)
    assert {item.http_status for item in failed} == {200}
    totals = {
        item.configuration["express_delivery"]: (
            item.assertions[1].expected,
            item.assertions[1].actual,
        )
        for item in failed
    }
    assert totals == {False: (900, 800), True: (1000, 900)}
    assert run.restoration.verified is True
    assert fake.enabled_states() == {
        "checkout_v2": False,
        "smart_discount": False,
        "express_delivery": False,
    }


def test_unselected_states_are_preserved_and_used_for_expectations() -> None:
    fake = ThreeFlagFlagsmith()
    fake.states[102]["enabled"] = True
    run, fake = asyncio.run(execute(["checkout_v2"], fake=fake))
    assert run.executed_configuration_count == 2
    assert all(
        item.actual_evaluated_states["smart_discount"] is True
        for item in run.configurations
    )
    assert fake.states[102]["enabled"] is True
    assert all(state_id != 102 for state_id, _body in fake.patch_requests)


def test_equals_and_not_equals_assertions_are_generic() -> None:
    profile = AppTestProfile(
        name="not-equal-checkout",
        target=CHECKOUT_PROFILE.target,
        path="/checkout",
        method="POST",
        json_body={"subtotal": 1000},
        expected_status=200,
        assertions=(
            JsonFieldAssertion(
                field="payable_total",
                operator="not_equals",
                expected=LiteralExpected(-1),
            ),
        ),
        required_evaluated_flags=CHECKOUT_PROFILE.required_evaluated_flags,
    )
    run, _fake = asyncio.run(execute(["checkout_v2"], profile=profile))
    assert run.status == "passed"
    assert all(item.assertions[1].passed for item in run.configurations)


def test_http_timeout_stops_run_and_reports_incomplete_progress() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("sensitive upstream details", request=request)

    run, fake = asyncio.run(
        execute(["checkout_v2", "smart_discount"], application_handler=timeout_handler)
    )
    assert run.status == "errored"
    assert (run.executed_configuration_count, run.errored_count, run.untested_count) == (
        1,
        1,
        3,
    )
    assert "sensitive" not in (run.failure_reason or "")
    assert run.configurations[0].execution_stage == "requesting_application"
    assert run.restoration.verified is True
    assert fake.enabled_states()["checkout_v2"] is False


def test_default_request_timeout_outlasts_demo_evaluation_window() -> None:
    # The demo allows its Flagsmith evaluation request up to 10 seconds. The
    # calling engine must remain available long enough to receive that result.
    assert DEFAULT_APPLICATION_REQUEST_TIMEOUT_SECONDS == 12.0


def test_redirect_is_rejected_as_infrastructure_failure() -> None:
    def redirect_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://evil.test/checkout"})

    run, _fake = asyncio.run(
        execute(["checkout_v2"], application_handler=redirect_handler)
    )
    assert run.status == "errored"
    assert run.errored_count == 1
    assert run.untested_count == 1
    assert run.configurations[0].http_status is None
    assert "Redirects" in (run.failure_reason or "")


def test_restoration_occurs_after_unexpected_engine_exception() -> None:
    fake = ThreeFlagFlagsmith()
    calls = 0

    def broken_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return checkout_handler(fake)(request)
        raise RuntimeError("unexpected sensitive failure")

    run, fake = asyncio.run(
        execute(["checkout_v2"], fake=fake, application_handler=broken_handler)
    )
    assert run.status == "errored"
    assert run.restoration.verified is True
    assert fake.states[101]["enabled"] is False
    assert "sensitive" not in (run.failure_reason or "")


def test_restoration_failure_is_never_reported_as_success() -> None:
    fake = ThreeFlagFlagsmith()
    fake.fail_patch = (
        lambda state_id, enabled, _call: state_id == 101 and enabled is False
    )
    run, fake = asyncio.run(execute(["checkout_v2"], fake=fake))
    assert run.status == "restoration_failed"
    assert run.restoration.verified is False
    assert run.restoration.failed_flags == ["checkout_v2"]
    assert fake.states[101]["enabled"] is True


@pytest.mark.parametrize("path", ["https://evil.test/x", "//evil.test/x", "/../x", "/x?next=evil"])
def test_unsafe_profile_paths_are_rejected(path: str) -> None:
    with pytest.raises(ProfileValidationError):
        AppTestProfile(
            name="unsafe",
            target=CHECKOUT_PROFILE.target,
            path=path,
            method="POST",
            json_body={},
            expected_status=200,
            assertions=CHECKOUT_PROFILE.assertions,
        )
