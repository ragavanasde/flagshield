"""Shared explicit-approval fixtures for API and registry tests."""

from fastapi.testclient import TestClient

from backend.app.engine import (
    ApprovalEvidence,
    ApprovedExecutionScope,
    ApprovedTarget,
)
from backend.app.flagsmith import VerifiedEnvironment


VERIFIED_TARGET = VerifiedEnvironment(id=7, name="Sandbox", project_id=1)


class StubApprovalClient:
    async def verify_environment(self) -> VerifiedEnvironment:
        return VERIFIED_TARGET


def approval_evidence(
    flags: list[str], profile: str = "checkout"
) -> ApprovalEvidence:
    return ApprovalEvidence(
        acknowledged_at="2026-01-01T00:00:00+00:00",
        scope=ApprovedExecutionScope(
            profile=profile,
            selected_flags=tuple(flags),
            planned_configuration_count=2 ** len(flags),
            target=ApprovedTarget(
                environment_id=VERIFIED_TARGET.id,
                environment_name=VERIFIED_TARGET.name,
                project_id=VERIFIED_TARGET.project_id,
            ),
        ),
    )


def approved_request(
    client: TestClient,
    flags: list[str],
    profile: str = "checkout",
) -> dict[str, object]:
    plan = client.post(
        "/api/tests/approval",
        json={"profile": profile, "flags": flags},
    )
    assert plan.status_code == 200
    challenge = plan.json()
    return {
        "profile": profile,
        "flags": flags,
        "approval": {
            "acknowledged": True,
            "challenge_id": challenge["challenge_id"],
            "scope": challenge["scope"],
        },
    }
