"""Independent FastAPI application for the FlagShield checkout demo."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from demo.checkout import CheckoutResult, calculate_checkout
from demo.flagsmith import (
    DemoConfigurationError,
    FlagEvaluationError,
    FlagsmithEvaluator,
    flagsmith_evaluator_dependency,
)

app = FastAPI(
    title="FlagShield Checkout Demo",
    description="Realistic checkout target for feature-interaction testing.",
    version="0.4.0",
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
