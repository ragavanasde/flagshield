"""Regression coverage for the second application profile through the generic engine."""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from typing import Any

import httpx
from fastapi.testclient import TestClient

from backend.app.checkout_profile import get_profile
from backend.app.data_pipeline_profile import DATA_PIPELINE_PROFILE
from backend.app.engine import CombinationTestEngine, create_test_run
from backend.app.flagsmith import FlagsmithClient, flagsmith_client_dependency
from backend.app.main import app
from backend.app.reports import build_risk_report
from backend.tests.approval_helpers import StubApprovalClient, approval_evidence
from backend.tests.test_sandbox import FakeFlagsmith, settings
from demo.data_pipeline import run_data_pipeline


PIPELINE_FLAGS = ["incremental_load", "deduplication", "schema_validation"]


class DataPipelineFlagsmith(FakeFlagsmith):
    def __init__(self) -> None:
        super().__init__()
        for offset, name in enumerate(PIPELINE_FLAGS, start=0):
            feature_id = 21 + offset
            state_id = 201 + offset
            self.features.append(
                {
                    "id": feature_id,
                    "uuid": f"feature-uuid-{feature_id}",
                    "name": name,
                    "type": "STANDARD",
                    "project": 1,
                    "is_archived": False,
                }
            )
            self.states[state_id] = {
                "id": state_id,
                "feature": feature_id,
                "environment": 7,
                "identity": None,
                "feature_segment": None,
                "enabled": False,
                "feature_state_value": None,
                "multivariate_feature_state_values": [],
            }

    def pipeline_states(self) -> dict[str, bool]:
        return {
            name: next(
                state["enabled"]
                for state in self.states.values()
                if state["feature"]
                == next(feature["id"] for feature in self.features if feature["name"] == name)
            )
            for name in PIPELINE_FLAGS
        }


def pipeline_handler(fake: DataPipelineFlagsmith) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("http://127.0.0.1:8082/data-pipeline")
        dataset_id = json.loads(request.content)["dataset_id"]
        return httpx.Response(
            200,
            json=asdict(run_data_pipeline(dataset_id, fake.pipeline_states())),
        )

    return handler


async def execute_pipeline():
    fake = DataPipelineFlagsmith()
    async with (
        httpx.AsyncClient(
            base_url="http://flagsmith.test/api/v1/",
            transport=httpx.MockTransport(fake.handler),
        ) as flags_http,
        httpx.AsyncClient(transport=httpx.MockTransport(pipeline_handler(fake))) as app_http,
    ):
        client = FlagsmithClient(settings(), http_client=flags_http)
        run = create_test_run(
            DATA_PIPELINE_PROFILE,
            PIPELINE_FLAGS,
            approval_evidence(PIPELINE_FLAGS, profile="data_pipeline"),
        )
        await CombinationTestEngine(client, app_http).execute(
            run, DATA_PIPELINE_PROFILE
        )
    return run, fake


def test_data_pipeline_profile_is_registered_with_independent_assertions() -> None:
    profile = get_profile("data_pipeline")
    assert profile is DATA_PIPELINE_PROFILE
    assert profile.path == "/data-pipeline"
    assert [assertion.field for assertion in profile.assertions] == [
        "record_count",
        "unique_record_ids",
        "updated_field_values",
        "missing_record_ids",
        "duplicate_record_ids",
    ]


def test_data_pipeline_profile_rejects_checkout_flags_at_approval() -> None:
    app.dependency_overrides[flagsmith_client_dependency] = StubApprovalClient
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/tests/approval",
                json={"profile": "data_pipeline", "flags": ["checkout_v2"]},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert "not valid" in response.json()["detail"]


def test_generic_engine_detects_pipeline_interaction_and_restores() -> None:
    run, fake = asyncio.run(execute_pipeline())

    assert run.status == "completed_with_failures"
    assert (
        run.planned_configuration_count,
        run.executed_configuration_count,
        run.passed_count,
        run.failed_count,
        run.errored_count,
        run.untested_count,
    ) == (8, 8, 6, 2, 0, 0)
    failures = [result for result in run.configurations if result.status == "failed"]
    assert all(result.configuration["incremental_load"] for result in failures)
    assert all(result.configuration["deduplication"] for result in failures)
    assert {
        result.configuration["schema_validation"] for result in failures
    } == {False, True}
    assert all(result.assertions[1].expected == 4 for result in failures)
    assert all(result.assertions[1].actual == 3 for result in failures)
    assert all(result.assertions[4].expected == [] for result in failures)
    assert all(result.assertions[4].actual == [103] for result in failures)

    report = build_risk_report(run)
    assert report.release_recommendation.decision == "BLOCK"
    assert report.suspected_flag_interactions[0].conditions == {
        "deduplication": True,
        "incremental_load": True,
    }
    assert run.restoration.verified is True
    assert fake.pipeline_states() == dict.fromkeys(PIPELINE_FLAGS, False)
