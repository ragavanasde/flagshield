"""Orchestrate approved FlagShield runs using the backend and official CLI."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from flagshield_client.flagsmith_cli import (
    CliDiscovery,
    OfficialCliError,
    OfficialFlagsmithCli,
)


TERMINAL_STATUSES = {
    "passed",
    "completed_with_failures",
    "errored",
    "restoration_failed",
    "cancelled",
}


class ReleaseSafetyError(RuntimeError):
    """A sanitized client or backend orchestration failure."""


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    profile: str
    flags: tuple[str, ...]
    planned_count: int
    challenge_id: str
    expires_at: str
    scope: dict[str, Any]
    original_states: dict[str, bool]
    cli_version: str
    project_name: str


class FlagShieldApi:
    def __init__(self, base_url: str, timeout_seconds: float = 15.0) -> None:
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout_seconds,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    def _json(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.RequestError as exc:
            raise ReleaseSafetyError("FlagShield backend is unavailable.") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except (ValueError, AttributeError):
                detail = None
            message = detail if isinstance(detail, str) else "Backend request failed safely."
            raise ReleaseSafetyError(message)
        try:
            payload = response.json()
        except ValueError as exc:
            raise ReleaseSafetyError("FlagShield backend returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise ReleaseSafetyError("FlagShield backend returned an invalid response.")
        return payload

    def status(self) -> dict[str, Any]:
        return self._json("GET", "api/flagsmith/status")

    def flags(self) -> dict[str, Any]:
        return self._json("GET", "api/flagsmith/flags")

    def approval_plan(self, profile: str, flags: tuple[str, ...]) -> dict[str, Any]:
        return self._json(
            "POST",
            "api/tests/approval",
            json={"profile": profile, "flags": list(flags)},
        )

    def start(self, plan: ExecutionPlan) -> dict[str, Any]:
        return self._json(
            "POST",
            "api/tests/run",
            json={
                "profile": plan.profile,
                "flags": list(plan.flags),
                "approval": {
                    "acknowledged": True,
                    "challenge_id": plan.challenge_id,
                    "scope": plan.scope,
                },
            },
        )

    def run(self, run_id: str) -> dict[str, Any]:
        return self._json("GET", f"api/tests/runs/{run_id}")

    def report(self, run_id: str) -> dict[str, Any]:
        return self._json("GET", f"api/reports/{run_id}")

    def export(self, run_id: str, destination: Path) -> None:
        try:
            response = self._client.get(f"api/reports/{run_id}/export")
        except httpx.RequestError as exc:
            raise ReleaseSafetyError("Report export failed safely.") from exc
        if response.status_code != 200:
            raise ReleaseSafetyError("Report export failed safely.")
        try:
            json.loads(response.content)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ReleaseSafetyError("Exported report was not valid JSON.") from exc
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(response.content)


class ReleaseSafetyClient:
    def __init__(
        self,
        api: FlagShieldApi,
        cli: OfficialFlagsmithCli,
        *,
        poll_timeout_seconds: float = 180.0,
        poll_interval_seconds: float = 1.0,
        output: Callable[[str], None] = print,
    ) -> None:
        self.api = api
        self.cli = cli
        self.poll_timeout_seconds = poll_timeout_seconds
        self.poll_interval_seconds = poll_interval_seconds
        self.output = output

    @staticmethod
    def _validate_discovery(
        discovery: CliDiscovery,
        status: dict[str, Any],
        api_flags: dict[str, Any],
        selected: tuple[str, ...],
        require_off: tuple[str, ...],
    ) -> None:
        if (
            discovery.environment_name != "Sandbox"
            or status.get("environment") != "Sandbox"
            or status.get("environment_id") != discovery.environment_id
            or status.get("project_id") != discovery.project_id
            or api_flags.get("project_id") != discovery.project_id
            or api_flags.get("environment") != "Sandbox"
        ):
            raise ReleaseSafetyError(
                "Official CLI and FlagShield did not verify the same Sandbox target."
            )
        normalized = api_flags.get("flags")
        if not isinstance(normalized, list):
            raise ReleaseSafetyError("FlagShield returned invalid feature discovery data.")
        api_states = {
            item.get("name"): item.get("enabled")
            for item in normalized
            if isinstance(item, dict)
        }
        for name in (*selected, *require_off):
            flag = discovery.flags.get(name)
            if flag is None:
                raise ReleaseSafetyError(f"Selected feature '{name}' was not found.")
            if flag.feature_type.lower() != "standard":
                raise ReleaseSafetyError(
                    f"Selected feature '{name}' is not a supported Boolean flag."
                )
            if api_states.get(name) is not flag.enabled:
                raise ReleaseSafetyError(
                    f"Official CLI and FlagShield disagree on '{name}'."
                )
        for name in require_off:
            if discovery.flags[name].enabled:
                raise ReleaseSafetyError(
                    f"Required safety condition failed: '{name}' must remain OFF."
                )

    def plan(
        self,
        profile: str,
        flags: tuple[str, ...],
        require_off: tuple[str, ...] = (),
    ) -> ExecutionPlan:
        if not 1 <= len(flags) <= 6 or len(set(flags)) != len(flags):
            raise ReleaseSafetyError("Select between one and six unique feature flags.")
        discovery = self.cli.discover()
        self._validate_discovery(
            discovery,
            self.api.status(),
            self.api.flags(),
            flags,
            require_off,
        )
        challenge = self.api.approval_plan(profile, flags)
        scope = challenge.get("scope")
        if not isinstance(scope, dict):
            raise ReleaseSafetyError("Backend approval plan was invalid.")
        target = scope.get("target")
        if (
            scope.get("profile") != profile
            or scope.get("selected_flags") != list(flags)
            or scope.get("planned_configuration_count") != 2 ** len(flags)
            or not isinstance(target, dict)
            or target.get("environment_id") != discovery.environment_id
            or target.get("environment_name") != "Sandbox"
            or target.get("project_id") != discovery.project_id
        ):
            raise ReleaseSafetyError(
                "Backend approval plan changed the verified execution scope."
            )
        challenge_id = challenge.get("challenge_id")
        expires_at = challenge.get("expires_at")
        if not isinstance(challenge_id, str) or not isinstance(expires_at, str):
            raise ReleaseSafetyError("Backend approval challenge was invalid.")
        return ExecutionPlan(
            profile=profile,
            flags=flags,
            planned_count=2 ** len(flags),
            challenge_id=challenge_id,
            expires_at=expires_at,
            scope=scope,
            original_states=discovery.states,
            cli_version=discovery.cli_version,
            project_name=discovery.project_name,
        )

    def show_plan(self, plan: ExecutionPlan, require_off: tuple[str, ...]) -> None:
        target = plan.scope["target"]
        self.output("FLAGSHIELD EXECUTION PLAN")
        self.output(f"Project: {plan.project_name} (ID {target['project_id']})")
        self.output(
            f"Target: {target['environment_name']} (ID {target['environment_id']})"
        )
        self.output(f"Profile: {plan.profile}")
        self.output(f"Flags: {', '.join(plan.flags)}")
        self.output(f"Planned configurations: {plan.planned_count}")
        if require_off:
            self.output(f"Required OFF: {', '.join(require_off)}")
        self.output("Temporary operations: selected Sandbox flags only")
        self.output("Restoration: restore original states and verify with backend + CLI")
        self.output(f"Approval expires: {plan.expires_at}")

    def poll(self, run_id: str) -> dict[str, Any]:
        deadline = time.monotonic() + self.poll_timeout_seconds
        while time.monotonic() < deadline:
            run = self.api.run(run_id)
            if run.get("status") in TERMINAL_STATUSES:
                return run
            time.sleep(self.poll_interval_seconds)
        raise ReleaseSafetyError("Polling timed out before a terminal result.")

    def execute(
        self,
        plan: ExecutionPlan,
        require_off: tuple[str, ...],
        export_path: Path,
    ) -> int:
        started = self.api.start(plan)
        run_id = started.get("run_id")
        if not isinstance(run_id, str):
            raise ReleaseSafetyError("Backend did not return a run identifier.")
        run = self.poll(run_id)
        report = self.api.report(run_id)
        self.api.export(run_id, export_path)

        post = self.cli.discover()
        restoration_match = post.states == plan.original_states
        required_off_match = all(not post.states.get(name, True) for name in require_off)
        backend_restoration = report.get("restoration")
        backend_verified = (
            isinstance(backend_restoration, dict)
            and backend_restoration.get("verified") is True
        )
        restored = restoration_match and required_off_match and backend_verified
        recommendation = report.get("release_recommendation")
        decision = (
            recommendation.get("decision")
            if isinstance(recommendation, dict)
            else "INCONCLUSIVE"
        )
        counts = report.get("counts") if isinstance(report.get("counts"), dict) else {}
        self.output(
            "RESULT "
            f"{decision}: {counts.get('executed', 0)}/{counts.get('planned', 0)} "
            f"configurations, {counts.get('passed', 0)} passed, "
            f"{counts.get('failed', 0)} failed"
        )
        self.output(f"Measured duration: {report.get('execution_duration_ms')} ms")
        self.output(
            "Restoration: "
            f"backend={'verified' if backend_verified else 'unverified'}, "
            f"official-cli={'matched' if restoration_match else 'mismatch'}"
        )
        self.output(f"Report: {export_path}")
        if not restored:
            return 2
        if decision == "PASS":
            return 0
        if decision == "BLOCK":
            return 1
        return 2

    def run_interactive(
        self,
        profile: str,
        flags: tuple[str, ...],
        require_off: tuple[str, ...],
        export_path: Path,
        approval_input: Callable[[str], str] = input,
    ) -> int:
        plan = self.plan(profile, flags, require_off)
        self.show_plan(plan, require_off)
        try:
            response = approval_input(
                "Type APPROVE to authorize this exact temporary Sandbox execution: "
            )
        except (EOFError, KeyboardInterrupt):
            response = ""
        if response.strip() != "APPROVE":
            self.output("CANCELLED: no run was submitted and no flags were mutated.")
            return 3
        return self.execute(plan, require_off, export_path)


def run_safely(action: Callable[[], int], output: Callable[[str], None] = print) -> int:
    try:
        return action()
    except (OfficialCliError, ReleaseSafetyError) as exc:
        output(f"INCONCLUSIVE: {exc}")
        return 2
