# FlagShield
## Demo Video

[![Watch FlagShield Demo](https://img.youtube.com/vi/ibg59rIdHzc/0.jpg)](https://youtu.be/ibg59rIdHzc)

[Watch the complete demonstration on YouTube](https://youtu.be/ibg59rIdHzc)

**Test Before You Toggle.**

FlagShield is a local release-safety tool for finding application regressions caused by feature-flag combinations before those combinations reach Production. It was built for Toggle Wars 2026, Track 03: Build on Open Source Flagsmith, and strengthened for Track 02: AI Agents and Feature Flags.

An HTTP 200 can still hide a wrong checkout total or silently lost data. FlagShield tests flag interactions against independent business assertions, requires a human to approve the exact temporary Sandbox scope, and verifies restoration through both its backend and the official Flagsmith CLI.

FlagShield temporarily applies every Boolean combination of selected flags in a verified Flagsmith `Sandbox`, sends a trusted server-defined request to the application under test, evaluates independent assertions, restores the original flag states, and produces an evidence-based release recommendation.

> FlagShield is a local MVP. It is not an internet-facing control plane, does not deploy software, and never modifies Development or Production.

## Why this exists

Flags that behave correctly alone can fail when enabled together. A normal happy-path test or a list of current flag values does not prove that every planned combination is safe.

FlagShield closes that evidence gap by:

- discovering real Boolean features from Flagsmith;
- exhaustively testing 1-6 selected flags;
- checking the application's response against expectations implemented independently from the application;
- ranking observed single-flag and pairwise failure associations; and
- treating unverified restoration or incomplete evidence as inconclusive, never as a pass.

## Track 02 — approved feature-flag automation

FlagShield is a deterministic developer automation tool, not an LLM-powered agent. It uses genuine Flagsmith Management API and Flags API operations to discover Boolean features, plan exhaustive configurations, temporarily apply each selected Sandbox state, and verify the evaluated result.

Before any execution request is sent, the dashboard presents the verified Sandbox and project identifiers, selected flags, profile, planned combination count, temporary operations, independent assertions, restoration behavior, and Production/Development protections. The developer must check an explicit authorization box and choose **Approve and run**. The backend rejects missing, false, expired, replayed, or mismatched acknowledgements using a five-minute, one-use challenge bound to the exact scope, then checks the approved environment identity again immediately before mutation. The report and JSON export retain that scope and the server-recorded acknowledgement time without claiming a user identity.

The engine detects application regressions with independent assertions, gives a clear PASS/BLOCK/INCONCLUSIVE recommendation, and verifies restoration of the original Sandbox values. It reports the actual number of configurations executed and measured duration. This replaces manual combination enumeration, repeated flag toggles, state checks, application calls, assertion comparison, restoration checks, and evidence collation; it does not invent time or financial savings.

## Track 04 — Flagsmith Agent Skill

The repository includes the reusable `$flagshield-release-safety` Agent Skill under `.agents/skills/flagshield-release-safety`. It follows the Agent Skills format and current Codex repository discovery convention. The skill makes the official Flagsmith CLI an essential independent observer: it verifies project ownership, exact Sandbox identity, supported Boolean types, and evaluated pre-run states; FlagShield retains all guarded mutation and testing responsibility; then the CLI independently verifies restoration.

The workflow plans first, stops for a human decision, and has no unattended `--yes` path. A coding agent must never type or pipe `APPROVE`; the human must enter it in the interactive client. Changed or expired scope requires a fresh plan and approval.

## Why Flagsmith is essential

Flagsmith is the source of truth and the safety boundary for the workflow. FlagShield uses:

- the **Management API** to verify project/environment identity, discover features and environment-level feature states, take snapshots, and apply narrowly scoped temporary `enabled` updates;
- the **Flags API environment key** to read freshly evaluated flag values before application assertions run; and
- the demo application's independent Flags API evaluation to ensure the tested application observes the same real state.

The engine fails closed unless the configured key resolves to an environment named exactly `Sandbox` in the configured project.

## Implemented capabilities

- Real Flagsmith OSS Management API and Flags API integration
- Exact Sandbox/project verification before every mutation
- Explicit human approval bound to flags, profile, planned count, and verified target
- Short-lived, one-use approval challenges that reject stale and replayed requests
- Official Flagsmith CLI pre-run discovery and post-run restoration verification
- Reusable release-safety CLI and repository Agent Skill
- Dynamic standard Boolean feature discovery
- Exhaustive, deterministic testing for 1-6 selected flags
- Server-owned, typed application test profiles
- Independent literal or computed JSON assertions
- Sequential execution under a process-local exclusivity guard
- Restoration after success, application failure, partial mutation, timeout, exception, or cancellation
- Fresh evaluated-state verification before tests and after restoration
- PASS, BLOCK, INCONCLUSIVE, and PENDING recommendations
- Evidence-based single-flag and pairwise interaction ranking
- Live React dashboard with non-overlapping polling
- Session-based report history and downloadable JSON reports
- Sanitized API errors and loopback-only documented startup

## Verified demonstration

The final browser-driven run used the three required checkout flags against a real local Flagsmith Sandbox. Chrome first cancelled the approval dialog and verified that no run was created, then reopened the dialog and explicitly approved the exact scope.

| Measure | Observed result |
| --- | ---: |
| Planned/executed configurations | 8 / 8 |
| Passed | 6 |
| Application regressions | 2 |
| Infrastructure errors | 0 |
| Untested | 0 |
| Selected-configuration coverage | 100% |
| Execution duration | 75.707 seconds |
| Release recommendation | **BLOCK** |
| Top observed interaction | `checkout_v2=ON` and `smart_discount=ON` |
| Matching failures / passes | 2 / 0 |
| Restoration | independently verified |
| Approval evidence | exact scope plus server-recorded acknowledgement time |

Both regressions returned HTTP 200, demonstrating why transport success is not enough:

| Configuration detail | Expected | Actual |
| --- | ---: | ---: |
| Double discount, standard delivery | 900 minor units | 800 minor units |
| Double discount, express delivery | 1000 minor units | 900 minor units |

The double-discount behavior is an **intentional defect isolated to the demo**. It is not part of the generic engine.

## Architecture

```mermaid
flowchart LR
    User[Developer or judge] --> UI[React + Vite dashboard<br/>127.0.0.1:5173]
    UI -->|REST + polling| API[FastAPI backend<br/>127.0.0.1:8080]
    API --> Registry[In-memory run/report registry]
    API --> Engine[Combination engine]
    Engine -->|Verified reads and guarded PATCH| FSM[Flagsmith OSS<br/>127.0.0.1:8000]
    Engine -->|Fresh evaluated states| FSM
    Engine -->|Trusted profile request| Demo[Demo application<br/>checkout + data pipeline<br/>127.0.0.1:8082]
    Demo -->|Environment-key evaluation| FSM
    Engine -->|Assertions + restoration evidence| Registry
```

The backend, demo, and dashboard are separate local processes. Only the backend has the Management API key. The frontend never receives or calls Flagsmith with credentials.

See [docs/architecture.md](docs/architecture.md) for the execution sequence and trust boundaries.

## Technology stack

| Layer | Technology |
| --- | --- |
| Flag service | Flagsmith OSS 2.295.2 (verified local version) |
| Backend and engine | Python, FastAPI, HTTPX, Uvicorn, Pydantic |
| Demo application | Python, FastAPI, HTTPX |
| Tests | Pytest, Node.js test runner |
| Dashboard | React 19, TypeScript, Vite, Material UI |
| Reports | In-memory typed records and JSON export |

## Official Flagsmith CLI

M14 was verified with the official Windows x64 Flagsmith CLI `v2.0.0`. The release archive is 5,783,953 bytes and is installed by Flagsmith's documented PowerShell installer, which downloads the official checksum list and verifies SHA-256 before extracting.

```powershell
irm https://raw.githubusercontent.com/Flagsmith/flagsmith-cli/main/install.ps1 | iex
flagsmith --version
```

For self-hosted use, the release client derives the supported host-scoped Admin API environment variable and CLI URLs in its child process from the existing ignored `.env`. It never prints a credential, passes one as a command argument, writes `flagsmith.json`, or changes `.env`. You can point to a non-PATH installation without exposing a secret:

```powershell
$env:FLAGSMITH_CLI_PATH = 'C:\tools\flagsmith.exe'
```

The verified read-only command family is `project list`, `environment list/get`, `flag list`, and `evaluate`, using documented `--jq` filters. CLI mutation commands are deliberately not used.

## Release-safety client

Create a read-only plan (this intentionally exits 3 because no release decision exists yet):

```powershell
.venv\Scripts\python.exe -m flagshield_client plan --profile checkout --flag smart_discount --flag express_delivery --require-off checkout_v2
```

Run only in a human-controlled interactive terminal:

```powershell
.venv\Scripts\python.exe -m flagshield_client run --profile checkout --flag smart_discount --flag express_delivery --require-off checkout_v2 --export artifacts\flagshield-safe.json
```

The client discovers through the official CLI, cross-checks the FlagShield API, displays the exact plan, accepts only a personally entered `APPROVE`, submits the scoped challenge, polls within a deadline, exports JSON, and compares the complete pre/post CLI state map.

Use `plan` while reviewing a release candidate, then run the displayed scope in a developer-controlled terminal only after ordinary build and test gates pass. Normal CI must not invoke `run`: there is no unattended approval or `--yes` bypass. Treat exit 0 as evidence only for the tested scope, exit 1 as a release block, exit 2 as an operational or restoration problem requiring investigation, and exit 3 as no release decision. Preserve the JSON export with the release evidence when policy permits.

| Exit | Meaning |
| ---: | --- |
| `0` | PASS with backend and CLI restoration verified |
| `1` | BLOCK with backend and CLI restoration verified |
| `2` | INCONCLUSIVE, operational error, timeout, or restoration mismatch |
| `3` | Plan only, cancellation, or approval unavailable |

Any client or agent failure is non-success. Errors are sanitized and never include CLI credentials or authorization headers.

### Agent Skill installation and invocation

The repository already installs the skill at `.agents/skills/flagshield-release-safety`; no package download is required. Codex discovers repository skills from `.agents/skills` while working in this repository. Start a new Codex session after checkout if the skill does not appear, then invoke it explicitly:

```text
$flagshield-release-safety Check whether checkout_v2 and smart_discount are safe to release using the checkout profile.
```

The skill is portable: it contains no personal filesystem path, project identifier, environment identifier, or fixed demo flag selection.

### Compact-output measurement

Run `.venv\Scripts\python.exe -m flagshield_client measure`. Against the three-flag local Sandbox, the equivalent official `flag list` read produced 851 unfiltered bytes and 188 filtered bytes, a 77.91% output-byte reduction. The measurement counts UTF-8 bytes captured from the same CLI/version/target; it is not a measured token-savings claim.

An ephemeral Codex `0.144.5` plan-only demonstration loaded `$flagshield-release-safety`, ran official-CLI discovery, produced the exact four-configuration safe plan, stopped without approval, and reported 6,145 tokens for the complete agent session. A separate post-run skill invocation inspected the exported report, independently verified restoration with the official CLI, and reported 41,146 tokens. These are actual per-session telemetry values, not a filtered-versus-unfiltered comparison and not evidence of token savings; no token-savings estimate is claimed.

### Verified release-client scenarios

The approved safe scenario selected `smart_discount` and `express_delivery`, required `checkout_v2` to remain off, and executed all four planned configurations. All four passed (eight of eight assertions) in 36.444 seconds, the recommendation was **PASS**, backend restoration was verified, and the official CLI independently confirmed that the complete three-flag state map returned to all-off. The JSON artifact is `artifacts/flagshield-safe.json` when generated locally; `artifacts/` is intentionally ignored.

The final approved BLOCK scenario kept one Agent Skill workflow active while the developer launched the interactive client and personally entered `APPROVE`. Run `b63c120547ec4cefad1f4223159ea4ef` executed all eight configurations in 65.945 seconds: six passed, two failed application assertions, none errored, and the recommendation was **BLOCK**. Both failures occurred with `checkout_v2=ON` and `smart_discount=ON`; the payable totals were 800 instead of 900 with standard delivery and 900 instead of 1000 with express delivery. Backend restoration was verified, and the official CLI independently confirmed that `checkout_v2`, `smart_discount`, and `express_delivery` all returned to OFF in Project 1, Sandbox 3. The ignored local export is `artifacts/flagshield-unsafe.json` with SHA-256 `41343090703B35427CE223F4C15333D1876CC3882B1CA1C5D71ECD85D5A9E797`.

### Verified data-pipeline profile

M16 reused the same approval, combination engine, assertion, reporting, interaction analysis, and restoration paths for a deterministic synthetic data pipeline. Approved run `1e3d5293fc284a568ff30f6718a88a89` selected `incremental_load` and `schema_validation`: all four configurations passed in 30.635 seconds and produced a **PASS** recommendation. Approved run `e109fd74f65a4154b0c68db4b36c9fb1` selected all three data-pipeline flags: eight configurations executed in 81.994 seconds, six passed, two failed, none errored, and the recommendation was **BLOCK**.

Both failures required `incremental_load=ON` and `deduplication=ON`, independently of `schema_validation`. The defective implementation returned three records instead of four, omitted record `103`, and left `acct-1` as `pending` instead of the independently expected `active`; no duplicate records were reported. Backend restoration was verified after both runs, and the official CLI independently confirmed the selected Sandbox flags returned to OFF. The ignored local exports are `artifacts/flagshield-data-pipeline-safe.json` and `artifacts/flagshield-data-pipeline-unsafe.json`.

Across the four sanitized release-client scenarios, FlagShield executed 24 configurations, detected four intentional application regressions, recorded zero infrastructure errors, and independently verified restoration after every run. See [docs/example-reports.md](docs/example-reports.md) for minimal expected/actual evidence derived from those live exports; raw local artifacts remain ignored.

For a concise demo recording, capture one continuous terminal session: invoke the Agent Skill for read-only discovery and a plan; show that it stops for a human decision; run the displayed client command in a human-controlled terminal; personally type `APPROVE`; show the configuration count, measured duration, recommendation, export path, backend restoration result, and official-CLI pre/post comparison. Keep `.env`, command history containing credentials, and all credential-bearing process environments out of frame. A BLOCK demo should also show the two assertion failures and the ranked `checkout_v2=ON` plus `smart_discount=ON` interaction; it must finish by showing restoration, not by leaving the flags in a test configuration.

## Prerequisites

The supported line is intentionally narrow because it is the configuration exercised by the final verification:

| Requirement | Supported/tested version |
| --- | --- |
| Operating system | Windows 10/11 for `start-local.bat`; manual commands are portable |
| Python | CPython 3.12.x (tested with 3.12.0) |
| Node.js | 22.12 or newer within 22.x (tested with 22.23.1) |
| npm | 10.x (tested with 10.9.8) |
| Flagsmith OSS | 2.295.2 |

You also need an already-running local Flagsmith instance. FlagShield does not install Flagsmith, download Docker images, or create/delete its data.

## Installation

All commands below run from the repository root. Paths are relative; no personal filesystem path is required.

### 1. Create the Python environment

Windows Command Prompt:

```cmd
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements-lock.txt
```

`backend/requirements-lock.txt` is the exact tested Python dependency closure. `backend/requirements.txt` retains compatible ranges for deliberate dependency maintenance.

### 2. Install the frontend exactly from its lockfile

```cmd
cd frontend
npm ci
cd ..
```

Use `npm ci`, not `npm install`, for a clean reproducible installation. It uses `frontend/package-lock.json` and does not rewrite dependency versions.

### 3. Create local configuration

```cmd
copy .env.example .env
```

Edit `.env` locally with the values from the Flagsmith setup below. Never commit or share this file. FlagShield does not modify it.

## Flagsmith setup

Use a local Flagsmith OSS organisation and project dedicated to evaluation or development. The verified setup used Flagsmith OSS 2.295.2.

### 1. Create the project and Sandbox

1. In Flagsmith, create or select an organisation and project.
2. Record the project's numeric ID.
3. Create or select an environment named exactly `Sandbox` (case-sensitive).
4. Do not point FlagShield at Development or Production; any environment name other than `Sandbox` is rejected.

### 2. Create the required demo flags

Create these project features as standard Boolean flags with **Enabled by default** cleared, so all six default to OFF:

| Feature name | Type | Purpose |
| --- | --- | --- |
| `checkout_v2` | Standard Boolean | Selects the redesigned checkout component |
| `smart_discount` | Standard Boolean | Applies the 10% pricing discount |
| `express_delivery` | Standard Boolean | Adds the fixed express charge |
| `incremental_load` | Standard Boolean | Enables the deterministic incremental batch |
| `deduplication` | Standard Boolean | Enables pipeline deduplication, including the intentional interaction defect |
| `schema_validation` | Standard Boolean | Enables deterministic input-schema checks |

Flagsmith creates features at project scope. Provisioning therefore creates an OFF feature state in every existing project environment, including Development and Production; that one-time structural effect is different from toggling a flag ON. Review it explicitly, never enable the demo flags in those environments, and do not point FlagShield at them. During a run FlagShield snapshots only the verified Sandbox's actual starting values and restores those same values.

### 3. Obtain the two keys

- **Sandbox environment key:** the server-side environment/SDK key for the Sandbox. The demo and backend use it only for evaluated Flags API reads.
- **Management API key:** a local Management API token that can read the configured project, environment, features, and feature states and has permission to update feature states (`UPDATE_FEATURE_STATE`) in Sandbox.

Use the least-privileged token your Flagsmith deployment permits. Do not place either key in frontend code.

### 4. Configure `.env`

```dotenv
FLAGSMITH_BASE_URL=http://127.0.0.1:8000/api/v1
FLAGSMITH_PROJECT_ID=replace-with-project-id
FLAGSMITH_SANDBOX_NAME=Sandbox
FLAGSMITH_ENVIRONMENT_KEY=replace-with-your-flagsmith-environment-key
FLAGSMITH_MANAGEMENT_API_KEY=replace-with-your-management-api-key
```

These five variables are the complete runtime configuration. The base URL must end in `/api/v1`; the project ID must be a positive integer.

## Start locally on Windows

With Flagsmith already running:

```cmd
start-local.bat
```

The launcher:

- resolves every path relative to itself;
- validates `.venv`, `.env`, and frontend dependencies;
- checks the configured Flagsmith base URL without printing credentials;
- recognizes already-running FlagShield services and avoids duplicates;
- refuses to start over an unknown process occupying ports 8080, 8082, or 5173;
- starts each missing service on `127.0.0.1`; and
- never installs packages, terminates processes, modifies `.env`, downloads images, or touches Flagsmith data.

Safe preflight without starting anything:

```cmd
start-local.bat --check
```

### Manual startup alternative

Open three terminals in the repository root.

Backend (exactly one worker):

```cmd
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --workers 1
```

Checkout demo:

```cmd
.venv\Scripts\python.exe -m uvicorn demo.app:app --host 127.0.0.1 --port 8082 --workers 1
```

Dashboard:

```cmd
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. API documentation is available locally at `http://127.0.0.1:8080/docs` and `http://127.0.0.1:8082/docs`.

## Use the dashboard

1. Confirm the header shows the backend online and Flagsmith verified for Sandbox.
2. Review the dynamically discovered Boolean flags and their current verified states.
3. Select 1-6 flags. Selection controls coverage; it does not toggle flags immediately.
4. Choose `checkout` or `data_pipeline`, then select only flags belonging to that profile. Select all three profile flags for its verified eight-configuration BLOCK demonstration.
5. Choose **Run analysis**.
6. Review the complete approved scope, check the explicit authorization box, and choose **Approve and run**. Cancel closes the dialog without starting a run or mutating flags.
7. Watch measured configuration progress. During execution, the UI labels previous values as pre-run states and does not claim temporary values are current.
8. Review the recommendation, configuration matrix, approval evidence, measured duration, expected/actual assertion values, suspected interactions, and restoration status.
9. Use session history to reopen a report or **Export JSON** to download its complete evidence.

Do not close or forcibly terminate the backend while it is mutating Sandbox.

## How an analysis works

For `n` selected flags, the engine generates `2^n` configurations with OFF before ON. It then:

1. validates the server-owned profile, selected flag names, and explicit approval acknowledgement;
2. binds that approval to the exact profile, flags, planned count, and verified Sandbox identity;
3. verifies the configured environment is the expected project and exactly `Sandbox`;
4. acquires the process-local execution guard;
5. captures and evaluates the original environment-level states;
6. checks the snapshot target against the approved environment identity before mutation;
7. applies each configuration sequentially using only `PATCH {"enabled": boolean}`;
8. re-reads evaluated Flagsmith states and rejects mismatches;
9. calls the profile's trusted application target;
10. records HTTP and JSON assertion evidence without stopping for ordinary application failures;
11. restores the captured snapshot in a shielded cleanup path; and
12. independently verifies evaluated restoration before finalizing the recommendation.

Application requests have a 12-second timeout. The execution phase has a 90-second deadline inside a 120-second overall budget, reserving 30 seconds for restoration.

## Independent assertions and the demo defects

The demo pricing component correctly applies a 10% smart discount. Its intentionally defective checkout-v2 component applies the same discount a second time when `checkout_v2` and `smart_discount` are both ON.

The correct expectation is implemented separately in `backend/app/checkout_profile.py`; it never imports the demo's checkout calculation. For a subtotal of 1000 minor units it independently calculates:

```text
expected = subtotal - floor(10% discount when enabled) + 100 express charge when enabled
```

This independence lets FlagShield identify semantically incorrect HTTP 200 responses rather than reproducing the application's bug in its oracle.

The data-pipeline profile uses deterministic synthetic records. Its intentionally defective path deduplicates incremental updates by entity ID when `incremental_load` and `deduplication` are both ON, silently dropping valid update record `103`. The independent profile oracle checks record count, unique IDs, updated values, missing IDs, and duplicates without importing the pipeline implementation.

## Recommendation semantics

| Decision | Meaning |
| --- | --- |
| `PENDING` | Execution or restoration has not finished. |
| `PASS` | Every planned configuration passed, evidence is complete, and original Sandbox restoration was verified. The decision applies only to the tested scope. |
| `BLOCK` | Testing completed with verified restoration, but one or more application assertions failed. |
| `INCONCLUSIVE` | Infrastructure errors, incomplete execution, inconsistent evidence, cancellation, or unverified restoration prevents a reliable release decision. |

Recommendations are advisory. Observed flag associations do not prove causation, and PASS is not a universal production-safety guarantee.

## Add another application profile

Profiles are trusted Python definitions, not user-supplied requests. A profile supplies a fixed target, path, method, body, expected status, assertions, and any required evaluated flags. The generic combination engine does not need to change.

The built-in `checkout` and `data_pipeline` profiles use disjoint flag sets through this same engine. The data-pipeline oracle independently checks record count, unique record IDs, updated field values, missing records, and duplicate records; it does not derive expectations from the intentionally defective pipeline implementation. Both profiles are selectable from the dashboard and release-safety client, and changing profile invalidates any existing approval scope.

See [docs/custom-profiles.md](docs/custom-profiles.md) for a practical profile example, registration steps, safety rules, and test guidance.

## Backend API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Backend process health |
| `GET` | `/api/flagsmith/status` | Verify configured project and Sandbox identity |
| `GET` | `/api/flagsmith/flags` | Return normalized evaluated standard Boolean flags |
| `POST` | `/api/tests/approval` | Create a five-minute, one-use challenge for an exact server-verified plan |
| `POST` | `/api/tests/run` | Consume the matching challenge and start one approved run |
| `GET` | `/api/tests/runs/{run_id}` | Poll run status, counts, evidence, and restoration |
| `GET` | `/api/reports` | List in-memory report summaries, newest first |
| `GET` | `/api/reports/{run_id}` | Retrieve a complete risk report |
| `GET` | `/api/reports/{run_id}/export` | Download the report as JSON |

The dashboard and release-safety client are the supported approval clients. They request a server-verified plan, show it to the developer, and return its challenge plus an exact acknowledgement only after approval. A challenge expires after five minutes and is consumed once; cancellation creates no run. A second active run receives HTTP 409. Unknown run/report IDs receive HTTP 404. Missing, invalid, expired, replayed, or mismatched approval and invalid profile or flag selections receive HTTP 422. The acknowledgement is execution-scope evidence; it is not authentication or proof of identity.

## Tests

### GitHub Actions CI

`.github/workflows/ci.yml` validates every push and pull request with minimal `contents: read` permissions and bounded jobs. It installs the pinned Python closure and npm lockfile with dependency caching, runs backend and demo tests, runs frontend tests and TypeScript validation, and builds production assets. The four live-test environment gates are explicitly disabled, so ordinary CI needs no `.env`, Flagsmith credentials, mutation approval, or external application service.

Run the same commands locally before opening a pull request. A local pass validates the workflow commands, but only a completed GitHub Actions run validates the remote runner; this README intentionally has no CI badge until such a run is observed.

### Normal automated suite

```cmd
.venv\Scripts\python.exe -m pytest -q
cd frontend
npm run typecheck
npm test
npm run build
```

The M16 normal suite is 126 Python tests passed with four opt-in live tests skipped, plus ten frontend tests, successful TypeScript validation, and a successful production build.

### Explicit live integration tests

These tests use the real local Flagsmith instance. Run them sequentially, never in parallel.

Read-only connection:

```cmd
set RUN_FLAGSMITH_INTEGRATION=1
.venv\Scripts\python.exe -m pytest backend\tests\integration\test_flagsmith_live.py -q
```

Sandbox mutation and exception restoration:

```cmd
set RUN_FLAGSMITH_MUTATION_INTEGRATION=1
.venv\Scripts\python.exe -m pytest backend\tests\integration\test_flagsmith_mutation_live.py -q
```

Real checkout configurations:

```cmd
set RUN_DEMO_INTEGRATION=1
.venv\Scripts\python.exe -m pytest demo\tests\integration\test_checkout_live.py -q -s
```

Real exhaustive engine (requires demo port 8082):

```cmd
set RUN_FLAGSHIELD_ENGINE_INTEGRATION=1
.venv\Scripts\python.exe -m pytest backend\tests\integration\test_engine_live.py -q -s
```

The four live suites remain opt-in because they use real local services and, except for the read-only connection suite, temporarily mutate the verified Sandbox. Run them only with the explicit approvals described above.

## Troubleshooting

- **Launcher rejects Python, Node, or npm:** use CPython 3.12, Node 22.12 or newer within 22.x, and npm 10.x; recreate `.venv` or run `npm ci` if dependencies are missing.
- **Flagsmith is unavailable:** confirm the local service is running, the base URL ends in `/api/v1`, and the five ignored `.env` values target the intended project and exact `Sandbox` environment.
- **A required flag is absent or unsupported:** confirm all six names exist as non-archived standard Boolean project features and are OFF by default.
- **Port 8080, 8082, or 5173 is occupied:** stop the unrelated process yourself; `start-local.bat` deliberately refuses to terminate it.
- **Official CLI is not found:** install Flagsmith CLI v2.0.0 or set `FLAGSMITH_CLI_PATH` to the executable without putting credentials on the command line.
- **Approval is rejected:** request a fresh plan. Challenges expire after five minutes, are single-use, and are invalidated by any profile, flag, count, or target change.
- **Result is INCONCLUSIVE or restoration is unverified:** do not treat it as a pass. Inspect Sandbox independently with the official CLI before attempting another approved run.

## Security and operational constraints

- **Sandbox only:** the configured environment must be named exactly `Sandbox` and belong to the configured project.
- **Least privilege:** the Management API token needs read access plus feature-state update permission only for the intended local project/Sandbox.
- **Local secrets:** credentials live only in ignored `.env`; they are never sent to the browser.
- **One backend worker:** run Uvicorn with `--workers 1`. The run registry and lock are process-local.
- **One-use approval:** challenges are process-local, expire after five minutes, and cannot be replayed after acceptance.
- **Loopback binding:** backend, demo, and frontend startup commands bind to `127.0.0.1`.
- **No public mutation API:** only the internal guarded engine can update feature states.
- **Trusted targets:** application profiles are server-owned; users cannot submit arbitrary URLs or assertions through the API.
- **No Production action:** FlagShield neither deploys nor modifies Production or Development.
- **Not internet-ready:** do not expose this MVP publicly without authentication, authorization, TLS, rate limiting, persistent coordination, and further hardening.

## Known limitations

- Reports, approval challenges, and the execution lock are process-local and disappear or lose coordination across backend processes and restarts.
- Execution assumes exactly one backend worker; the lock cannot coordinate another worker, another FlagShield process, or an external writer.
- Abrupt process or host termination can interrupt cleanup; independently inspect and restore Sandbox before another run.
- Each run accepts one to six standard Boolean flags, producing at most 64 configurations.
- Interaction analysis considers single flags and pairs only.
- Ranked interactions are observed associations, not proof of causation.
- Results cover only the selected flags, profile, request input, environment, and execution time.
- Release recommendations are advisory.
- New profiles require registration in both the server-owned profile registry and the dashboard's reviewed profile metadata.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before proposing changes. Contributions must preserve Sandbox verification, automatic restoration, sanitized errors, and the intentional demo defect unless a change explicitly replaces the demonstration scenario.

## License

FlagShield is available under the [MIT License](LICENSE).
