"""Sequential reusable feature-flag combination testing engine."""

from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from itertools import product
from typing import Any, Literal
from uuid import uuid4

import httpx

from backend.app.flagsmith import FlagsmithClient, FlagsmithError
from backend.app.sandbox import (
    RestorationError,
    RestorationReport,
    sandbox_execution_session,
)
from backend.app.profiles import (
    AssertionContext,
    AssertionEvaluationError,
    TestProfile,
    read_json_field,
)

ConfigurationStatus = Literal["untested", "passed", "failed", "errored"]
ExecutionStage = Literal[
    "untested",
    "applying_flags",
    "reading_evaluated_states",
    "requesting_application",
    "evaluating_assertions",
    "completed",
]
OverallStatus = Literal[
    "pending",
    "running",
    "passed",
    "completed_with_failures",
    "errored",
    "restoration_failed",
    "cancelled",
]

DEFAULT_APPLICATION_REQUEST_TIMEOUT_SECONDS = 12.0


class FlagSelectionError(ValueError):
    """Raised when selected feature flag names are invalid."""


class ApplicationInfrastructureError(RuntimeError):
    """Raised when the target cannot be tested safely."""


def generate_boolean_combinations(
    feature_names: list[str] | tuple[str, ...],
) -> tuple[dict[str, bool], ...]:
    """Generate deterministic exhaustive configurations (False before True)."""
    names = tuple(feature_names)
    if not 1 <= len(names) <= 6:
        raise FlagSelectionError("Select between one and six feature flags.")
    if any(not isinstance(name, str) or not name.strip() or name != name.strip() for name in names):
        raise FlagSelectionError("Feature flag names must be non-empty and trimmed.")
    if len(set(names)) != len(names):
        raise FlagSelectionError("Selected feature flag names must be unique.")
    return tuple(
        dict(zip(names, states, strict=True))
        for states in product((False, True), repeat=len(names))
    )


@dataclass(slots=True)
class AssertionResult:
    field: str
    operator: str
    expected: Any
    actual: Any
    passed: bool
    reason: str | None = None


@dataclass(slots=True)
class ConfigurationResult:
    configuration: dict[str, bool]
    status: ConfigurationStatus = "untested"
    execution_stage: ExecutionStage = "untested"
    actual_evaluated_states: dict[str, bool] = field(default_factory=dict)
    http_status: int | None = None
    assertions: list[AssertionResult] = field(default_factory=list)
    failure_reason: str | None = None
    response_duration_ms: float | None = None


@dataclass(slots=True)
class RestorationStatus:
    attempted: bool = False
    verified: bool = False
    restored_flags: list[str] = field(default_factory=list)
    failed_flags: list[str] = field(default_factory=list)

    @classmethod
    def from_report(cls, report: RestorationReport) -> RestorationStatus:
        return cls(
            attempted=True,
            verified=report.verified,
            restored_flags=list(report.restored),
            failed_flags=list(report.failed),
        )


@dataclass(frozen=True, slots=True)
class ApprovedTarget:
    environment_id: int
    environment_name: str
    project_id: int


@dataclass(frozen=True, slots=True)
class ApprovedExecutionScope:
    profile: str
    selected_flags: tuple[str, ...]
    planned_configuration_count: int
    target: ApprovedTarget


@dataclass(frozen=True, slots=True)
class ApprovalEvidence:
    acknowledged_at: str
    scope: ApprovedExecutionScope

    def to_dict(self) -> dict[str, Any]:
        return {
            "acknowledged_at": self.acknowledged_at,
            "scope": {
                "profile": self.scope.profile,
                "selected_flags": list(self.scope.selected_flags),
                "planned_configuration_count": self.scope.planned_configuration_count,
                "target": asdict(self.scope.target),
            },
        }


@dataclass(slots=True)
class TestRun:
    run_id: str
    profile: str
    selected_flags: list[str]
    planned_configuration_count: int
    configurations: list[ConfigurationResult]
    approval: ApprovalEvidence | None = None
    status: OverallStatus = "pending"
    started_at: str | None = None
    completed_at: str | None = None
    verified_environment: dict[str, int | str] | None = None
    restoration: RestorationStatus = field(default_factory=RestorationStatus)
    failure_reason: str | None = None

    @property
    def executed_configuration_count(self) -> int:
        return sum(item.status != "untested" for item in self.configurations)

    @property
    def passed_count(self) -> int:
        return sum(item.status == "passed" for item in self.configurations)

    @property
    def failed_count(self) -> int:
        return sum(item.status == "failed" for item in self.configurations)

    @property
    def errored_count(self) -> int:
        return sum(item.status == "errored" for item in self.configurations)

    @property
    def untested_count(self) -> int:
        return sum(item.status == "untested" for item in self.configurations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "profile": self.profile,
            "status": self.status,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "approval": self.approval.to_dict() if self.approval is not None else None,
            "verified_environment": self.verified_environment,
            "selected_flags": self.selected_flags,
            "planned_configuration_count": self.planned_configuration_count,
            "executed_configuration_count": self.executed_configuration_count,
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "errored_count": self.errored_count,
            "untested_count": self.untested_count,
            "configurations": [asdict(item) for item in self.configurations],
            "restoration": asdict(self.restoration),
            "failure_reason": self.failure_reason,
        }


