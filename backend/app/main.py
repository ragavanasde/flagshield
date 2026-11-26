"""FastAPI entry point for the FlagShield backend."""

import re
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.app.config import ConfigurationError
from backend.app.flagsmith import (
    EnvironmentVerificationError,
    FlagsmithAuthenticationError,
    FlagsmithClient,
    FlagsmithError,
    FlagsmithInvalidResponseError,
    FlagsmithUnavailableError,
    flagsmith_client_dependency,
)
from backend.app.engine import FlagSelectionError
from backend.app.runs import ConcurrentRunError, RunRegistry
from backend.app.reports import build_risk_report, export_risk_report_json


run_registry = RunRegistry()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        await run_registry.shutdown()

app = FastAPI(
    title="FlagShield API",
    description="Test Before You Toggle.",
    version="0.6.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Report whether the API process is available."""
    return {"status": "ok"}


@app.exception_handler(ConfigurationError)
async def configuration_error_handler(
    _request: Request, _exc: ConfigurationError
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Flagsmith integration is not configured correctly."},
    )


@app.exception_handler(FlagsmithAuthenticationError)
async def authentication_error_handler(
    _request: Request, _exc: FlagsmithAuthenticationError
) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": "Flagsmith authentication failed."},
    )


@app.exception_handler(FlagsmithUnavailableError)
async def unavailable_error_handler(
    _request: Request, _exc: FlagsmithUnavailableError
) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Flagsmith is unavailable."},
    )


@app.exception_handler(EnvironmentVerificationError)
async def environment_error_handler(
    _request: Request, _exc: EnvironmentVerificationError
) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": "The configured Sandbox environment could not be verified."},
    )


@app.exception_handler(FlagsmithInvalidResponseError)
async def invalid_response_error_handler(
    _request: Request, _exc: FlagsmithInvalidResponseError
) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": "Flagsmith returned an invalid response."},
    )


@app.exception_handler(FlagsmithError)
async def flagsmith_error_handler(
    _request: Request, _exc: FlagsmithError
) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"detail": "Flagsmith integration failed safely."},
    )


FlagsmithClientDependency = Annotated[
    FlagsmithClient, Depends(flagsmith_client_dependency)
]


@app.get("/api/flagsmith/status", tags=["flagsmith"])
async def flagsmith_status(client: FlagsmithClientDependency) -> dict[str, object]:
    """Verify the configured read-only Sandbox connection."""
    return await client.connection_status()


@app.get("/api/flagsmith/flags", tags=["flagsmith"])
async def flagsmith_flags(client: FlagsmithClientDependency) -> dict[str, object]:
    """Return normalized evaluated Boolean flags from the verified Sandbox."""
    flags = await client.normalized_flags()
    return {
        "project_id": client.settings.project_id,
        "environment": client.settings.sandbox_name,
        "flags": flags,
    }


class TestRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: str = Field(min_length=1)
    flags: list[str] = Field(min_length=1, max_length=6)


def run_registry_dependency() -> RunRegistry:
    return run_registry


RunRegistryDependency = Annotated[RunRegistry, Depends(run_registry_dependency)]


@app.post("/api/tests/run", status_code=status.HTTP_202_ACCEPTED, tags=["tests"])
async def start_test_run(
    request: TestRunRequest,
    registry: RunRegistryDependency,
) -> dict[str, object]:
    """Start one managed local combination run and return its polling record."""
    try:
        run = await registry.start(request.profile, request.flags)
    except ConcurrentRunError as exc:
        raise HTTPException(status_code=409, detail="A test run is already active.") from exc
    except (FlagSelectionError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return run.to_dict()


@app.get("/api/tests/runs/{run_id}", tags=["tests"])
async def get_test_run(
    run_id: str,
    registry: RunRegistryDependency,
) -> dict[str, object]:
    run = registry.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Test run not found.")
    return run.to_dict()


@app.get("/api/reports", tags=["reports"])
async def list_reports(registry: RunRegistryDependency) -> dict[str, object]:
    reports = [build_risk_report(run).summary_dict() for run in registry.list_runs()]
    return {"count": len(reports), "reports": reports}


@app.get("/api/reports/{run_id}", tags=["reports"])
async def get_report(
    run_id: str,
    registry: RunRegistryDependency,
) -> dict[str, object]:
    run = registry.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    return build_risk_report(run).to_dict()


@app.get("/api/reports/{run_id}/export", tags=["reports"])
async def export_report(
    run_id: str,
    registry: RunRegistryDependency,
) -> Response:
    run = registry.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    safe_run_id = re.sub(r"[^A-Za-z0-9_-]", "-", run.run_id)
    return Response(
        content=export_risk_report_json(run),
        media_type="application/json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="flagshield-report-{safe_run_id}.json"'
            )
        },
    )
