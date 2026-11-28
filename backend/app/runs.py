"""Bounded in-process registry for one local M5 execution task at a time."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable

from backend.app.checkout_profile import get_profile
from backend.app.config import FlagsmithSettings
from backend.app.flagsmith import FlagsmithClient
from backend.app.engine import (
    ApprovalEvidence,
    CombinationTestEngine,
    TestRun,
    create_test_run,
)
from backend.app.profiles import TestProfile


class ConcurrentRunError(RuntimeError):
    """Raised when a run is already active in this backend process."""


RunExecutor = Callable[[TestRun, TestProfile], Awaitable[TestRun]]


async def execute_real_run(run: TestRun, profile: TestProfile) -> TestRun:
    settings = FlagsmithSettings.from_env()
    async with FlagsmithClient(settings) as client:
        return await CombinationTestEngine(client).execute(run, profile)


class RunRegistry:
    """Small polling registry; intentionally suitable only for one API worker."""

    def __init__(
        self,
        *,
        max_runs: int = 50,
        executor: RunExecutor = execute_real_run,
    ) -> None:
        if max_runs < 1:
            raise ValueError("Run registry capacity must be positive.")
        self.max_runs = max_runs
        self._executor = executor
        self._runs: OrderedDict[str, TestRun] = OrderedDict()
        self._active_task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def start(
        self,
        profile_name: str,
        flags: list[str],
        approval: ApprovalEvidence,
    ) -> TestRun:
        profile = get_profile(profile_name)
        run = create_test_run(profile, flags, approval)
        async with self._lock:
            if self._active_task is not None and not self._active_task.done():
                raise ConcurrentRunError("A test run is already active.")
            self._trim()
            self._runs[run.run_id] = run
            self._active_task = asyncio.create_task(
                self._execute(run, profile),
                name=f"flagshield-run-{run.run_id}",
            )
        return run

    def get(self, run_id: str) -> TestRun | None:
        return self._runs.get(run_id)

    def list_runs(self) -> tuple[TestRun, ...]:
        """Return newest runs first without exposing mutable registry internals."""
        return tuple(reversed(self._runs.values()))

    async def shutdown(self) -> None:
        task = self._active_task
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _execute(self, run: TestRun, profile: TestProfile) -> None:
        try:
            await self._executor(run, profile)
        except asyncio.CancelledError:
            return
        except Exception:
            # Engine boundaries normally sanitize failures. Keep task failures safe.
            run.status = "errored"
            run.failure_reason = "The test run stopped after an internal execution error."

    def _trim(self) -> None:
        while len(self._runs) >= self.max_runs:
            self._runs.popitem(last=False)
