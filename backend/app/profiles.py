"""Typed, server-owned application test profiles for the generic M5 engine."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol
from urllib.parse import urlsplit


class ProfileValidationError(ValueError):
    """Raised when a server-owned test profile is unsafe or malformed."""


class AssertionEvaluationError(RuntimeError):
    """Raised when an assertion cannot read or calculate its value."""


@dataclass(frozen=True, slots=True)
class AssertionContext:
    request_body: Mapping[str, Any]
    configuration: Mapping[str, bool]
    evaluated_states: Mapping[str, bool]


class ExpectedValue(Protocol):
    label: str

    def resolve(self, context: AssertionContext) -> Any: ...


@dataclass(frozen=True, slots=True)
class LiteralExpected:
    value: Any
    label: str = "literal"

    def resolve(self, _context: AssertionContext) -> Any:
        return self.value


@dataclass(frozen=True, slots=True)
class ComputedExpected:
    """Trusted server-side calculation; never constructed from request input."""

    label: str
    resolver: Callable[[AssertionContext], Any]

    def resolve(self, context: AssertionContext) -> Any:
        return self.resolver(context)


@dataclass(frozen=True, slots=True)
class JsonFieldAssertion:
    field: str
    operator: Literal["equals", "not_equals"]
    expected: ExpectedValue

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*", self.field):
            raise ProfileValidationError("Assertion fields must be safe dotted JSON keys.")
        if self.operator not in {"equals", "not_equals"}:
            raise ProfileValidationError("Unsupported assertion operator.")


@dataclass(frozen=True, slots=True)
class TrustedTarget:
    name: str
    base_url: str

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ProfileValidationError("Trusted application target is invalid.")
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))


@dataclass(frozen=True, slots=True)
class TestProfile:
    name: str
    target: TrustedTarget
    path: str
    method: Literal["GET", "POST"]
    json_body: Mapping[str, Any]
    expected_status: int
    assertions: tuple[JsonFieldAssertion, ...]
    required_evaluated_flags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        parsed = urlsplit(self.path)
        segments = parsed.path.split("/")
        if (
            not self.name
            or not self.path.startswith("/")
            or self.path.startswith("//")
            or "\\" in self.path
            or parsed.scheme
            or parsed.netloc
            or parsed.query
            or parsed.fragment
            or any(segment in {".", ".."} for segment in segments)
        ):
            raise ProfileValidationError("Test profile path must be a safe relative path.")
        if self.method not in {"GET", "POST"}:
            raise ProfileValidationError("Only GET and POST test requests are supported.")
        if not isinstance(self.json_body, Mapping):
            raise ProfileValidationError("Test profile JSON body must be an object.")
        if not 100 <= self.expected_status <= 599:
            raise ProfileValidationError("Expected HTTP status is invalid.")
        if not self.assertions:
            raise ProfileValidationError("At least one JSON assertion is required.")
        if any(not name for name in self.required_evaluated_flags) or len(
            set(self.required_evaluated_flags)
        ) != len(self.required_evaluated_flags):
            raise ProfileValidationError("Required evaluated flags must be unique names.")


def read_json_field(payload: Any, field: str) -> Any:
    current = payload
    for key in field.split("."):
        if not isinstance(current, Mapping) or key not in current:
            raise AssertionEvaluationError(f"JSON field '{field}' is missing.")
        current = current[key]
    return current
