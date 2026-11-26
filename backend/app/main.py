"""FastAPI entry point for the FlagShield backend."""

from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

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

app = FastAPI(
    title="FlagShield API",
    description="Test Before You Toggle.",
    version="0.1.0",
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
