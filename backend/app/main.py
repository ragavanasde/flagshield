"""FastAPI entry point for the FlagShield backend."""

from fastapi import FastAPI

app = FastAPI(
    title="FlagShield API",
    description="Test Before You Toggle.",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Report whether the API process is available."""
    return {"status": "ok"}
