"""Deterministic evidence analysis and release-safety reports for M5 runs."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import combinations, product
from typing import Any, Literal

from backend.app.engine import ConfigurationResult, TestRun

RecommendationDecision = Literal["PASS", "BLOCK", "INCONCLUSIVE", "PENDING"]


@dataclass(frozen=True, slots=True)
class ReleaseRecommendation:
    decision: RecommendationDecision
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"decision": self.decision, "reasons": list(self.reasons)}


@dataclass(frozen=True, slots=True)
class InteractionCandidate:
    conditions: dict[str, bool]
    matching_tested_configurations: int
    matching_failures: int
    matching_passes: int
    observed_failure_rate: float
    failures_covered: int
    contrasting_configurations_tested: bool
    unconstrained_flag_states: dict[str, list[bool]]
    supporting_evidence: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        value["supporting_evidence"] = list(self.supporting_evidence)
        return value


@dataclass(frozen=True, slots=True)
class RiskReport:
    run_id: str
    profile: str
    started_at: str | None
    completed_at: str | None
    approval: dict[str, Any] | None
    verified_environment: dict[str, int | str] | None
    selected_flags: tuple[str, ...]
    planned_configurations: int
    executed_configurations: int
    passed_configurations: int
    failed_configurations: int
    errored_configurations: int
    untested_configurations: int
    observed_configuration_coverage: float
    observed_application_failure_rate: float | None
    release_recommendation: ReleaseRecommendation
    suspected_flag_interactions: tuple[InteractionCandidate, ...]
    configuration_evidence: tuple[dict[str, Any], ...]
    execution_duration_ms: float | None
    restoration: dict[str, Any]
    recommended_next_steps: tuple[str, ...]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "profile": self.profile,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "approval": self.approval,
            "verified_environment": self.verified_environment,
            "selected_flags": list(self.selected_flags),
            "counts": {
                "planned": self.planned_configurations,
                "executed": self.executed_configurations,
                "passed": self.passed_configurations,
                "failed": self.failed_configurations,
                "errored": self.errored_configurations,
                "untested": self.untested_configurations,
            },
            "observed_configuration_coverage": self.observed_configuration_coverage,
            "observed_application_failure_rate": self.observed_application_failure_rate,
            "release_recommendation": self.release_recommendation.to_dict(),
            "suspected_flag_interactions": [
                candidate.to_dict() for candidate in self.suspected_flag_interactions
            ],
            "configuration_evidence": list(self.configuration_evidence),
            "execution_duration_ms": self.execution_duration_ms,
            "restoration": self.restoration,
            "recommended_next_steps": list(self.recommended_next_steps),
            "limitations": list(self.limitations),
        }

    def summary_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "profile": self.profile,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "counts": {
                "planned": self.planned_configurations,
                "executed": self.executed_configurations,
                "passed": self.passed_configurations,
                "failed": self.failed_configurations,
                "errored": self.errored_configurations,
                "untested": self.untested_configurations,
            },
            "observed_configuration_coverage": self.observed_configuration_coverage,
            "release_recommendation": self.release_recommendation.to_dict(),
            "restoration_verified": self.restoration.get("verified", False),
            "top_suspected_interaction": (
                self.suspected_flag_interactions[0].to_dict()
                if self.suspected_flag_interactions
                else None
            ),
        }


@dataclass(frozen=True, slots=True)
class _CandidateEvidence:
    conditions: tuple[tuple[str, bool], ...]
    failure_indexes: tuple[int, ...]
    pass_indexes: tuple[int, ...]
    contrasting: bool
    unconstrained_states: dict[str, list[bool]]


def _numeric_difference(expected: Any, actual: Any) -> int | float | None:
    if (
        isinstance(expected, (int, float))
        and not isinstance(expected, bool)
        and isinstance(actual, (int, float))
        and not isinstance(actual, bool)
    ):
        return actual - expected
    return None


def _configuration_evidence(
    index: int, result: ConfigurationResult
) -> dict[str, Any]:
    assertions = []
    for assertion in result.assertions:
        assertions.append(
            {
                "field": assertion.field,
                "operator": assertion.operator,
                "expected": assertion.expected,
                "actual": assertion.actual,
                "difference": _numeric_difference(
                    assertion.expected, assertion.actual
                ),
                "passed": assertion.passed,
                "reason": assertion.reason,
            }
        )
    return {
        "configuration_index": index,
        "configuration": dict(result.configuration),
        "status": result.status,
        "execution_stage": result.execution_stage,
        "actual_evaluated_states": dict(result.actual_evaluated_states),
        "http_status": result.http_status,
        "response_duration_ms": result.response_duration_ms,
        "failure_reason": result.failure_reason,
        "assertions": assertions,
    }


def _matches(
    configuration: dict[str, bool], conditions: tuple[tuple[str, bool], ...]
) -> bool:
    return all(configuration.get(name) is state for name, state in conditions)


def _has_contrasting_evidence(
    conditions: tuple[tuple[str, bool], ...],
    tested: list[tuple[int, ConfigurationResult]],
) -> bool:
    for contrasted_name, contrasted_state in conditions:
        other_conditions = tuple(
            item for item in conditions if item[0] != contrasted_name
        )
        if not any(
            result.configuration.get(contrasted_name) is not contrasted_state
            and _matches(result.configuration, other_conditions)
            for _index, result in tested
        ):
            return False
    return True


def analyze_flag_interactions(run: TestRun) -> tuple[InteractionCandidate, ...]:
    """Rank observed single and pair associations without claiming causation."""
    tested = [
        (index, result)
        for index, result in enumerate(run.configurations)
        if result.status in {"passed", "failed"}
    ]
    if not tested or not any(result.status == "failed" for _index, result in tested):
        return ()

    raw: list[_CandidateEvidence] = []
    selected = tuple(run.selected_flags)
    for size in (1, 2):
        if size > len(selected):
            continue
        for names in combinations(selected, size):
            for states in product((False, True), repeat=size):
                conditions = tuple(zip(names, states, strict=True))
                matching = [
                    (index, result)
                    for index, result in tested
                    if _matches(result.configuration, conditions)
                ]
                failures = tuple(
                    index for index, result in matching if result.status == "failed"
                )
                if not failures:
                    continue
                passes = tuple(
                    index for index, result in matching if result.status == "passed"
                )
                unconstrained = {
                    name: sorted(
                        {
                            result.configuration[name]
                            for _index, result in matching
                            if name in result.configuration
                        }
                    )
                    for name in selected
                    if name not in names
                }
                raw.append(
                    _CandidateEvidence(
                        conditions=conditions,
                        failure_indexes=failures,
                        pass_indexes=passes,
                        contrasting=_has_contrasting_evidence(conditions, tested),
                        unconstrained_states=unconstrained,
                    )
                )

    non_redundant = []
    for candidate in raw:
        candidate_conditions = set(candidate.conditions)
        redundant = any(
            len(other.conditions) < len(candidate.conditions)
            and set(other.conditions).issubset(candidate_conditions)
            and other.failure_indexes == candidate.failure_indexes
            and other.pass_indexes == candidate.pass_indexes
            for other in raw
        )
        if not redundant:
            non_redundant.append(candidate)

    non_redundant.sort(
        key=lambda item: (
            -len(item.failure_indexes),
            -(len(item.failure_indexes) / (len(item.failure_indexes) + len(item.pass_indexes))),
            0 if item.contrasting else 1,
            len(item.conditions),
            item.conditions,
        )
    )

    evidence_by_index = {
        index: _configuration_evidence(index, result) for index, result in tested
    }
    return tuple(
        InteractionCandidate(
            conditions=dict(candidate.conditions),
            matching_tested_configurations=(
                len(candidate.failure_indexes) + len(candidate.pass_indexes)
            ),
            matching_failures=len(candidate.failure_indexes),
            matching_passes=len(candidate.pass_indexes),
            observed_failure_rate=(
                len(candidate.failure_indexes)
                / (len(candidate.failure_indexes) + len(candidate.pass_indexes))
            ),
            failures_covered=len(candidate.failure_indexes),
            contrasting_configurations_tested=candidate.contrasting,
            unconstrained_flag_states=candidate.unconstrained_states,
            supporting_evidence=tuple(
                evidence_by_index[index]
                for index in candidate.failure_indexes + candidate.pass_indexes
            ),
        )
        for candidate in non_redundant
    )


def _evidence_issues(run: TestRun) -> list[str]:
    issues: list[str] = []
    if run.planned_configuration_count <= 0:
        issues.append("The planned configuration count is invalid.")
    if run.planned_configuration_count != len(run.configurations):
        issues.append("The planned count does not match configuration evidence.")
    if len(set(run.selected_flags)) != len(run.selected_flags) or not run.selected_flags:
        issues.append("Selected feature flag evidence is invalid.")
    if run.planned_configuration_count != 2 ** len(run.selected_flags):
        issues.append("The planned count is inconsistent with exhaustive Boolean coverage.")

    seen: set[tuple[tuple[str, bool], ...]] = set()
    expected_names = set(run.selected_flags)
    for result in run.configurations:
        if set(result.configuration) != expected_names:
            issues.append("A configuration does not contain exactly the selected flags.")
            continue
        identity = tuple((name, result.configuration[name]) for name in run.selected_flags)
        if identity in seen:
            issues.append("Duplicate configuration evidence was recorded.")
        seen.add(identity)
        if result.status in {"passed", "failed"}:
            if any(
                result.actual_evaluated_states.get(name) is not enabled
                for name, enabled in result.configuration.items()
            ):
                issues.append("Evaluated feature-state evidence is missing or inconsistent.")
            if not result.assertions:
                issues.append("Executed application evidence has no assertions.")
            elif result.status == "passed" and not all(
                assertion.passed for assertion in result.assertions
            ):
                issues.append("A passed configuration contains a failed assertion.")
            elif result.status == "failed" and all(
                assertion.passed for assertion in result.assertions
            ):
                issues.append("A failed configuration has no failed assertion.")

    if run.status in {"passed", "completed_with_failures", "errored", "restoration_failed", "cancelled"}:
        if run.started_at is None or run.completed_at is None:
            issues.append("Terminal execution timestamps are incomplete.")
    if run.verified_environment is None:
        issues.append("Verified environment evidence is missing.")
    else:
        environment = run.verified_environment
        if (
            not isinstance(environment.get("id"), int)
            or not isinstance(environment.get("project_id"), int)
            or not isinstance(environment.get("name"), str)
        ):
            issues.append("Verified environment evidence is invalid.")

    if run.approval is None:
        issues.append("Explicit approval evidence is missing.")
    else:
        approval = run.approval
        scope = approval.scope
        try:
            datetime.fromisoformat(approval.acknowledged_at)
        except ValueError:
            issues.append("Approval acknowledgement time is invalid.")
        if (
            scope.profile != run.profile
            or scope.selected_flags != tuple(run.selected_flags)
            or scope.planned_configuration_count != run.planned_configuration_count
        ):
            issues.append("Approval evidence does not match the executed scope.")
        if run.verified_environment is not None and (
            scope.target.environment_id != run.verified_environment.get("id")
            or scope.target.environment_name != run.verified_environment.get("name")
            or scope.target.project_id != run.verified_environment.get("project_id")
        ):
            issues.append("Approval evidence does not match the verified environment.")

    if run.status == "passed" and (
        run.failed_count or run.errored_count or run.untested_count
    ):
        issues.append("The run status conflicts with configuration outcomes.")
    if run.status == "completed_with_failures" and (
        run.failed_count == 0 or run.errored_count or run.untested_count
    ):
        issues.append("The run status conflicts with configuration outcomes.")
    return list(dict.fromkeys(issues))


def recommend_release(run: TestRun) -> ReleaseRecommendation:
    if run.status in {"pending", "running"}:
        return ReleaseRecommendation(
            "PENDING",
            ("Execution has not finished; no release recommendation is available yet.",),
        )

    reasons = _evidence_issues(run)
    if run.status in {"cancelled", "errored", "restoration_failed"}:
        reasons.append(f"Execution ended with status '{run.status}'.")
    if run.errored_count:
        reasons.append("One or more configurations had infrastructure errors.")
    if run.untested_count or run.executed_configuration_count != run.planned_configuration_count:
        reasons.append("Not all planned configurations were executed.")
    if not run.restoration.attempted or not run.restoration.verified:
        reasons.append("Original Sandbox restoration is unverified.")
    if run.restoration.failed_flags:
        reasons.append("One or more original Sandbox states failed to restore.")

    reasons = list(dict.fromkeys(reasons))
    if reasons:
        if run.failed_count:
            reasons.append(
                "Observed application regressions remain relevant despite the inconclusive gate."
            )
        return ReleaseRecommendation("INCONCLUSIVE", tuple(reasons))

    if run.failed_count:
        return ReleaseRecommendation(
            "BLOCK",
            (
                f"{run.failed_count} tested configuration(s) failed application assertions.",
                "Testing completed without unresolved infrastructure errors and restoration was verified.",
            ),
        )
    if run.passed_count == run.planned_configuration_count:
        return ReleaseRecommendation(
            "PASS",
            (
                "All planned configurations passed and original Sandbox restoration was verified.",
                "This observed result is a release recommendation, not a guarantee of universal production safety.",
            ),
        )
    return ReleaseRecommendation(
        "INCONCLUSIVE", ("Available execution evidence does not support a release decision.",)
    )


def _duration_ms(run: TestRun) -> float | None:
    if run.started_at is None or run.completed_at is None:
        return None
    try:
        started = datetime.fromisoformat(run.started_at)
        completed = datetime.fromisoformat(run.completed_at)
    except ValueError:
        return None
    duration = (completed - started).total_seconds() * 1000
    return round(duration, 3) if duration >= 0 else None


def _next_steps(
    recommendation: ReleaseRecommendation,
    interactions: tuple[InteractionCandidate, ...],
) -> tuple[str, ...]:
    if recommendation.decision == "PENDING":
        return ("Wait for execution and verified restoration to finish.",)
    if recommendation.decision == "INCONCLUSIVE":
        return (
            "Resolve infrastructure or evidence gaps, verify Sandbox restoration, and rerun the complete profile.",
            "Review any recorded application regressions independently of the inconclusive release gate.",
        )
    if recommendation.decision == "BLOCK":
        steps = [
            "Do not release the tested flag configuration until the failed assertions are investigated.",
            "Reproduce and fix the failing application behavior, then rerun the complete profile.",
        ]
        if interactions:
            steps.insert(
                1,
                "Prioritize the highest-ranked observed flag-state interaction and its supporting configurations.",
            )
        return tuple(steps)
    return (
        "Review the tested scope and supporting evidence before making the release decision.",
        "Continue normal staged rollout and monitoring; this report does not guarantee universal production safety.",
    )


def build_risk_report(run: TestRun) -> RiskReport:
    recommendation = recommend_release(run)
    interactions = analyze_flag_interactions(run)
    application_tested = run.passed_count + run.failed_count
    coverage = (
        run.executed_configuration_count / run.planned_configuration_count
        if run.planned_configuration_count > 0
        else 0.0
    )
    failure_rate = (
        run.failed_count / application_tested if application_tested else None
    )
    return RiskReport(
        run_id=run.run_id,
        profile=run.profile,
        started_at=run.started_at,
        completed_at=run.completed_at,
        approval=run.approval.to_dict() if run.approval is not None else None,
        verified_environment=run.verified_environment,
        selected_flags=tuple(run.selected_flags),
        planned_configurations=run.planned_configuration_count,
        executed_configurations=run.executed_configuration_count,
        passed_configurations=run.passed_count,
        failed_configurations=run.failed_count,
        errored_configurations=run.errored_count,
        untested_configurations=run.untested_count,
        observed_configuration_coverage=coverage,
        observed_application_failure_rate=failure_rate,
        release_recommendation=recommendation,
        suspected_flag_interactions=interactions,
        configuration_evidence=tuple(
            _configuration_evidence(index, result)
            for index, result in enumerate(run.configurations)
        ),
        execution_duration_ms=_duration_ms(run),
        restoration=asdict(run.restoration),
        recommended_next_steps=_next_steps(recommendation, interactions),
        limitations=(
            "Flag patterns are observed associations in this test evidence, not proven causes.",
            "Results cover only the selected flags, profile, inputs, environment, and execution time.",
            "A PASS recommendation does not guarantee universal production safety.",
            "Reports are process-local and are lost when the backend restarts.",
            "FlagShield does not deploy or modify Production as part of release analysis.",
        ),
    )


def export_risk_report_json(run: TestRun) -> str:
    """Serialize one complete report for the download endpoint."""
    return json.dumps(build_risk_report(run).to_dict(), indent=2, ensure_ascii=False)
