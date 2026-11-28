"""M6 evidence analysis, recommendation, and report API tests."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from fastapi.testclient import TestClient

from backend.app.checkout_profile import CHECKOUT_PROFILE
from backend.app.engine import (
    AssertionResult,
    ConfigurationResult,
    RestorationStatus,
    TestRun as EngineTestRun,
    create_test_run,
)
from backend.app.flagsmith import flagsmith_client_dependency
from backend.app.main import app, run_registry_dependency
from backend.app.reports import (
    analyze_flag_interactions,
    build_risk_report,
    recommend_release,
)
from backend.app.runs import RunRegistry
from backend.tests.approval_helpers import (
    StubApprovalClient,
    approval_evidence,
    approved_request,
)


def completed_run(
    flags: list[str],
    *,
    fails_when: Callable[[dict[str, bool]], bool] | None = None,
) -> EngineTestRun:
    run = create_test_run(
        CHECKOUT_PROFILE, flags, approval_evidence(flags, profile="generic-profile")
    )
    run.profile = "generic-profile"
    run.started_at = "2026-01-01T00:00:00+00:00"
    run.completed_at = "2026-01-01T00:00:01+00:00"
    run.verified_environment = {"id": 7, "name": "Sandbox", "project_id": 1}
    run.restoration = RestorationStatus(attempted=True, verified=True)
    for result in run.configurations:
        failed = fails_when(result.configuration) if fails_when else False
        result.status = "failed" if failed else "passed"
        result.execution_stage = "completed"
        result.actual_evaluated_states = dict(result.configuration)
        result.http_status = 200
        result.response_duration_ms = 10.0
        result.assertions = [
            AssertionResult(
                field="value",
                operator="equals",
                expected=100,
                actual=80 if failed else 100,
                passed=not failed,
                reason="JSON field assertion failed." if failed else None,
            )
        ]
        result.failure_reason = (
            "One or more application assertions failed." if failed else None
        )
    run.status = "completed_with_failures" if run.failed_count else "passed"
    return run


def test_pass_block_and_pending_recommendations() -> None:
    passed = completed_run(["release_toggle"])
    assert recommend_release(passed).decision == "PASS"

    blocked = completed_run(
        ["release_toggle"],
        fails_when=lambda configuration: configuration["release_toggle"],
    )
    assert recommend_release(blocked).decision == "BLOCK"

    pending = create_test_run(CHECKOUT_PROFILE, ["release_toggle"])
    assert recommend_release(pending).decision == "PENDING"


def test_incomplete_and_infrastructure_runs_are_inconclusive() -> None:
    run = completed_run(["alpha", "beta"])
    run.configurations[-1] = ConfigurationResult(
        configuration=dict(run.configurations[-1].configuration)
    )
    run.status = "errored"
    assert recommend_release(run).decision == "INCONCLUSIVE"
    assert run.untested_count == 1

    run.configurations[0].status = "errored"
    run.configurations[0].failure_reason = "The trusted application target is unavailable."
    assert recommend_release(run).decision == "INCONCLUSIVE"


def test_restoration_failure_precedes_block_and_preserves_regressions() -> None:
    run = completed_run(
        ["alpha"], fails_when=lambda configuration: configuration["alpha"]
    )
    run.status = "restoration_failed"
    run.restoration = RestorationStatus(
        attempted=True, verified=False, failed_flags=["alpha"]
    )
    recommendation = recommend_release(run)
    assert recommendation.decision == "INCONCLUSIVE"
    assert any("regressions remain relevant" in reason for reason in recommendation.reasons)
    assert analyze_flag_interactions(run)


def test_inconsistent_counts_and_evidence_are_inconclusive() -> None:
    run = completed_run(["alpha"])
    run.planned_configuration_count += 1
    recommendation = recommend_release(run)
    assert recommendation.decision == "INCONCLUSIVE"
    assert any("planned count" in reason for reason in recommendation.reasons)


def test_mismatched_report_approval_evidence_is_inconclusive() -> None:
    run = completed_run(["alpha"])
    run.approval = approval_evidence(["different"], profile="generic-profile")
    recommendation = recommend_release(run)
    assert recommendation.decision == "INCONCLUSIVE"
    assert any("Approval evidence does not match" in reason for reason in recommendation.reasons)


def test_single_flag_interaction_and_contrast() -> None:
    run = completed_run(
        ["feature_alpha"],
        fails_when=lambda configuration: configuration["feature_alpha"],
    )
    candidate = analyze_flag_interactions(run)[0]
    assert candidate.conditions == {"feature_alpha": True}
    assert candidate.matching_failures == 1
    assert candidate.matching_passes == 0
    assert candidate.observed_failure_rate == 1.0
    assert candidate.contrasting_configurations_tested is True


def test_generic_pairwise_interaction_is_ranked_first() -> None:
    run = completed_run(
        ["feature_alpha", "feature_beta", "feature_gamma"],
        fails_when=lambda configuration: (
            configuration["feature_alpha"] and configuration["feature_beta"]
        ),
    )
    candidates = analyze_flag_interactions(run)
    top = candidates[0]
    assert top.conditions == {"feature_alpha": True, "feature_beta": True}
    assert top.matching_tested_configurations == 2
    assert top.matching_failures == 2
    assert top.matching_passes == 0
    assert top.failures_covered == 2
    assert top.contrasting_configurations_tested is True
    assert top.unconstrained_flag_states == {"feature_gamma": [False, True]}


def test_redundant_pair_is_eliminated_when_single_has_identical_evidence() -> None:
    run = completed_run(
        ["alpha", "beta"],
        fails_when=lambda configuration: configuration["alpha"] and configuration["beta"],
    )
    # Remove the only alpha=true contrasting pass from application evidence.
    result = next(
        item
        for item in run.configurations
        if item.configuration == {"alpha": True, "beta": False}
    )
    result.status = "errored"
    result.assertions = []
    candidates = analyze_flag_interactions(run)
    assert {"alpha": True, "beta": True} not in [
        candidate.conditions for candidate in candidates
    ]
    assert {"alpha": True} in [candidate.conditions for candidate in candidates]


def test_missing_contrasting_evidence_is_explicit() -> None:
    run = completed_run(
        ["alpha"], fails_when=lambda configuration: configuration["alpha"]
    )
    run.configurations[0].status = "errored"
    run.configurations[0].assertions = []
    candidate = analyze_flag_interactions(run)[0]
    assert candidate.conditions == {"alpha": True}
    assert candidate.contrasting_configurations_tested is False


def test_zero_failures_produce_no_suspected_interactions() -> None:
    assert analyze_flag_interactions(completed_run(["alpha", "beta"])) == ()


def test_report_contains_coverage_differences_and_duration() -> None:
    run = completed_run(
        ["alpha"], fails_when=lambda configuration: configuration["alpha"]
    )
    report = build_risk_report(run).to_dict()
    assert report["release_recommendation"]["decision"] == "BLOCK"
    assert report["counts"] == {
        "planned": 2,
        "executed": 2,
        "passed": 1,
        "failed": 1,
        "errored": 0,
        "untested": 0,
    }
    assert report["observed_configuration_coverage"] == 1.0
    assert report["observed_application_failure_rate"] == 0.5
    assert report["execution_duration_ms"] == 1000.0
    assert report["approval"] == {
        "acknowledged_at": "2026-01-01T00:00:00+00:00",
        "scope": {
            "profile": "generic-profile",
            "selected_flags": ["alpha"],
            "planned_configuration_count": 2,
            "target": {
                "environment_id": 7,
                "environment_name": "Sandbox",
                "project_id": 1,
            },
        },
    }
    failed = next(item for item in report["configuration_evidence"] if item["status"] == "failed")
    assert failed["assertions"][0]["difference"] == -20
    assert report["verified_environment"]["name"] == "Sandbox"


def test_report_api_listing_detail_export_pending_and_unknown() -> None:
    async def executor(run, _profile):
        completed = completed_run(run.selected_flags)
        completed.run_id = run.run_id
        run.started_at = completed.started_at
        run.completed_at = completed.completed_at
        run.verified_environment = completed.verified_environment
        run.restoration = completed.restoration
        run.configurations = completed.configurations
        run.status = completed.status
        return run

    registry = RunRegistry(executor=executor)
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            started = client.post(
                "/api/tests/run",
                json=approved_request(client, ["checkout_v2"]),
            )
            assert started.status_code == 202
            run_id = started.json()["run_id"]

            detail = None
            for _attempt in range(20):
                response = client.get(f"/api/reports/{run_id}")
                detail = response.json()
                if detail["release_recommendation"]["decision"] != "PENDING":
                    break
                time.sleep(0.01)
            assert detail is not None
            assert detail["release_recommendation"]["decision"] == "PASS"

            listing = client.get("/api/reports")
            assert listing.status_code == 200
            assert listing.json()["count"] == 1
            assert listing.json()["reports"][0]["run_id"] == run_id

            exported = client.get(f"/api/reports/{run_id}/export")
            assert exported.status_code == 200
            assert exported.headers["content-type"].startswith("application/json")
            assert exported.headers["content-disposition"] == (
                f'attachment; filename="flagshield-report-{run_id}.json"'
            )
            assert exported.json() == detail
            assert exported.json()["approval"]["scope"]["selected_flags"] == [
                "checkout_v2"
            ]
            assert exported.json()["approval"]["acknowledged_at"]

            assert client.get("/api/reports/missing").status_code == 404
            assert client.get("/api/reports/missing/export").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_unfinished_run_report_is_pending() -> None:
    async def executor(run, _profile):
        await asyncio.sleep(60)
        return run

    registry = RunRegistry(executor=executor)
    app.dependency_overrides[run_registry_dependency] = lambda: registry
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            started = client.post(
                "/api/tests/run",
                json=approved_request(client, ["checkout_v2"]),
            )
            run_id = started.json()["run_id"]
            report = client.get(f"/api/reports/{run_id}")
            assert report.status_code == 200
            assert report.json()["release_recommendation"]["decision"] == "PENDING"
            client.portal.call(registry.shutdown)
    finally:
        app.dependency_overrides.clear()
