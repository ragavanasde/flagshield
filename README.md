# FlagShield

**Test Before You Toggle.**

FlagShield is an open-source tool for detecting dangerous feature-flag combinations and application regressions before production releases. It integrates with self-hosted Flagsmith OSS and confines temporary mutations to a verified Sandbox.

## Project status

Milestone M7 adds a responsive React dashboard for configuring, running, and
reviewing real FlagShield analyses without weakening the existing Sandbox safety
boundaries.

### Implemented

- FastAPI application with `GET /health`
- Validated `.env` configuration with safe missing-configuration handling
- Reusable asynchronous HTTPX client with bounded timeouts
- Separate Management API and Flags API authentication
- Strict verification that the target is exactly `Sandbox` and belongs to the configured project
- Paginated project feature and environment feature-state discovery
- Evaluated standard/Boolean flag retrieval and normalized responses
- Sanitized handling for authentication, connectivity, response, and environment-verification failures
- Mocked automated tests and an opt-in local integration test
- Typed snapshots with dynamic environment-level feature-state resolution
- PATCH-only Boolean updates scoped to the verified Sandbox
- Evaluated configuration verification before test code runs
- Automatic restoration after success, exceptions, partial updates, and cancellation
- A process-local exclusive execution guard and restoration outcome reporting
- Independent checkout demo API on port `8082`
- Per-request Flagsmith SDK evaluation using only the environment key
- Integer currency calculations with explicit rounding behavior
- An intentional, documented checkout-v2 and smart-discount interaction defect
- Exhaustive tests for all eight Boolean flag combinations
- Real checkout integration tests using M3 automatic Sandbox restoration
- Deterministic `itertools.product` generation for one to six selected flags
- Typed, validated, server-owned application test profiles and assertions
- Independent correct checkout expectations (never imported from demo logic)
- One guarded snapshot and sequential Sandbox session for an entire test run
- Structured per-configuration results, progress counts, timings, and restoration status
- Bounded in-process task registry with polling and concurrent-run rejection
- Opt-in real eight-configuration M5 test against Flagsmith and demo port `8082`
- Deterministic PASS, BLOCK, INCONCLUSIVE, and PENDING release recommendations
- Generic single-flag and pairwise interaction ranking from measured evidence
- Structured risk reports with coverage, failure rates, assertion differences, and limitations
- Report summary, detail, and downloadable JSON APIs backed by the bounded run registry
- React, TypeScript, Vite, and Material UI dashboard on port `5173`
- Live backend and Flagsmith connection verification with dynamic flag discovery
- Exhaustive run submission and non-overlapping progress polling
- Configuration evidence, interaction analysis, restoration, and release-decision views
- Session report history and direct JSON report export
- Responsive, keyboard-accessible loading, empty, failure, and active-run states

FlagShield performs reads and narrowly scoped `PATCH` requests that contain only
an `enabled` Boolean. Production and any environment name other than exactly
`Sandbox` are rejected before mutation.

### Planned (not yet implemented)

- Persistent reporting and historical comparison workflows
- Database persistence

No public mutation endpoint, persistent task queue, or database is included yet.

## Structure

```text
flagshield/
|-- backend/
|   |-- app/
|   |   |-- __init__.py
|   |   |-- config.py
|   |   |-- checkout_profile.py
|   |   |-- engine.py
|   |   |-- flagsmith.py
|   |   |-- profiles.py
|   |   |-- reports.py
|   |   |-- runs.py
|   |   |-- sandbox.py
|   |   `-- main.py
|   |-- tests/
|   |   |-- integration/
|   |   |   |-- test_engine_live.py
|   |   |   |-- test_flagsmith_live.py
|   |   |   `-- test_flagsmith_mutation_live.py
|   |   |-- test_engine.py
|   |   |-- test_flagsmith.py
|   |   |-- test_reports.py
|   |   |-- test_runs.py
|   |   |-- test_sandbox.py
|   |   |-- test_test_api.py
|   |   `-- test_health.py
|   `-- requirements.txt
|-- demo/
|   |-- __init__.py
|   |-- app.py
|   |-- checkout.py
|   |-- flagsmith.py
|   `-- tests/
|       |-- integration/
|       |   `-- test_checkout_live.py
|       `-- test_app.py
|-- frontend/
|   |-- src/
|   |   |-- components/
|   |   |-- api.ts
|   |   |-- App.tsx
|   |   |-- formatters.ts
|   |   |-- main.tsx
|   |   |-- theme.ts
|   |   `-- types.ts
|   |-- index.html
|   |-- package.json
|   |-- tsconfig.json
|   `-- vite.config.js
|-- .env.example
|-- .gitignore
|-- LICENSE
|-- pytest.ini
`-- README.md
```

