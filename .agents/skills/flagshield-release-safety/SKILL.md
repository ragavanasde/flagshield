---
name: flagshield-release-safety
description: Plan and run human-approved feature-flag release safety checks through FlagShield with essential read-only discovery and restoration verification from the official Flagsmith CLI. Use when a developer asks whether selected flags are safe to release, requests combination regression testing, or needs PASS/BLOCK evidence for a verified Sandbox.
---

# FlagShield Release Safety

Use FlagShield's existing deterministic engine for mutations and tests. Use the official Flagsmith CLI independently before and after execution. Never implement a second engine or mutate flags directly with the CLI.

## Prerequisites

- Work from the FlagShield repository containing `flagshield_client`.
- Confirm the configured FlagShield backend, application under test, and self-hosted Flagsmith are healthy.
- Require an official `flagsmith` CLI or set `FLAGSMITH_CLI_PATH` to its executable.
- Use existing local configuration. Never print credentials, modify `.env`, or create tracked credential files.

## Workflow

1. Extract the requested flags and supported test profile. Ask only if either is genuinely ambiguous.
2. Run the read-only plan command from [the workflow reference](references/workflow.md). It must verify the project, exact `Sandbox`, flag types and states through the official CLI and cross-check FlagShield.
3. Present the compact plan: project, Sandbox ID, profile, flags, configuration count, temporary operations, required OFF conditions, restoration obligations, and approval expiry.
4. Stop and obtain explicit human approval for that exact plan. Never infer approval. Never type, pipe, script, or fabricate `APPROVE` on the human's behalf.
5. After approval, launch the interactive run command in a terminal controlled by the human. The human must personally answer its approval prompt. If that is impossible, report cancellation and do not submit a run.
6. Wait within the client's bounded polling window. Treat every client, CLI, API, timeout, or restoration error as inconclusive.
7. Read the compact terminal result and exported JSON report. Interpret regression and interaction evidence without claiming causation.
8. Require both backend restoration verification and an official-CLI post-run state match before reporting PASS or BLOCK.

## Safety Restrictions

- Target only an environment named exactly `Sandbox` in the configured project.
- Never target, toggle, or experiment against Production or Development.
- Never use CLI mutation commands or an unattended approval bypass.
- A scope acknowledgement is execution evidence, not authentication or proof of identity.
- Approval is short-lived, one-use, and bound to the exact profile, ordered flags, combination count, project, and Sandbox.
- Changed scope or target requires a fresh plan and a fresh human decision.
- A failed client or agent workflow never becomes a successful release result.

## Expected Output

Return the tested scope, configurations executed, measured duration, PASS/BLOCK/INCONCLUSIVE decision, failed interactions when observed, report path, and separate backend/CLI restoration evidence. Use exit code 0 only for PASS with verified restoration, 1 for BLOCK with verified restoration, 2 for inconclusive/error/mismatch, and 3 for cancellation or unavailable approval.
