# FlagShield

**Test Before You Toggle.**

FlagShield is an open-source tool for detecting dangerous feature-flag combinations and application regressions before production releases. It integrates with self-hosted Flagsmith OSS while treating flag configuration as read-only.

## Project status

Milestone M3 provides verified Sandbox reads plus temporary Boolean
configurations with automatic restoration.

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

FlagShield performs reads and narrowly scoped `PATCH` requests that contain only
an `enabled` Boolean. Production and any environment name other than exactly
`Sandbox` are rejected before mutation.

### Planned (not yet implemented)

- Feature-flag combination generation and validation
- Demo application on port `8082`
- React, TypeScript, Vite, and Material UI frontend on port `5173`
- Regression execution and reporting workflows
- Database persistence

No public mutation endpoint, combination engine, frontend, demo application, or
database is included yet.

## Structure

```text
flagshield/
|-- backend/
|   |-- app/
|   |   |-- __init__.py
|   |   |-- config.py
|   |   |-- flagsmith.py
|   |   |-- sandbox.py
|   |   `-- main.py
|   |-- tests/
|   |   |-- integration/
|   |   |   |-- test_flagsmith_live.py
|   |   |   `-- test_flagsmith_mutation_live.py
|   |   |-- test_flagsmith.py
|   |   |-- test_sandbox.py
|   |   `-- test_health.py
|   `-- requirements.txt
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

## Ports

| Component | Port | Status |
| --- | ---: | --- |
| Flagsmith OSS | `8000` | External |
| FlagShield backend | `8080` | Implemented |
| Demo application | `8082` | Planned |
| Frontend | `5173` | Planned |

## Installation

From Windows Command Prompt in the repository root:

```cmd
.venv\Scripts\activate
python -m pip install -r backend\requirements.txt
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
| `FLAGSMITH_MANAGEMENT_API_KEY` | Management API token with read access |

The Management API uses `Authorization: Api-Key <token>`. The Flags API uses `X-Environment-Key`. Credentials are never returned by FlagShield.

## Run the backend

```cmd
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080
```

Interactive API documentation is available at `http://127.0.0.1:8080/docs`.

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

## Tests

Run the mocked test suite:

```cmd
python -m pytest -q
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
