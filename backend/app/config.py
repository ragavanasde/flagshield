"""Validated application configuration."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigurationError(ValueError):
    """Raised when required configuration is missing or unsafe."""


@dataclass(frozen=True, slots=True)
class FlagsmithSettings:
    """Configuration required for read-only Flagsmith access."""

    base_url: str
    project_id: int
    sandbox_name: str
    environment_key: str
    management_api_key: str

    def __post_init__(self) -> None:
        parsed_url = urlsplit(self.base_url)
        if (
            parsed_url.scheme not in {"http", "https"}
            or not parsed_url.netloc
            or parsed_url.username
            or parsed_url.password
            or parsed_url.query
            or parsed_url.fragment
            or not parsed_url.path.rstrip("/").endswith("/api/v1")
        ):
            raise ConfigurationError(
                "FLAGSMITH_BASE_URL must be an HTTP(S) API URL ending in /api/v1."
            )
        if self.project_id <= 0:
            raise ConfigurationError("FLAGSMITH_PROJECT_ID must be a positive integer.")
        if self.sandbox_name != "Sandbox":
            raise ConfigurationError(
                "FLAGSMITH_SANDBOX_NAME must be exactly 'Sandbox'; other environments are rejected."
            )
        if not self.environment_key or not self.management_api_key:
            raise ConfigurationError("Flagsmith credentials must not be empty.")

        object.__setattr__(self, "base_url", self.base_url.rstrip("/") + "/")

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        dotenv_path: Path | None = None,
    ) -> FlagsmithSettings:
        """Load settings from the process environment and the project .env file."""
        if environ is None:
            load_dotenv(dotenv_path or PROJECT_ROOT / ".env", override=False)
            source: Mapping[str, str] = os.environ
        else:
            source = environ

        names = (
            "FLAGSMITH_BASE_URL",
            "FLAGSMITH_PROJECT_ID",
            "FLAGSMITH_SANDBOX_NAME",
            "FLAGSMITH_ENVIRONMENT_KEY",
            "FLAGSMITH_MANAGEMENT_API_KEY",
        )
        values = {name: source.get(name, "").strip() for name in names}
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ConfigurationError(
                "Missing required configuration: " + ", ".join(missing)
            )

        try:
            project_id = int(values["FLAGSMITH_PROJECT_ID"])
        except ValueError as exc:
            raise ConfigurationError(
                "FLAGSMITH_PROJECT_ID must be a positive integer."
            ) from exc

        return cls(
            base_url=values["FLAGSMITH_BASE_URL"],
            project_id=project_id,
            sandbox_name=values["FLAGSMITH_SANDBOX_NAME"],
            environment_key=values["FLAGSMITH_ENVIRONMENT_KEY"],
            management_api_key=values["FLAGSMITH_MANAGEMENT_API_KEY"],
        )
