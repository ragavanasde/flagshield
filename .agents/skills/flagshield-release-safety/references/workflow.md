# Release Safety Workflow Reference

## Commands

Use repeatable `--flag` options; do not hardcode project IDs, environment IDs, profiles, or flag names in the skill.

Read-only plan:

```powershell
.venv\Scripts\python.exe -m flagshield_client plan --profile <profile> --flag <flag-a> --flag <flag-b>
```

Add `--require-off <flag>` when an unselected flag must remain disabled. A successful plan intentionally exits 3 because no release decision exists without approval and execution.

Approved interactive run:

```powershell
.venv\Scripts\python.exe -m flagshield_client run --profile <profile> --flag <flag-a> --flag <flag-b> --export artifacts\flagshield-report.json
```

The human must personally type `APPROVE` at the prompt. Any other input cancels without submitting execution.

Measure compact official-CLI output:

```powershell
.venv\Scripts\python.exe -m flagshield_client measure
```

This reports unfiltered and filtered byte counts and byte reduction. Do not describe byte reduction as measured token savings. If reliable token telemetry is unavailable, say so.

## What the Client Verifies

Before planning, the client uses the official CLI to authenticate to the configured self-hosted Flagsmith instance, identify the configured project, find exactly one matching Sandbox, list flag types and management states, and independently evaluate current SDK states. It cross-checks those results with FlagShield's read-only API.

After execution, it repeats official-CLI discovery and compares the complete pre/post flag-state map. It also checks backend restoration evidence and any required-OFF conditions before choosing an exit code.

## Result Handling

- `0`: PASS and both restoration checks succeeded.
- `1`: BLOCK and both restoration checks succeeded. Summarize the observed regression and suspected interaction.
- `2`: INCONCLUSIVE, operational failure, polling timeout, invalid evidence, or restoration mismatch. Do not recommend release.
- `3`: plan-only, cancelled, or human approval unavailable. No release recommendation.

The exported JSON report is authoritative for counts, duration, assertions, observed interaction evidence, approved scope, acknowledgement time, and backend restoration. Never invent a user identity or savings estimate.

## Error Handling

Keep errors sanitized. Never paste command environments, authorization headers, environment keys, Admin API keys, or raw unfiltered environment documents. If the official CLI, backend, demo, or Flagsmith is unavailable, stop safely. If a challenge expires or is consumed, create a fresh plan and ask again.