The backend separates configuration validation, Flagsmith communication,
temporary Sandbox orchestration, and HTTP route handling. The client does not
follow redirects, never includes credentials in returned errors, and verifies
Sandbox identity and feature-state ownership before every write. Mutation is an
internal API only; it is not exposed through FastAPI.

The demo is an independent FastAPI application. It uses only
`FLAGSMITH_BASE_URL` and `FLAGSMITH_ENVIRONMENT_KEY`, evaluates flags for every
checkout request, and never uses the Management API.

The M5 engine validates a server-owned profile, verifies Sandbox, acquires the
existing process guard once, captures one original snapshot, and executes all
configurations sequentially. Ordinary application assertion failures are
recorded and testing continues. Flagsmith verification failures, target
connectivity failures, timeouts, and redirects stop the run. The execution
phase has a 90-second deadline within a 120-second budget, reserving 30 seconds
for restoration attempts. Individual application requests time out after 12
seconds, allowing the demo's bounded 10-second Flagsmith evaluation to finish.

M6 analyzes only recorded evidence. Infrastructure errors, incomplete execution,
inconsistent evidence, and unverified restoration produce an `INCONCLUSIVE`
recommendation even when application regressions were also observed. A `PASS`
is a scoped recommendation, never a guarantee of universal production safety.
Suspected interactions are observed associations rather than claims of causation.

The M7 frontend contains no credentials and never calls Flagsmith directly. It
uses the backend's verified APIs, treats flag checkboxes as test-coverage
selection only, polls one active run without overlapping requests, and displays
only measured report evidence. Report history remains process-local because the
backend registry is intentionally in memory.

## Ports

| Component | Port | Status |
| --- | ---: | --- |
| Flagsmith OSS | `8000` | External |
| FlagShield backend | `8080` | Implemented |
| Demo application | `8082` | Implemented |
| Frontend | `5173` | Implemented |

## Installation

From Windows Command Prompt in the repository root:

```cmd
.venv\Scripts\activate
python -m pip install -r backend\requirements.txt
cd frontend
npm install
```

If `.env` does not already exist, create it from the placeholder file:

```cmd
copy .env.example .env
```

Never overwrite an existing `.env` or commit real credentials.

## Configuration

The backend loads the repository-root `.env` file using `python-dotenv`.

| Variable | Purpose |
| --- | --- |
| `FLAGSMITH_BASE_URL` | Flagsmith API base URL, including `/api/v1` |
| `FLAGSMITH_PROJECT_ID` | Numeric project identifier |
| `FLAGSMITH_SANDBOX_NAME` | Must be exactly `Sandbox` |
| `FLAGSMITH_ENVIRONMENT_KEY` | Sandbox environment key for the Flags API |
| `FLAGSMITH_MANAGEMENT_API_KEY` | Management API token with read access and `UPDATE_FEATURE_STATE` for guarded Sandbox mutation |

The Management API uses `Authorization: Api-Key <token>`. The Flags API uses `X-Environment-Key`. Credentials are never returned by FlagShield.

## Run the backend

```cmd
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080
```

Interactive API documentation is available at `http://127.0.0.1:8080/docs`.

## Run the checkout demo

```cmd
python -m uvicorn demo.app:app --host 127.0.0.1 --port 8082
```

Demo API documentation is available at `http://127.0.0.1:8082/docs`.

## Run the frontend

In a third Command Prompt from the repository root:

```cmd
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. The Vite development server proxies the backend
API to `http://127.0.0.1:8080`; the checkout demo must also be running on port
`8082` before starting a real analysis.

## API

Health check:

```cmd
curl http://127.0.0.1:8080/health
```

Verify the configured Sandbox connection:

```cmd
curl http://127.0.0.1:8080/api/flagsmith/status
```

Retrieve normalized evaluated flags:

```cmd
curl http://127.0.0.1:8080/api/flagsmith/flags
```

