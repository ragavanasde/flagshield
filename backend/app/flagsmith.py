"""HTTP integration with Flagsmith OSS and guarded Sandbox primitives."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import quote

import httpx

from backend.app.config import FlagsmithSettings


class FlagsmithError(RuntimeError):
    """Base class for sanitized Flagsmith integration failures."""


class FlagsmithAuthenticationError(FlagsmithError):
    """Raised when Flagsmith rejects configured credentials."""


class FlagsmithUnavailableError(FlagsmithError):
    """Raised when Flagsmith cannot be reached."""


class FlagsmithInvalidResponseError(FlagsmithError):
    """Raised when Flagsmith returns an unexpected response."""


class EnvironmentVerificationError(FlagsmithError):
    """Raised when the configured environment is not the expected Sandbox."""


class FlagsmithPermissionError(FlagsmithError):
    """Raised when management credentials lack mutation permission."""


class UnknownFeatureError(FlagsmithError):
    """Raised when a selected feature does not exist in the configured project."""


class UnsupportedFeatureError(FlagsmithError):
    """Raised when a selected feature cannot be safely mutated as a Boolean."""


class FeatureStateResolutionError(FlagsmithError):
    """Raised when a unique Sandbox environment feature state cannot be resolved."""


class EvaluationVerificationError(FlagsmithError):
    """Raised when evaluated flags do not match the expected configuration."""


@dataclass(frozen=True, slots=True)
class VerifiedEnvironment:
    id: int
    name: str
    project_id: int


@dataclass(frozen=True, slots=True)
class NormalizedFlag:
    feature_id: int
    feature_uuid: str | None
    feature_state_id: int
    name: str
    enabled: bool

    def to_dict(self) -> dict[str, int | str | bool | None]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class FlagStateSnapshot:
    """Original state and identifiers for one Sandbox Boolean feature."""

    feature_id: int
    feature_uuid: str | None
    feature_state_id: int
    name: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class SandboxSnapshot:
    """Verified environment identity and selected original feature states."""

    environment: VerifiedEnvironment
    flags: tuple[FlagStateSnapshot, ...]


class FlagsmithClient:
    """Client for reads and tightly guarded Sandbox feature-state updates."""

    _MAX_PAGES = 1_000

    def __init__(
        self,
        settings: FlagsmithSettings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self._owns_http_client = http_client is None
        self._http = http_client or httpx.AsyncClient(
            base_url=settings.base_url,
            timeout=httpx.Timeout(10.0, connect=5.0),
            follow_redirects=False,
        )

    async def __aenter__(self) -> FlagsmithClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._owns_http_client:
            await self._http.aclose()

    @property
    def _management_headers(self) -> dict[str, str]:
        return {"Authorization": f"Api-Key {self.settings.management_api_key}"}

    @property
    def _environment_headers(self) -> dict[str, str]:
        return {"X-Environment-Key": self.settings.environment_key}

    async def connection_status(self) -> dict[str, int | str | bool]:
        environment = await self.verify_environment()
        return {
            "connected": True,
            "environment_id": environment.id,
            "project_id": environment.project_id,
            "environment": environment.name,
        }

    async def verify_environment(self) -> VerifiedEnvironment:
        """Fail closed unless the key resolves to Sandbox in the configured project."""
        encoded_key = quote(self.settings.environment_key, safe="")
        try:
            payload = await self._get_json(
                f"environments/{encoded_key}/",
                headers=self._management_headers,
            )
        except FlagsmithInvalidResponseError as exc:
            raise EnvironmentVerificationError(
                "The configured Sandbox environment could not be verified."
            ) from exc

        data = self._mapping(payload)
        environment_id = self._integer(data.get("id"))
        project_id = self._integer(data.get("project"))
        name = data.get("name")
        if not isinstance(name, str):
            raise EnvironmentVerificationError(
                "The configured Sandbox environment could not be verified."
            )
        if name != "Sandbox" or name != self.settings.sandbox_name:
            raise EnvironmentVerificationError(
                "The configured environment is not the verified Sandbox target."
            )
        if project_id != self.settings.project_id:
            raise EnvironmentVerificationError(
                "The configured Sandbox does not belong to the configured project."
            )
        return VerifiedEnvironment(environment_id, name, project_id)

    async def normalized_flags(self) -> list[dict[str, int | str | bool | None]]:
        """Return evaluated standard flags after strict Sandbox verification."""
        environment = await self.verify_environment()
        features = await self._list_project_features()
        feature_states = await self._list_environment_feature_states()
        evaluated_flags = await self._get_evaluated_flags()

        features_by_id: dict[int, Mapping[str, Any]] = {}
        for raw_feature in features:
            feature = self._mapping(raw_feature)
            feature_id = self._integer(feature.get("id"))
            name = feature.get("name")
            if not isinstance(name, str) or not name:
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned invalid feature data."
                )
            if feature_id in features_by_id:
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned duplicate feature identifiers."
                )
            features_by_id[feature_id] = feature

        states_by_feature: dict[int, Mapping[str, Any]] = {}
        for raw_state in feature_states:
            state = self._mapping(raw_state)
            feature_id = self._integer(state.get("feature"))
            state_environment = state.get("environment")
            if state_environment is not None and self._integer(state_environment) != environment.id:
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned a feature state from another environment."
                )
            states_by_feature[feature_id] = state

        normalized: list[NormalizedFlag] = []
        seen_ids: set[int] = set()
        for raw_flag in evaluated_flags:
            flag = self._mapping(raw_flag)
            evaluated_feature = self._mapping(flag.get("feature"))
            feature_id = self._integer(evaluated_feature.get("id"))
            feature_type = evaluated_feature.get("type")
            if feature_type != "STANDARD":
                continue
            if feature_id in seen_ids:
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned duplicate evaluated flags."
                )

            discovered = features_by_id.get(feature_id)
            state = states_by_feature.get(feature_id)
            if discovered is None or state is None:
                raise FlagsmithInvalidResponseError(
                    "Evaluated flags do not match discovered Sandbox features."
                )

            discovered_name = discovered.get("name")
            evaluated_name = evaluated_feature.get("name")
            enabled = flag.get("enabled")
            state_enabled = state.get("enabled")
            if (
                not isinstance(evaluated_name, str)
                or evaluated_name != discovered_name
                or not isinstance(enabled, bool)
                or not isinstance(state_enabled, bool)
                or enabled != state_enabled
            ):
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned inconsistent evaluated flag data."
                )

            feature_uuid = discovered.get("uuid")
            if feature_uuid is not None and not isinstance(feature_uuid, str):
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned an invalid feature identifier."
                )
            normalized.append(
                NormalizedFlag(
                    feature_id=feature_id,
                    feature_uuid=feature_uuid,
                    feature_state_id=self._integer(state.get("id")),
                    name=evaluated_name,
                    enabled=enabled,
                )
            )
            seen_ids.add(feature_id)

        normalized.sort(key=lambda item: item.name)
        return [flag.to_dict() for flag in normalized]

    async def capture_boolean_snapshot(
        self, feature_names: tuple[str, ...]
    ) -> SandboxSnapshot:
        """Resolve and capture unique environment-level Boolean feature states."""
        if not feature_names or len(set(feature_names)) != len(feature_names):
            raise FeatureStateResolutionError(
                "Selected feature names must be non-empty and unique."
            )
        if any(not isinstance(name, str) or not name for name in feature_names):
            raise FeatureStateResolutionError(
                "Selected feature names must be non-empty strings."
            )

        environment = await self.verify_environment()
        features = await self._list_project_features()
        states = await self._list_environment_feature_states()

        features_by_name: dict[str, Mapping[str, Any]] = {}
        duplicate_names: set[str] = set()
        for raw_feature in features:
            feature = self._mapping(raw_feature)
            name = feature.get("name")
            if not isinstance(name, str) or not name:
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned invalid feature data."
                )
            if name in features_by_name:
                duplicate_names.add(name)
            features_by_name[name] = feature

        snapshots: list[FlagStateSnapshot] = []
        for name in feature_names:
            if name in duplicate_names:
                raise FeatureStateResolutionError(
                    f"Feature '{name}' has an ambiguous project mapping."
                )
            feature = features_by_name.get(name)
            if feature is None:
                raise UnknownFeatureError(f"Unknown feature '{name}'.")
            if feature.get("type") != "STANDARD" or feature.get("is_archived") is True:
                raise UnsupportedFeatureError(
                    f"Feature '{name}' is not a mutable standard Boolean feature."
                )

            feature_id = self._integer(feature.get("id"))
            feature_project = feature.get("project")
            if feature_project is not None and self._integer(feature_project) != environment.project_id:
                raise EnvironmentVerificationError(
                    "A selected feature does not belong to the verified project."
                )

            matching_states: list[Mapping[str, Any]] = []
            wrong_environment = False
            for raw_state in states:
                state = self._mapping(raw_state)
                if state.get("feature") != feature_id:
                    continue
                if state.get("environment") != environment.id:
                    wrong_environment = True
                    continue
                if state.get("identity") is not None or state.get("feature_segment") is not None:
                    continue
                matching_states.append(state)

            if wrong_environment and not matching_states:
                raise EnvironmentVerificationError(
                    "A selected feature state does not belong to the verified Sandbox."
                )
            if len(matching_states) != 1:
                raise FeatureStateResolutionError(
                    f"Feature '{name}' does not have one unique Sandbox environment state."
                )

            state = matching_states[0]
            enabled = state.get("enabled")
            if not isinstance(enabled, bool):
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned an invalid Boolean feature state."
                )
            feature_uuid = feature.get("uuid")
            if feature_uuid is not None and not isinstance(feature_uuid, str):
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned an invalid feature identifier."
                )
            snapshots.append(
                FlagStateSnapshot(
                    feature_id=feature_id,
                    feature_uuid=feature_uuid,
                    feature_state_id=self._integer(state.get("id")),
                    name=name,
                    enabled=enabled,
                )
            )

        snapshot = SandboxSnapshot(environment, tuple(snapshots))
        await self.verify_boolean_configuration(
            {flag.name: flag.enabled for flag in snapshot.flags},
            expected_environment=environment,
        )
        return snapshot

    async def set_snapshot_flag_enabled(
        self,
        environment: VerifiedEnvironment,
        flag: FlagStateSnapshot,
        enabled: bool,
    ) -> bool:
        """Update one verified environment state, returning whether a write occurred."""
        if not isinstance(enabled, bool):
            raise TypeError("The requested enabled state must be Boolean.")
        current_environment = await self.verify_environment()
        if current_environment != environment:
            raise EnvironmentVerificationError(
                "The verified Sandbox identity changed before mutation."
            )

        encoded_key = quote(self.settings.environment_key, safe="")
        path = (
            f"environments/{encoded_key}/featurestates/"
            f"{flag.feature_state_id}/"
        )
        current = self._mapping(
            await self._get_json(path, headers=self._management_headers)
        )
        if (
            self._integer(current.get("id")) != flag.feature_state_id
            or self._integer(current.get("feature")) != flag.feature_id
            or self._integer(current.get("environment")) != environment.id
            or current.get("identity") is not None
            or current.get("feature_segment") is not None
        ):
            raise EnvironmentVerificationError(
                "The target feature state is not owned by the verified Sandbox."
            )
        current_enabled = current.get("enabled")
        if not isinstance(current_enabled, bool):
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned an invalid Boolean feature state."
            )
        if current_enabled is enabled:
            return False

        updated = self._mapping(
            await self._request_json(
                "PATCH",
                path,
                headers=self._management_headers,
                json_body={"enabled": enabled},
                permission_sensitive=True,
            )
        )
        if (
            self._integer(updated.get("feature")) != flag.feature_id
            or updated.get("enabled") is not enabled
        ):
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned an invalid feature-state update response."
            )
        return True

    async def verify_boolean_configuration(
        self,
        expected: Mapping[str, bool],
        *,
        expected_environment: VerifiedEnvironment,
    ) -> None:
        """Verify selected states using a fresh evaluated Flags API response."""
        environment = await self.verify_environment()
        if environment != expected_environment:
            raise EnvironmentVerificationError(
                "The verified Sandbox identity changed during evaluation."
            )
        evaluated = await self._get_evaluated_flags()
        evaluated_by_name: dict[str, bool] = {}
        for raw_flag in evaluated:
            flag = self._mapping(raw_flag)
            feature = self._mapping(flag.get("feature"))
            if feature.get("type") != "STANDARD":
                continue
            name = feature.get("name")
            enabled = flag.get("enabled")
            if not isinstance(name, str) or not isinstance(enabled, bool):
                raise EvaluationVerificationError(
                    "Flagsmith returned invalid evaluated Boolean flag data."
                )
            if name in evaluated_by_name:
                raise EvaluationVerificationError(
                    f"Evaluated feature '{name}' is ambiguous."
                )
            evaluated_by_name[name] = enabled

        mismatches = [
            name
            for name, enabled in expected.items()
            if evaluated_by_name.get(name) is not enabled
        ]
        if mismatches:
            raise EvaluationVerificationError(
                "Evaluated configuration mismatch for: " + ", ".join(sorted(mismatches))
            )

    async def _list_project_features(self) -> list[Any]:
        project_id = self.settings.project_id
        return await self._get_paginated(
            f"projects/{project_id}/features/",
            headers=self._management_headers,
            params={"page_size": 100},
        )

    async def _list_environment_feature_states(self) -> list[Any]:
        encoded_key = quote(self.settings.environment_key, safe="")
        return await self._get_paginated(
            f"environments/{encoded_key}/featurestates/",
            headers=self._management_headers,
        )

    async def _get_evaluated_flags(self) -> list[Any]:
        payload = await self._get_json("flags/", headers=self._environment_headers)
        if not isinstance(payload, list):
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned invalid evaluated flag data."
            )
        return payload

    async def _get_paginated(
        self,
        path: str,
        *,
        headers: Mapping[str, str],
        params: Mapping[str, str | int] | None = None,
    ) -> list[Any]:
        results: list[Any] = []
        page = 1
        while page <= self._MAX_PAGES:
            page_params = dict(params or {})
            page_params["page"] = page
            payload = self._mapping(
                await self._get_json(path, headers=headers, params=page_params)
            )
            page_results = payload.get("results")
            next_page = payload.get("next")
            if not isinstance(page_results, list) or (
                next_page is not None and not isinstance(next_page, str)
            ):
                raise FlagsmithInvalidResponseError(
                    "Flagsmith returned invalid pagination data."
                )
            results.extend(page_results)
            if next_page is None:
                return results
            page += 1

        raise FlagsmithInvalidResponseError(
            "Flagsmith pagination exceeded the safe page limit."
        )

    async def _get_json(
        self,
        path: str,
        *,
        headers: Mapping[str, str],
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        return await self._request_json(
            "GET", path, headers=headers, params=params
        )

    async def _request_json(
        self,
        method: str,
        path: str,
        *,
        headers: Mapping[str, str],
        params: Mapping[str, str | int] | None = None,
        json_body: Mapping[str, Any] | None = None,
        permission_sensitive: bool = False,
    ) -> Any:
        try:
            response = await self._http.request(
                method,
                path,
                headers=headers,
                params=params,
                json=json_body,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise FlagsmithUnavailableError(
                "The Flagsmith service is unavailable."
            ) from exc
        except httpx.RequestError as exc:
            raise FlagsmithUnavailableError(
                "The Flagsmith request could not be completed."
            ) from exc

        if response.status_code == 403 and permission_sensitive:
            raise FlagsmithPermissionError(
                "Flagsmith denied UPDATE_FEATURE_STATE permission."
            )
        if response.status_code in {401, 403}:
            raise FlagsmithAuthenticationError(
                "Flagsmith rejected the configured credentials."
            )
        if not response.is_success:
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned an unsuccessful response."
            )
        try:
            return response.json()
        except ValueError as exc:
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned a non-JSON response."
            ) from exc

    @staticmethod
    def _mapping(value: Any) -> Mapping[str, Any]:
        if not isinstance(value, Mapping):
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned an invalid response shape."
            )
        return value

    @staticmethod
    def _integer(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise FlagsmithInvalidResponseError(
                "Flagsmith returned an invalid numeric identifier."
            )
        return value


async def flagsmith_client_dependency() -> AsyncIterator[FlagsmithClient]:
    """Provide a configured client and reliably close its HTTP connection pool."""
    settings = FlagsmithSettings.from_env()
    async with FlagsmithClient(settings) as client:
        yield client