def create_test_run(
    profile: TestProfile,
    flags: list[str],
    approval: ApprovalEvidence | None = None,
) -> TestRun:
    combinations = generate_boolean_combinations(flags)
    return TestRun(
        run_id=uuid4().hex,
        profile=profile.name,
        selected_flags=list(flags),
        planned_configuration_count=len(combinations),
        configurations=[ConfigurationResult(dict(item)) for item in combinations],
        approval=approval,
    )


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _sanitized_infrastructure_reason(exc: BaseException) -> str:
    if isinstance(exc, asyncio.TimeoutError | httpx.TimeoutException):
        return "Execution timed out before all configurations could be tested."
    if isinstance(exc, httpx.RequestError):
        return "The trusted application target is unavailable."
    if isinstance(exc, FlagsmithError):
        return "Sandbox configuration or verification failed safely."
    if isinstance(exc, ApplicationInfrastructureError):
        return str(exc)
    return "The test run stopped after an internal execution error."


class CombinationTestEngine:
    """Run a profile against every selected Boolean flag configuration."""

    def __init__(
        self,
        flagsmith: FlagsmithClient,
        application_client: httpx.AsyncClient | None = None,
        *,
        request_timeout_seconds: float = DEFAULT_APPLICATION_REQUEST_TIMEOUT_SECONDS,
        execution_timeout_seconds: float = 90.0,
        overall_deadline_seconds: float = 120.0,
        restoration_reserve_seconds: float = 30.0,
    ) -> None:
        if (
            request_timeout_seconds <= 0
            or execution_timeout_seconds <= 0
            or overall_deadline_seconds <= 0
            or restoration_reserve_seconds <= 0
            or restoration_reserve_seconds >= overall_deadline_seconds
        ):
            raise ValueError("Execution time limits must be positive and leave a restoration reserve.")
        self.flagsmith = flagsmith
        self._application_client = application_client
        self.request_timeout_seconds = request_timeout_seconds
        self.execution_timeout_seconds = min(
            execution_timeout_seconds,
            overall_deadline_seconds - restoration_reserve_seconds,
        )
        self.overall_deadline_seconds = overall_deadline_seconds
        self.restoration_reserve_seconds = restoration_reserve_seconds

    async def execute(self, run: TestRun, profile: TestProfile) -> TestRun:
        """Execute sequentially and always let the M3 session restore its snapshot."""
        run.status = "running"
        run.started_at = _utc_now()
        session = None
        active_index = 0
        try:
            async with asyncio.timeout(self.overall_deadline_seconds):
                async with sandbox_execution_session(
                    self.flagsmith, tuple(run.selected_flags)
                ) as session:
                    environment = session.snapshot.environment
                    run.verified_environment = {
                        "id": environment.id,
                        "name": environment.name,
                        "project_id": environment.project_id,
                    }
                    if run.approval is not None:
                        approved_target = run.approval.scope.target
                        if (
                            approved_target.environment_id != environment.id
                            or approved_target.environment_name != environment.name
                            or approved_target.project_id != environment.project_id
                        ):
                            raise ApplicationInfrastructureError(
                                "The verified Sandbox target no longer matches the approved execution scope."
                            )
                    try:
                        async with asyncio.timeout(self.execution_timeout_seconds):
                            for active_index, result in enumerate(run.configurations):
                                try:
                                    result.execution_stage = "applying_flags"
                                    await session.apply(result.configuration)
                                    result.execution_stage = "reading_evaluated_states"
                                    evaluated = await self._evaluated_states()
                                    self._validate_evaluated_states(
                                        profile, result.configuration, evaluated
                                    )
                                    result.actual_evaluated_states = evaluated
                                    result.execution_stage = "requesting_application"
                                    await self._execute_profile(profile, result)
                                except (
                                    FlagsmithError,
                                    httpx.RequestError,
                                    ApplicationInfrastructureError,
                                    asyncio.TimeoutError,
                                ) as exc:
                                    result.status = "errored"
                                    result.failure_reason = _sanitized_infrastructure_reason(exc)
                                    run.failure_reason = result.failure_reason
                                    break
                    except asyncio.TimeoutError as exc:
                        result = run.configurations[active_index]
                        if result.status == "untested":
                            result.status = "errored"
                            result.failure_reason = _sanitized_infrastructure_reason(exc)
                        run.failure_reason = result.failure_reason
        except RestorationError as exc:
            run.restoration = RestorationStatus.from_report(exc.report)
            run.status = "restoration_failed"
            run.failure_reason = "Original Sandbox states could not be verified after restoration."
        except asyncio.CancelledError:
            if session is not None and session.restoration is not None:
                run.restoration = RestorationStatus.from_report(session.restoration)
            run.status = "cancelled"
            run.failure_reason = "The test run was cancelled."
            run.completed_at = _utc_now()
            raise
        except (FlagsmithError, ApplicationInfrastructureError, ValueError) as exc:
            run.status = "errored"
            run.failure_reason = _sanitized_infrastructure_reason(exc)
        except Exception as exc:  # Defensive task boundary; never leak raw errors.
            run.status = "errored"
            run.failure_reason = _sanitized_infrastructure_reason(exc)
        else:
            if session is not None and session.restoration is not None:
                run.restoration = RestorationStatus.from_report(session.restoration)

        if (
            session is not None
            and session.restoration is not None
            and not run.restoration.attempted
        ):
            run.restoration = RestorationStatus.from_report(session.restoration)

        if run.status not in {"restoration_failed", "cancelled"}:
            if session is not None and not run.restoration.verified:
                run.status = "restoration_failed"
                run.failure_reason = "Original Sandbox states were not verified after restoration."
            elif run.errored_count or run.untested_count:
                run.status = "errored"
            elif run.failed_count:
                run.status = "completed_with_failures"
            else:
                run.status = "passed"
        run.completed_at = _utc_now()
        return run

    async def _evaluated_states(self) -> dict[str, bool]:
        flags = await self.flagsmith.normalized_flags()
        return {str(item["name"]): bool(item["enabled"]) for item in flags}

    @staticmethod
    def _validate_evaluated_states(
        profile: TestProfile,
        configuration: dict[str, bool],
        evaluated: dict[str, bool],
    ) -> None:
        if any(evaluated.get(name) is not value for name, value in configuration.items()):
            raise ApplicationInfrastructureError(
                "Actual evaluated states did not match the applied configuration."
            )
        if any(name not in evaluated for name in profile.required_evaluated_flags):
            raise ApplicationInfrastructureError(
                "A profile-required evaluated feature state is unavailable."
            )

    async def _execute_profile(
        self, profile: TestProfile, result: ConfigurationResult
    ) -> None:
        owns_client = self._application_client is None
        client = self._application_client or httpx.AsyncClient(
            timeout=httpx.Timeout(self.request_timeout_seconds),
            follow_redirects=False,
        )
        started = time.perf_counter()
        try:
            response = await client.request(
                profile.method,
                profile.target.base_url + profile.path,
                json=dict(profile.json_body),
            )
        finally:
            result.response_duration_ms = round(
                (time.perf_counter() - started) * 1000, 3
            )
            if owns_client:
                await client.aclose()

        if response.is_redirect:
            raise ApplicationInfrastructureError(
                "Redirects from trusted application targets are rejected."
            )
        result.http_status = response.status_code
        result.execution_stage = "evaluating_assertions"
        status_passed = response.status_code == profile.expected_status
        result.assertions.append(
            AssertionResult(
                field="$status",
                operator="equals",
                expected=profile.expected_status,
                actual=response.status_code,
                passed=status_passed,
                reason=None if status_passed else "Unexpected HTTP response status.",
            )
        )

        try:
            payload = response.json()
        except ValueError:
            payload = None

        context = AssertionContext(
            request_body=profile.json_body,
            configuration=result.configuration,
            evaluated_states=result.actual_evaluated_states,
        )
        for assertion in profile.assertions:
            try:
                expected = assertion.expected.resolve(context)
                actual = read_json_field(payload, assertion.field)
                passed = (
                    actual == expected
                    if assertion.operator == "equals"
                    else actual != expected
                )
                reason = None if passed else "JSON field assertion failed."
            except (AssertionEvaluationError, ValueError, TypeError):
                expected = None
                actual = None
                passed = False
                reason = "JSON assertion could not be evaluated."
            result.assertions.append(
                AssertionResult(
                    field=assertion.field,
                    operator=assertion.operator,
                    expected=expected,
                    actual=actual,
                    passed=passed,
                    reason=reason,
                )
            )

        result.status = (
            "passed" if all(item.passed for item in result.assertions) else "failed"
        )
        if result.status == "failed":
            result.failure_reason = "One or more application assertions failed."
        result.execution_stage = "completed"
