"""Read-only adapter for the official Flagsmith CLI."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from backend.app.config import FlagsmithSettings


class OfficialCliError(RuntimeError):
    """A sanitized official CLI discovery failure."""


@dataclass(frozen=True, slots=True)
class CliFlag:
    name: str
    enabled: bool
    feature_type: str


@dataclass(frozen=True, slots=True)
class CliDiscovery:
    cli_version: str
    project_id: int
    project_name: str
    environment_id: int
    environment_name: str
    flags: dict[str, CliFlag]

    @property
    def states(self) -> dict[str, bool]:
        return {name: flag.enabled for name, flag in self.flags.items()}


@dataclass(frozen=True, slots=True)
class OutputMeasurement:
    unfiltered_bytes: int
    filtered_bytes: int
    reduction_percent: float


def _json_objects(output: bytes) -> list[dict[str, Any]]:
    text = output.decode("utf-8")
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        objects: list[dict[str, Any]] = []
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise OfficialCliError(
                    "Official Flagsmith CLI returned invalid JSON."
                ) from exc
            if not isinstance(item, dict):
                raise OfficialCliError(
                    "Official Flagsmith CLI returned an unexpected JSON shape."
                )
            objects.append(item)
        return objects
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return value
    if isinstance(value, dict):
        return [value]
    raise OfficialCliError(
        "Official Flagsmith CLI returned an unexpected JSON shape."
    )


class OfficialFlagsmithCli:
    """Perform essential authenticated reads without CLI mutations."""

    def __init__(
        self,
        settings: FlagsmithSettings,
        executable: str | Path | None = None,
        *,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.settings = settings
        self.executable = self._resolve_executable(executable)
        self.timeout_seconds = timeout_seconds
        self._env = self._build_environment(settings)

    @staticmethod
    def _resolve_executable(executable: str | Path | None) -> str:
        candidates = [
            str(executable) if executable else None,
            os.environ.get("FLAGSMITH_CLI_PATH"),
            shutil.which("flagsmith"),
            shutil.which("flagsmith.exe"),
            str(Path("tmp/flagsmith-cli/flagsmith.exe")),
        ]
        for candidate in candidates:
            if candidate and Path(candidate).is_file():
                return str(Path(candidate).resolve())
        raise OfficialCliError(
            "Official Flagsmith CLI was not found; install it or set FLAGSMITH_CLI_PATH."
        )

    @staticmethod
    def _build_environment(settings: FlagsmithSettings) -> dict[str, str]:
        env = dict(os.environ)
        parsed = urlsplit(settings.base_url)
        host = parsed.netloc.replace("-", "--").replace(".", "_").replace(":", "_")
        api_root = settings.base_url.removesuffix("api/v1/").rstrip("/")
        env.pop("FLAGSMITH_API_KEY", None)
        env[f"FLAGSMITH_API_KEY_{host}"] = settings.management_api_key
        env.update(
            {
                "FLAGSMITH_API_URL": api_root,
                "FLAGSMITH_SDK_API_URL": api_root,
                "FLAGSMITH_PROJECT": str(settings.project_id),
                "FLAGSMITH_ENVIRONMENT": settings.environment_key,
                "FLAGSMITH_ENVIRONMENT_KEY": settings.environment_key,
                "FLAGSMITH_NO_INPUT": "1",
            }
        )
        return env

    def _run(self, *arguments: str) -> bytes:
        try:
            result = subprocess.run(
                [self.executable, *arguments],
                env=self._env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=self.timeout_seconds,
                check=False,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OfficialCliError(
                "Official Flagsmith CLI could not complete a read-only operation."
            ) from exc
        if result.returncode != 0:
            command = " ".join(arguments[:2])
            raise OfficialCliError(
                f"Official Flagsmith CLI read failed safely: {command}."
            )
        return result.stdout

    def version(self) -> str:
        output = self._run("--version").decode("utf-8").strip()
        if "flagsmith version v" not in output.lower():
            raise OfficialCliError("Unexpected Flagsmith CLI version output.")
        return output.rsplit(" ", 1)[-1]

    def discover(self) -> CliDiscovery:
        version = self.version()
        projects = _json_objects(
            self._run("project", "list", "--jq", ".[] | {id,name}")
        )
        project_matches = [
            item for item in projects if item.get("id") == self.settings.project_id
        ]
        if len(project_matches) != 1:
            raise OfficialCliError(
                "Configured project identity was not uniquely confirmed by the official CLI."
            )

        environments = _json_objects(
            self._run(
                "environment",
                "list",
                "--jq",
                ".[] | {id,name,project}",
            )
        )
        sandbox_matches = [
            item
            for item in environments
            if item.get("name") == "Sandbox"
            and item.get("project") == self.settings.project_id
        ]
        if len(sandbox_matches) != 1:
            raise OfficialCliError(
                "Exact Sandbox identity was not uniquely confirmed by the official CLI."
            )
        sandbox = sandbox_matches[0]

        flag_items = _json_objects(
            self._run(
                "flag",
                "list",
                "--jq",
                ".[] | {feature,enabled,type}",
            )
        )
        evaluated = _json_objects(
            self._run(
                "evaluate",
                "--jq",
                ".flags | to_entries[] | {feature:.key,enabled:.value.enabled}",
            )
        )
        evaluated_states = {
            str(item.get("feature")): item.get("enabled") for item in evaluated
        }

        flags: dict[str, CliFlag] = {}
        for item in flag_items:
            name = item.get("feature")
            enabled = item.get("enabled")
            feature_type = item.get("type")
            if (
                not isinstance(name, str)
                or not isinstance(enabled, bool)
                or not isinstance(feature_type, str)
                or name in flags
            ):
                raise OfficialCliError(
                    "Official CLI flag discovery returned invalid or ambiguous data."
                )
            if evaluated_states.get(name) is not enabled:
                raise OfficialCliError(
                    "Official CLI management and evaluated flag states do not agree."
                )
            flags[name] = CliFlag(name, enabled, feature_type)

        project_name = project_matches[0].get("name")
        environment_id = sandbox.get("id")
        if not isinstance(project_name, str) or not isinstance(environment_id, int):
            raise OfficialCliError("Official CLI identity data was invalid.")
        return CliDiscovery(
            cli_version=version,
            project_id=self.settings.project_id,
            project_name=project_name,
            environment_id=environment_id,
            environment_name="Sandbox",
            flags=flags,
        )

    def measure_flag_list_output(self) -> OutputMeasurement:
        unfiltered = self._run("flag", "list", "--json")
        filtered = self._run(
            "flag",
            "list",
            "--jq",
            ".[] | {feature,enabled,type}",
        )
        unfiltered_size = len(unfiltered)
        filtered_size = len(filtered)
        reduction = (
            (unfiltered_size - filtered_size) / unfiltered_size * 100
            if unfiltered_size
            else 0.0
        )
        return OutputMeasurement(
            unfiltered_bytes=unfiltered_size,
            filtered_bytes=filtered_size,
            reduction_percent=round(reduction, 2),
        )