The flags response includes feature ID, feature UUID when available, feature-state ID, name, and enabled state. It does not include credentials or raw upstream error bodies.

Start the checkout combination profile:

```cmd
curl -X POST http://127.0.0.1:8080/api/tests/run -H "Content-Type: application/json" -d "{\"profile\":\"checkout\",\"flags\":[\"checkout_v2\",\"smart_discount\",\"express_delivery\"]}"
```

The `202 Accepted` response contains a unique `run_id`, status, count fields,
planned configurations, per-configuration assertions, and restoration state.
Poll that same record with:

```cmd
curl http://127.0.0.1:8080/api/tests/runs/72c1f8a9e5f4bfa9ecb5dca11a8e472
```

Replace the example ID with the returned `run_id`. A second active run receives
HTTP 409 and an unknown run ID receives HTTP 404. Run the backend with exactly
one Uvicorn worker: the guard and bounded 50-run registry are process-local.

List report summaries and retrieve a complete report:

```cmd
curl http://127.0.0.1:8080/api/reports
curl http://127.0.0.1:8080/api/reports/72c1f8a9e5f4bfa9ecb5dca11a8e472
```

Download the complete JSON report:

```cmd
curl -OJ http://127.0.0.1:8080/api/reports/72c1f8a9e5f4bfa9ecb5dca11a8e472/export
```

Replace the example ID with the run's actual `run_id`. Unfinished runs return a
report with a `PENDING` recommendation. Unknown report IDs return HTTP 404.

## Checkout demo API

Health check:

```cmd
curl http://127.0.0.1:8082/health
```

Checkout request:

```cmd
curl -X POST http://127.0.0.1:8082/checkout -H "Content-Type: application/json" -d "{\"subtotal\":1000}"
```

`subtotal` is a positive integer in minor currency units. The 10% smart
discount is calculated with integer floor division, so a fractional minor unit
is rounded down. Express delivery adds 100 units.

### Intentional demonstration defect

The pricing component applies the smart discount. The redesigned checkout-v2
component accidentally applies that discount again. Therefore, enabling
`checkout_v2` and `smart_discount` together subtracts 20% while each feature
works correctly on its own. The endpoint intentionally returns the incorrect
calculation with HTTP 200 so FlagShield can detect a genuine regression.

## Tests

Run the mocked test suite:

```cmd
python -m pytest -q
```

Run the frontend type check, unit tests, and production build:

```cmd
cd frontend
npm run typecheck
npm test
npm run build
```

Run the explicit read-only integration test against the configured local server:

```cmd
set RUN_FLAGSMITH_INTEGRATION=1
python -m pytest backend\tests\integration\test_flagsmith_live.py -q
```

Run the explicitly opt-in real Sandbox mutation/restoration test:

```cmd
set RUN_FLAGSMITH_MUTATION_INTEGRATION=1
python -m pytest backend\tests\integration\test_flagsmith_mutation_live.py -q
```

Run the real checkout demo configurations through Flagsmith and M3 restoration:

```cmd
set RUN_DEMO_INTEGRATION=1
python -m pytest demo\tests\integration\test_checkout_live.py -q -s
```

With the demo server running on port `8082`, run the real exhaustive M5 engine:

```cmd
set RUN_FLAGSHIELD_ENGINE_INTEGRATION=1
python -m pytest backend\tests\integration\test_engine_live.py -q -s
```

Live tests are skipped during the default suite. The mutation test temporarily
toggles only `checkout_v2` in the verified Sandbox, verifies evaluation, and
restores its original state, including after an intentional exception.

Temporary configuration uses an exclusive process-level guard. This does not
protect against external writers or separate worker processes, does not provide
database-style atomicity, and cannot guarantee restoration after process
termination.

## Safety boundaries

- Never hardcode, print, log, or commit credentials.
- Use only API paths verified against the installed Flagsmith OpenAPI schema.
- Reject Production and fail closed when Sandbox identity cannot be verified.
- Send feature-state `PATCH` requests only through the guarded Sandbox context.
- PATCH only the selected feature's `enabled` field, preserving values and metadata.
- Always verify temporary and restored state through the evaluated Flags API.
- Never expose a general-purpose public mutation endpoint.

## License

FlagShield is licensed under the [MIT License](LICENSE).
