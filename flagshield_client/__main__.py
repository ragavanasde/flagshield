"""Command-line entry point for reusable FlagShield release checks."""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.app.config import FlagsmithSettings
from flagshield_client.client import FlagShieldApi, ReleaseSafetyClient, run_safely
from flagshield_client.flagsmith_cli import OfficialFlagsmithCli


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m flagshield_client",
        description="Human-approved release safety checks using FlagShield and the official Flagsmith CLI.",
    )
    parser.add_argument(
        "command",
        choices=("plan", "run", "measure"),
        help="plan only, run with an interactive approval, or measure CLI output bytes",
    )
    parser.add_argument("--profile", default="checkout")
    parser.add_argument("--flag", action="append", default=[])
    parser.add_argument("--require-off", action="append", default=[])
    parser.add_argument("--backend-url", default="http://127.0.0.1:8080")
    parser.add_argument("--flagsmith-cli", type=Path)
    parser.add_argument("--poll-timeout", type=float, default=180.0)
    parser.add_argument("--poll-interval", type=float, default=1.0)
    parser.add_argument("--export", type=Path, default=Path("artifacts/flagshield-report.json"))
    return parser


def main() -> int:
    args = _parser().parse_args()
    settings = FlagsmithSettings.from_env()
    cli = OfficialFlagsmithCli(settings, args.flagsmith_cli)
    if args.command == "measure":
        measurement = cli.measure_flag_list_output()
        print(f"Unfiltered output: {measurement.unfiltered_bytes} bytes")
        print(f"Filtered output: {measurement.filtered_bytes} bytes")
        print(f"Output-byte reduction: {measurement.reduction_percent}%")
        print("Token telemetry: unavailable; no measured token-savings claim is made.")
        return 0

    api = FlagShieldApi(args.backend_url)
    client = ReleaseSafetyClient(
        api,
        cli,
        poll_timeout_seconds=args.poll_timeout,
        poll_interval_seconds=args.poll_interval,
    )
    flags = tuple(args.flag)
    require_off = tuple(args.require_off)
    try:
        if args.command == "plan":
            def plan_only() -> int:
                plan = client.plan(args.profile, flags, require_off)
                client.show_plan(plan, require_off)
                print("PLAN ONLY: execution requires a fresh interactive approval; no run was submitted.")
                return 3

            return run_safely(plan_only)
        return run_safely(
            lambda: client.run_interactive(
                args.profile,
                flags,
                require_off,
                args.export,
            )
        )
    finally:
        api.close()


if __name__ == "__main__":
    raise SystemExit(main())
