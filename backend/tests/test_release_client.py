"""Focused tests for the reusable release-safety command-line client."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app.config import FlagsmithSettings
from flagshield_client.client import (
    ExecutionPlan,
    ReleaseSafetyClient,
    ReleaseSafetyError,
    run_safely,
)
from flagshield_client.flagsmith_cli import (
    CliDiscovery,
    CliFlag,
    OfficialCliError,
    OfficialFlagsmithCli,
    _json_objects,
)


def discovery(
    *,
    environment: str = "Sandbox",
    project_id: int = 1,
    checkout_type: str = "standard",
    states: dict[str, bool] | None = None,
) -> CliDiscovery:
    values = states or {
        "checkout_v2": False,
        "smart_discount": False,
        "express_delivery": False,
    }
    return CliDiscovery(
        cli_version="v2.0.0",
        project_id=project_id,
        project_name="FlagShield",
        environment_id=3,
        environment_name=environment,
        flags={
            name: CliFlag(
                name,
                enabled,
                checkout_type if name == "checkout_v2" else "standard",
            )
            for name, enabled in values.items()
        },
    )


class FakeCli:
    def __init__(self, *discoveries: CliDiscovery) -> None:
        self.discoveries = list(discoveries or (discovery(),))

    def discover(self) -> CliDiscovery:
        if len(self.discoveries) > 1:
            return self.discoveries.pop(0)
        return self.discoveries[0]


class AmbiguousEnvironmentCli(OfficialFlagsmithCli):
    def __init__(self) -> None:
        self.settings = FlagsmithSettings(
            "http://localhost:8000/api/v1",
            1,
            "Sandbox",
            "environment-secret",
            "management-secret",
        )

    def _run(self, *arguments: str) -> bytes:
        if arguments == ("--version",):
            return b"flagsmith version v2.0.0\n"
        if arguments[:2] == ("project", "list"):
            return b'{"id":1,"name":"FlagShield"}\n'
        if arguments[:2] == ("environment", "list"):
            return (
                b'{"id":3,"name":"Sandbox","project":1}\n'
                b'{"id":4,"name":"Sandbox","project":1}\n'
            )
        raise AssertionError(f"unexpected command: {arguments}")


class FakeApi:
    def __init__(self, decision: str = "PASS") -> None:
        self.decision = decision
        self.start_count = 0
        self.run_status = "passed" if decision == "PASS" else "completed_with_failures"
        self.exported: Path | None = None

    def status(self):
        return {
            "connected": True,
            "environment_id": 3,
            "environment": "Sandbox",
            "project_id": 1,
        }

    def flags(self):
        return {
            "project_id": 1,
            "environment": "Sandbox",
            "flags": [
                {"name": "checkout_v2", "enabled": False},
                {"name": "smart_discount", "enabled": False},
                {"name": "express_delivery", "enabled": False},
            ],
        }

    def approval_plan(self, profile, flags):
        return {
            "challenge_id": "a" * 32,
            "expires_at": "2026-01-01T00:05:00+00:00",
            "scope": {
                "profile": profile,
                "selected_flags": list(flags),
                "planned_configuration_count": 2 ** len(flags),
                "target": {
                    "environment_id": 3,
                    "environment_name": "Sandbox",
                    "project_id": 1,
                },
            },
        }

    def start(self, _plan):
        self.start_count += 1
        return {"run_id": "run-1"}

    def run(self, _run_id):
        return {"status": self.run_status}

    def report(self, _run_id):
        failed = 0 if self.decision == "PASS" else 2
        return {
            "release_recommendation": {"decision": self.decision},
            "counts": {"planned": 4, "executed": 4, "passed": 4 - failed, "failed": failed},
            "execution_duration_ms": 123.4,
            "restoration": {"verified": True, "failed_flags": []},
        }

    def export(self, _run_id, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text('{"report":true}', encoding="utf-8")
        self.exported = destination


def make_client(api=None, cli=None, output=None, **kwargs):
    return ReleaseSafetyClient(
        api or FakeApi(),
        cli or FakeCli(),
        output=(output or (lambda _message: None)),
        poll_interval_seconds=0,
        **kwargs,
    )


def test_cli_availability_failure_is_sanitized(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FLAGSMITH_CLI_PATH", raising=False)
    monkeypatch.setattr("shutil.which", lambda _name: None)
    with pytest.raises(OfficialCliError, match="was not found"):
        OfficialFlagsmithCli(
            FlagsmithSettings(
                "http://localhost:8000/api/v1",
                1,
                "Sandbox",
                "environment-secret",
                "management-secret",
            )
        )


def test_cli_json_parsing_supports_compact_json_lines() -> None:
    parsed = _json_objects(b'{"feature":"a","enabled":false}\n{"feature":"b","enabled":true}\n')
    assert parsed == [
        {"feature": "a", "enabled": False},
        {"feature": "b", "enabled": True},
    ]
    with pytest.raises(OfficialCliError, match="invalid JSON"):
        _json_objects(b"not-json")


def test_ambiguous_sandbox_is_rejected_by_official_cli_discovery() -> None:
    with pytest.raises(OfficialCliError, match="not uniquely confirmed"):
        AmbiguousEnvironmentCli().discover()


def test_cli_process_error_does_not_expose_stderr_secret(tmp_path, monkeypatch) -> None:
    executable = tmp_path / "flagsmith.exe"
    executable.touch()
    cli = OfficialFlagsmithCli(
        FlagsmithSettings(
            "http://localhost:8000/api/v1",
            1,
            "Sandbox",
            "environment-secret",
            "management-secret",
        ),
        executable,
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1,
            stdout=b"",
            stderr=b"management-secret",
        ),
    )
    with pytest.raises(OfficialCliError) as error:
        cli.version()
    assert "management-secret" not in str(error.value)


@pytest.mark.parametrize(
    "bad_discovery, message",
    [
        (discovery(environment="Development"), "same Sandbox"),
        (discovery(project_id=99), "same Sandbox"),
        (discovery(checkout_type="multivariate"), "not a supported Boolean"),
    ],
)
def test_invalid_target_project_and_feature_type_are_rejected(
    bad_discovery, message
) -> None:
    client = make_client(cli=FakeCli(bad_discovery))
    with pytest.raises(ReleaseSafetyError, match=message):
        client.plan("checkout", ("checkout_v2",))


def test_changed_approval_scope_is_rejected() -> None:
    api = FakeApi()
    original = api.approval_plan

    def changed(profile, flags):
        plan = original(profile, flags)
        plan["scope"]["selected_flags"] = ["smart_discount"]
        return plan

    api.approval_plan = changed  # type: ignore[method-assign]
    with pytest.raises(ReleaseSafetyError, match="changed"):
        make_client(api=api).plan("checkout", ("checkout_v2",))


def test_cancelled_approval_has_exit_code_three_and_submits_nothing(tmp_path) -> None:
    api = FakeApi()
    result = make_client(api=api).run_interactive(
        "checkout",
        ("checkout_v2",),
        (),
        tmp_path / "report.json",
        approval_input=lambda _prompt: "CANCEL",
    )
    assert result == 3
    assert api.start_count == 0


@pytest.mark.parametrize("decision, expected", [("PASS", 0), ("BLOCK", 1)])
def test_terminal_result_exit_codes_and_report_export(
    tmp_path, decision, expected
) -> None:
    api = FakeApi(decision)
    report_path = tmp_path / "report.json"
    result = make_client(api=api).run_interactive(
        "checkout",
        ("smart_discount", "express_delivery"),
        ("checkout_v2",),
        report_path,
        approval_input=lambda _prompt: "APPROVE",
    )
    assert result == expected
    assert json.loads(report_path.read_text(encoding="utf-8")) == {"report": True}


def test_independent_restoration_mismatch_is_inconclusive(tmp_path) -> None:
    before = discovery()
    after = discovery(states={**before.states, "smart_discount": True})
    result = make_client(cli=FakeCli(before, after)).run_interactive(
        "checkout",
        ("smart_discount",),
        (),
        tmp_path / "report.json",
        approval_input=lambda _prompt: "APPROVE",
    )
    assert result == 2


def test_polling_timeout_is_inconclusive_and_compact(tmp_path) -> None:
    api = FakeApi()
    api.run_status = "running"
    messages: list[str] = []
    client = make_client(
        api=api,
        output=messages.append,
        poll_timeout_seconds=0.001,
    )
    result = run_safely(
        lambda: client.run_interactive(
            "checkout",
            ("checkout_v2",),
            (),
            tmp_path / "report.json",
            approval_input=lambda _prompt: "APPROVE",
        ),
        messages.append,
    )
    assert result == 2
    assert any(message.startswith("INCONCLUSIVE:") for message in messages)
    assert len(messages) <= 10
