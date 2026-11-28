"""Regression tests for short-lived, one-use approval challenges."""

import asyncio

import pytest

from backend.app.approvals import ApprovalChallengeError, ApprovalChallengeRegistry
from backend.tests.approval_helpers import approval_evidence


def test_challenge_is_bound_to_scope_and_can_only_be_consumed_once() -> None:
    async def scenario() -> None:
        registry = ApprovalChallengeRegistry()
        scope = approval_evidence(["checkout_v2"]).scope
        mismatch = approval_evidence(["smart_discount"]).scope
        challenge = await registry.issue(scope)

        with pytest.raises(ApprovalChallengeError, match="does not match"):
            await registry.consume(challenge.challenge_id, mismatch)

        evidence = await registry.consume(challenge.challenge_id, scope)
        assert evidence.scope == scope
        assert evidence.acknowledged_at

        with pytest.raises(ApprovalChallengeError, match="already been used"):
            await registry.consume(challenge.challenge_id, scope)

    asyncio.run(scenario())


def test_expired_challenge_is_rejected() -> None:
    async def scenario() -> None:
        registry = ApprovalChallengeRegistry(ttl_seconds=0.001)
        scope = approval_evidence(["checkout_v2"]).scope
        challenge = await registry.issue(scope)
        await asyncio.sleep(0.01)

        with pytest.raises(ApprovalChallengeError, match="expired"):
            await registry.consume(challenge.challenge_id, scope)

    asyncio.run(scenario())
