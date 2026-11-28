"""Tests for managed M5 run registration and polling progress."""

from __future__ import annotations

import asyncio

import pytest

from backend.app.runs import ConcurrentRunError, RunRegistry
from backend.tests.approval_helpers import approval_evidence


def test_concurrent_run_is_rejected_and_progress_is_visible() -> None:
    async def scenario() -> None:
        started = asyncio.Event()
        release = asyncio.Event()

        async def executor(run, _profile):
            run.status = "running"
            run.configurations[0].status = "passed"
            started.set()
            await release.wait()
            return run

        registry = RunRegistry(max_runs=2, executor=executor)
        first = await registry.start(
            "checkout", ["checkout_v2"], approval_evidence(["checkout_v2"])
        )
        await started.wait()
        polled = registry.get(first.run_id)
        assert polled is first
        assert polled.executed_configuration_count == 1
        assert polled.untested_count == 1
        with pytest.raises(ConcurrentRunError):
            await registry.start(
                "checkout", ["smart_discount"], approval_evidence(["smart_discount"])
            )
        release.set()
        await asyncio.sleep(0)
        await registry.shutdown()

    asyncio.run(scenario())


def test_registry_is_bounded_and_missing_ids_return_none() -> None:
    async def executor(run, _profile):
        run.status = "passed"
        return run

    async def scenario() -> None:
        registry = RunRegistry(max_runs=2, executor=executor)
        identifiers = []
        for _index in range(3):
            run = await registry.start(
                "checkout", ["checkout_v2"], approval_evidence(["checkout_v2"])
            )
            identifiers.append(run.run_id)
            await asyncio.sleep(0)
        assert registry.get(identifiers[0]) is None
        assert registry.get(identifiers[-1]) is not None
        assert registry.get("missing") is None

    asyncio.run(scenario())
