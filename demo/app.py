"""Independent FastAPI application for the FlagShield checkout demo."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from demo.checkout import CheckoutResult, calculate_checkout
from demo.data_pipeline import DataPipelineResult, run_data_pipeline
from demo.flagsmith import (
    DemoConfigurationError,
    FlagEvaluationError,
    FlagsmithEvaluator,
    flagsmith_evaluator_dependency,
)

app = FastAPI(
    title="FlagShield Application Demo",
    description="Deterministic checkout and data-pipeline interaction targets.",
    version="0.5.0",
)


class CheckoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subtotal: Annotated[int, Field(strict=True, gt=0)]


class CheckoutResponse(BaseModel):
    subtotal: int
    discount: int
    shipping_charge: int
    payable_total: int
    checkout_version: str
    feature_states: dict[str, bool]


class DataPipelineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_id: Literal["customer_updates_v1"]


class DataPipelineResponse(BaseModel):
    dataset_id: str
    record_count: int
    unique_record_ids: list[int]
    updated_field_values: dict[str, str]
    missing_record_ids: list[int]
    duplicate_record_ids: list[int]
    feature_states: dict[str, bool]


EvaluatorDependency = Annotated[
    FlagsmithEvaluator, Depends(flagsmith_evaluator_dependency)
]


@app.exception_handler(DemoConfigurationError)
async def configuration_error_handler(
    _request: Request, _exc: DemoConfigurationError
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Checkout flag evaluation is not configured."},
    )


@app.exception_handler(FlagEvaluationError)
async def evaluation_error_handler(
    _request: Request, _exc: FlagEvaluationError
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Current checkout feature states are unavailable."},
    )


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/checkout", response_model=CheckoutResponse, tags=["checkout"])
async def checkout(
    request: CheckoutRequest,
    evaluator: EvaluatorDependency,
) -> CheckoutResult:
    states = await evaluator.evaluate()
    return calculate_checkout(request.subtotal, states)


@app.post(
    "/data-pipeline",
    response_model=DataPipelineResponse,
    tags=["data-pipeline"],
)
async def data_pipeline(
    request: DataPipelineRequest,
    evaluator: EvaluatorDependency,
) -> DataPipelineResult:
    states = await evaluator.evaluate_named(
        ("incremental_load", "deduplication", "schema_validation")
    )
    return run_data_pipeline(request.dataset_id, states)
