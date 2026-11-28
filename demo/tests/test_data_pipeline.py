"""Focused tests for the deterministic synthetic data-pipeline target."""

from __future__ import annotations

from collections.abc import AsyncIterator
from itertools import product

import pytest
from fastapi.testclient import TestClient

from demo.app import app
from demo.data_pipeline import result_to_dict, run_data_pipeline
from demo.flagsmith import flagsmith_evaluator_dependency


PIPELINE_FLAGS = ("incremental_load", "deduplication", "schema_validation")


@pytest.mark.parametrize(
    ("incremental_load", "deduplication", "schema_validation"),
    tuple(product((False, True), repeat=3)),
)
def test_pipeline_has_exactly_one_two_flag_defect_pattern(
    incremental_load: bool,
    deduplication: bool,
    schema_validation: bool,
) -> None:
    states = {
        "incremental_load": incremental_load,
        "deduplication": deduplication,
        "schema_validation": schema_validation,
    }
    result = result_to_dict(run_data_pipeline("customer_updates_v1", states))

    assert result["duplicate_record_ids"] == []
    if incremental_load and deduplication:
        assert result["record_count"] == 3
        assert result["unique_record_ids"] == [101, 102, 104]
        assert result["updated_field_values"] == {
            "acct-1": "pending",
            "acct-2": "active",
            "acct-3": "active",
        }
        assert result["missing_record_ids"] == [103]
    else:
        assert result["record_count"] == 4
        assert result["unique_record_ids"] == [101, 102, 103, 104]
        assert result["updated_field_values"] == {
            "acct-1": "active",
            "acct-2": "active",
            "acct-3": "active",
        }
        assert result["missing_record_ids"] == []


class StubPipelineEvaluator:
    def __init__(self, states: dict[str, bool]) -> None:
        self.states = states
        self.requested: tuple[str, ...] | None = None

    async def evaluate_named(self, required: tuple[str, ...]) -> dict[str, bool]:
        self.requested = required
        return self.states


def test_data_pipeline_endpoint_uses_only_its_profile_flags() -> None:
    evaluator = StubPipelineEvaluator(
        {
            "incremental_load": True,
            "deduplication": True,
            "schema_validation": False,
        }
    )

    async def override() -> AsyncIterator[StubPipelineEvaluator]:
        yield evaluator

    app.dependency_overrides[flagsmith_evaluator_dependency] = override
    try:
        with TestClient(app) as client:
            response = client.post(
                "/data-pipeline",
                json={"dataset_id": "customer_updates_v1"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["missing_record_ids"] == [103]
    assert evaluator.requested == PIPELINE_FLAGS


@pytest.mark.parametrize(
    "body",
    [{}, {"dataset_id": "unknown"}, {"dataset_id": "customer_updates_v1", "extra": 1}],
)
def test_data_pipeline_endpoint_rejects_untrusted_inputs(body: dict[str, object]) -> None:
    evaluator = StubPipelineEvaluator(dict.fromkeys(PIPELINE_FLAGS, False))

    async def override() -> AsyncIterator[StubPipelineEvaluator]:
        yield evaluator

    app.dependency_overrides[flagsmith_evaluator_dependency] = override
    try:
        with TestClient(app) as client:
            response = client.post("/data-pipeline", json=body)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
    assert evaluator.requested is None
