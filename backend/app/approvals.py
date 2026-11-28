"""Short-lived, one-use execution approval challenges."""

from __future__ import annotations

import asyncio
import secrets
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from backend.app.engine import ApprovalEvidence, ApprovedExecutionScope


class ApprovalChallengeError(ValueError):
    """Raised when an execution approval challenge cannot be accepted."""


@dataclass(slots=True)
class ApprovalChallenge:
    challenge_id: str
    issued_at: datetime
    expires_at: datetime
    scope: ApprovedExecutionScope
    consumed_at: datetime | None = None

    def to_dict(self) -> dict[str, object]:
        evidence = ApprovalEvidence(
            acknowledged_at=self.issued_at.isoformat(),
            scope=self.scope,
        ).to_dict()
        return {
            "challenge_id": self.challenge_id,
            "issued_at": self.issued_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "scope": evidence["scope"],
        }


class ApprovalChallengeRegistry:
    """Bounded in-memory store for scoped execution approval challenges."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 300.0,
        max_challenges: int = 100,
    ) -> None:
        if ttl_seconds <= 0 or max_challenges < 1:
            raise ValueError("Approval challenge limits must be positive.")
        self.ttl = timedelta(seconds=ttl_seconds)
        self.max_challenges = max_challenges
        self._challenges: OrderedDict[str, ApprovalChallenge] = OrderedDict()
        self._lock = asyncio.Lock()

    async def issue(self, scope: ApprovedExecutionScope) -> ApprovalChallenge:
        now = datetime.now(UTC)
        challenge = ApprovalChallenge(
            challenge_id=secrets.token_urlsafe(24),
            issued_at=now,
            expires_at=now + self.ttl,
            scope=scope,
        )
        async with self._lock:
            self._discard_expired(now)
            while len(self._challenges) >= self.max_challenges:
                self._challenges.popitem(last=False)
            self._challenges[challenge.challenge_id] = challenge
        return challenge

    async def consume(
        self,
        challenge_id: str,
        scope: ApprovedExecutionScope,
    ) -> ApprovalEvidence:
        now = datetime.now(UTC)
        async with self._lock:
            challenge = self._challenges.get(challenge_id)
            if challenge is None:
                raise ApprovalChallengeError(
                    "Approval challenge is missing or no longer available."
                )
            if challenge.consumed_at is not None:
                raise ApprovalChallengeError(
                    "Approval challenge has already been used."
                )
            if now >= challenge.expires_at:
                self._challenges.pop(challenge_id, None)
                raise ApprovalChallengeError(
                    "Approval challenge has expired; review a fresh execution plan."
                )
            if challenge.scope != scope:
                raise ApprovalChallengeError(
                    "Approval challenge does not match the requested execution scope."
                )
            challenge.consumed_at = now
            return ApprovalEvidence(
                acknowledged_at=now.isoformat(),
                scope=scope,
            )

    def _discard_expired(self, now: datetime) -> None:
        expired = [
            challenge_id
            for challenge_id, challenge in self._challenges.items()
            if now >= challenge.expires_at
        ]
        for challenge_id in expired:
            self._challenges.pop(challenge_id, None)
