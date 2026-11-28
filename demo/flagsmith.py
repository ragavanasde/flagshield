"""SDK-only Flagsmith evaluation for the checkout demo."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHECKOUT_REQUIRED_FLAGS = ("checkout_v2", "smart_discount", "express_delivery")


class DemoConfigurationError(ValueError):
    """Raised when demo evaluation configuration is missing or invalid."""


class FlagEvaluationError(RuntimeError):
    """Raised when current feature states cannot be evaluated safely."""


@dataclass(frozen=True, slots=True)
class DemoFlagsmithSettings:
    """Only the SDK configuration required by the demo application."""

    base_url: str
    environment_key: str

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or not parsed.path.rstrip("/").endswith("/api/v1")
        ):
            raise DemoConfigurationError(
                "FLAGSMITH_BASE_URL must be an HTTP(S) API URL ending in /api/v1."
            )
        if not self.environment_key:
            raise DemoConfigurationError(
                "FLAGSMITH_ENVIRONMENT_KEY must not be empty."
            )
        object.__setattr__(self, "base_url", self.base_url.rstrip("/") + "/")

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        dotenv_path: Path | None = None,
    ) -> DemoFlagsmithSettings:
        if environ is None:
            load_dotenv(dotenv_path or PROJECT_ROOT / ".env", override=False)
            source: Mapping[str, str] = os.environ
        else:
            source = environ

        base_url = source.get("FLAGSMITH_BASE_URL", "").strip()
        environment_key = source.get("FLAGSMITH_ENVIRONMENT_KEY", "").strip()
        missing = [
            name
            for name, value in (
                ("FLAGSMITH_BASE_URL", base_url),
                ("FLAGSMITH_ENVIRONMENT_KEY", environment_key),
            )
            if not value
        ]
        if missing:
            raise DemoConfigurationError(
                "Missing required demo configuration: " + ", ".join(missing)
            )
        return cls(base_url=base_url, environment_key=environment_key)


@dataclass(frozen=True, slots=True)
class EvaluatedFeatureStates:
    checkout_v2: bool
    smart_discount: bool
    express_delivery: bool

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


class FlagsmithEvaluator:
    """Fetch evaluated flags from Flagsmith for each checkout request."""

    def __init__(
        self,
        settings: DemoFlagsmithSettings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self._owns_http_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=settings.base_url,
            timeout=httpx.Timeout(10.0, connect=5.0),
            follow_redirects=False,
        )

    async def __aenter__(self) -> FlagsmithEvaluator:
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_http_client:
            await self._http.aclose()

    async def evaluate(self) -> EvaluatedFeatureStates:
        states = await self.evaluate_named(CHECKOUT_REQUIRED_FLAGS)
        return EvaluatedFeatureStates(
            checkout_v2=states["checkout_v2"],
            smart_discount=states["smart_discount"],
            express_delivery=states["express_delivery"],
        )

    async def evaluate_named(
        self,
        required_flags: tuple[str, ...],
    ) -> dict[str, bool]:
        if not required_flags or any(not name for name in required_flags) or len(
            set(required_flags)
        ) != len(required_flags):
            raise FlagEvaluationError("Required evaluated flag names are invalid.")
        try:
            response = await self._http.get(
                "flags/",
                headers={"X-Environment-Key": self.settings.environment_key},
            )
        except httpx.RequestError as exc:
            raise FlagEvaluationError(
                "Flagsmith evaluation is unavailable."
            ) from exc

        if response.status_code in {401, 403}:
            raise FlagEvaluationError("Flagsmith evaluation authentication failed.")
        if not response.is_success:
            raise FlagEvaluationError("Flagsmith evaluation failed.")
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise FlagEvaluationError(
                "Flagsmith returned an invalid evaluation response."
            ) from exc
        if not isinstance(payload, list):
            raise FlagEvaluationError(
                "Flagsmith returned an invalid evaluation response."
            )

        states: dict[str, bool] = {}
        for raw_flag in payload:
            if not isinstance(raw_flag, Mapping):
                raise FlagEvaluationError(
                    "Flagsmith returned an invalid evaluated flag."
                )
            feature = raw_flag.get("feature")
            if not isinstance(feature, Mapping):
                raise FlagEvaluationError(
                    "Flagsmith returned an invalid evaluated feature."
                )
            name = feature.get("name")
            if name not in required_flags:
                continue
            enabled = raw_flag.get("enabled")
            if feature.get("type") != "STANDARD" or not isinstance(enabled, bool):
                raise FlagEvaluationError(
                    f"Required feature '{name}' is not an evaluated Boolean flag."
                )
            if name in states:
                raise FlagEvaluationError(
                    f"Required feature '{name}' was evaluated more than once."
                )
            states[name] = enabled

        missing = [name for name in required_flags if name not in states]
        if missing:
            raise FlagEvaluationError(
                "Missing required evaluated flags: " + ", ".join(missing)
            )
        return states


async def flagsmith_evaluator_dependency() -> AsyncIterator[FlagsmithEvaluator]:
    settings = DemoFlagsmithSettings.from_env()
    async with FlagsmithEvaluator(settings) as evaluator:
        yield evaluator
