"""Transaction-style temporary configuration for the verified Sandbox."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass

from backend.app.flagsmith import (
    FlagStateSnapshot,
    FlagsmithClient,
    FlagsmithError,
    SandboxSnapshot,
)


class InvalidBooleanConfigurationError(FlagsmithError):
    """Raised when a requested temporary configuration is invalid."""


class PartialUpdateError(FlagsmithError):
    """Raised when an apply operation fails after one or more changes."""

    def __init__(self, applied: tuple[str, ...], failed: str) -> None:
        self.applied = applied
        self.failed = failed
        super().__init__(
            f"Temporary configuration partially applied; update failed for '{failed}'."
        )


class ConcurrentExecutionError(FlagsmithError):
    """Raised when another temporary configuration is active in this process."""


@dataclass(frozen=True, slots=True)
class RestorationReport:
    """Outcome of best-effort restoration and evaluated verification."""

    attempted: tuple[str, ...]
    restored: tuple[str, ...]
    failed: tuple[str, ...]
    verified: bool

    @property
    def succeeded(self) -> bool:
        return self.verified and not self.failed


class RestorationError(FlagsmithError):
    """Raised when original Sandbox states cannot be safely verified."""

    def __init__(self, report: RestorationReport) -> None:
        self.report = report
        failed = ", ".join(report.failed) if report.failed else "verification"
        super().__init__(f"Sandbox restoration failed or is unverified: {failed}.")


@dataclass(slots=True)
class TemporaryConfigurationSession:
    """Details of an active temporary configuration and its eventual restoration."""

    snapshot: SandboxSnapshot
    requested: tuple[tuple[str, bool], ...]
    applied: tuple[str, ...] = ()
    restoration: RestorationReport | None = None


@dataclass(slots=True)
class SandboxExecutionSession:
    """One guarded Sandbox snapshot reused across an exhaustive test run."""

    client: FlagsmithClient
    snapshot: SandboxSnapshot
    restoration: RestorationReport | None = None

    async def apply(self, configuration: Mapping[str, bool]) -> tuple[str, ...]:
        """Apply and verify one complete configuration of the selected flags."""
        requested = _validate_configuration(configuration)
        selected = {flag.name for flag in self.snapshot.flags}
        if set(requested) != selected:
            raise InvalidBooleanConfigurationError(
                "Each execution configuration must contain exactly the selected flags."
            )
        applied = await _apply_configuration(
            self.client, self.snapshot, requested
        )
        await self.client.verify_boolean_configuration(
            requested,
            expected_environment=self.snapshot.environment,
        )
        return applied


class _ProcessExecutionGuard:
    """Cross-event-loop, process-local non-blocking exclusivity guard."""

    _state_lock = threading.Lock()
    _active = False

    @classmethod
    def acquire(cls) -> None:
        with cls._state_lock:
            if cls._active:
                raise ConcurrentExecutionError(
                    "Another Sandbox temporary configuration is already active."
                )
            cls._active = True

    @classmethod
    def release(cls) -> None:
        with cls._state_lock:
            cls._active = False


def _validate_configuration(
    configuration: Mapping[str, bool],
) -> dict[str, bool]:
    if not isinstance(configuration, Mapping) or not configuration:
        raise InvalidBooleanConfigurationError(
            "A non-empty Boolean feature configuration is required."
        )
    validated: dict[str, bool] = {}
    for name, enabled in configuration.items():
        if not isinstance(name, str) or not name:
            raise InvalidBooleanConfigurationError(
                "Feature names must be non-empty strings."
            )
        if not isinstance(enabled, bool):
            raise InvalidBooleanConfigurationError(
                f"Feature '{name}' must have a Boolean enabled state."
            )
        validated[name] = enabled
    return validated


async def _apply_configuration(
    client: FlagsmithClient,
    snapshot: SandboxSnapshot,
    requested: Mapping[str, bool],
) -> tuple[str, ...]:
    applied: list[str] = []
    for flag in snapshot.flags:
        try:
            changed = await client.set_snapshot_flag_enabled(
                snapshot.environment,
                flag,
                requested[flag.name],
            )
        except FlagsmithError as exc:
            if applied:
                raise PartialUpdateError(tuple(applied), flag.name) from exc
            raise
        if changed:
            applied.append(flag.name)
    return tuple(applied)


async def _restore_snapshot(
    client: FlagsmithClient,
    snapshot: SandboxSnapshot,
) -> RestorationReport:
    attempted: list[str] = []
    restored: list[str] = []
    failed: list[str] = []
    for flag in snapshot.flags:
        try:
            changed = await client.set_snapshot_flag_enabled(
                snapshot.environment,
                flag,
                flag.enabled,
            )
            if changed:
                attempted.append(flag.name)
                restored.append(flag.name)
        except FlagsmithError:
            attempted.append(flag.name)
            failed.append(flag.name)

    verified = False
    try:
        await client.verify_boolean_configuration(
            {flag.name: flag.enabled for flag in snapshot.flags},
            expected_environment=snapshot.environment,
        )
        verified = True
    except FlagsmithError:
        verified = False

    return RestorationReport(
        attempted=tuple(attempted),
        restored=tuple(restored),
        failed=tuple(failed),
        verified=verified,
    )


async def _restore_despite_cancellation(
    client: FlagsmithClient,
    snapshot: SandboxSnapshot,
) -> tuple[RestorationReport, asyncio.CancelledError | None]:
    task = asyncio.create_task(_restore_snapshot(client, snapshot))
    try:
        return await asyncio.shield(task), None
    except asyncio.CancelledError as cancellation:
        report = await task
        return report, cancellation


@asynccontextmanager
async def temporary_sandbox_configuration(
    client: FlagsmithClient,
    configuration: Mapping[str, bool],
) -> AsyncIterator[TemporaryConfigurationSession]:
    """Apply and always attempt to restore a verified Sandbox configuration.

    The exclusivity guard protects only this Python process. It cannot prevent
    external writers or concurrent mutation from another worker process, and it
    cannot guarantee restoration after process termination.
    """
    _ProcessExecutionGuard.acquire()
    snapshot: SandboxSnapshot | None = None
    session: TemporaryConfigurationSession | None = None
    try:
        requested = _validate_configuration(configuration)
        snapshot = await client.capture_boolean_snapshot(tuple(requested))
        session = TemporaryConfigurationSession(
            snapshot=snapshot,
            requested=tuple(requested.items()),
        )
        try:
            session.applied = await _apply_configuration(
                client, snapshot, requested
            )
            await client.verify_boolean_configuration(
                requested,
                expected_environment=snapshot.environment,
            )
            yield session
        finally:
            report, cancellation = await _restore_despite_cancellation(
                client, snapshot
            )
            session.restoration = report
            if not report.succeeded:
                raise RestorationError(report)
            if cancellation is not None:
                raise cancellation
    finally:
        _ProcessExecutionGuard.release()


@asynccontextmanager
async def sandbox_execution_session(
    client: FlagsmithClient,
    feature_names: tuple[str, ...],
) -> AsyncIterator[SandboxExecutionSession]:
    """Hold one guard and one original snapshot across multiple configurations.

    This is the M5 execution primitive. It intentionally reuses the same M3
    mutation and restoration helpers, while avoiding nested temporary contexts.
    """
    _ProcessExecutionGuard.acquire()
    snapshot: SandboxSnapshot | None = None
    session: SandboxExecutionSession | None = None
    try:
        snapshot = await client.capture_boolean_snapshot(feature_names)
        session = SandboxExecutionSession(client=client, snapshot=snapshot)
        try:
            yield session
        finally:
            report, cancellation = await _restore_despite_cancellation(
                client, snapshot
            )
            session.restoration = report
            if not report.succeeded:
                raise RestorationError(report)
            if cancellation is not None:
                raise cancellation
    finally:
        _ProcessExecutionGuard.release()
