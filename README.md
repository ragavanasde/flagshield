# FlagShield

**Test Before You Toggle.**

FlagShield is an open-source tool for detecting dangerous feature-flag combinations and application regressions before production releases. It integrates with self-hosted Flagsmith OSS while treating flag configuration as read-only.

## Project status

Phase 4 provides a real, read-only Flagsmith API integration.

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

All Flagsmith requests made by FlagShield are `GET` requests. Production and any environment name other than exactly `Sandbox` are rejected before a request is made.

### Planned (not yet implemented)

- Feature-flag combination generation and validation
- Feature-state mutation in an isolated testing workflow
- Demo application on port `8082`
- React, TypeScript, Vite, and Material UI frontend on port `5173`
- Regression execution and reporting workflows
- Database persistence

No combination engine, flag mutation, frontend, demo application, or database is included yet.

## Structure

```text
flagshield/
|-- backend/
|   |-- app/
|   |   |-- __init__.py
|   |   |-- config.py
|   |   |-- flagsmith.py
|   |   `-- main.py
|   |-- tests/
|   |   |-- integration/
|   |   |   `-- test_flagsmith_live.py
|   |   |-- test_flagsmith.py
|   |   `-- test_health.py
|   `-- requirements.txt
|-- .env.example
|-- .gitignore
|-- LICENSE
|-- pytest.ini
`-- README.md
```

The backend separates configuration validation, Flagsmith communication, and HTTP route handling without adding a broader service abstraction. The client does not follow redirects, never includes credentials in returned errors, and verifies Sandbox identity before returning flags.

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

The live test is skipped during the default suite so contributors do not need a local Flagsmith instance. It performs only verified `GET` requests.

## Safety boundaries

- Never hardcode, print, log, or commit credentials.
- Use only API paths verified against the installed Flagsmith OpenAPI schema.
- Reject Production and fail closed when Sandbox identity cannot be verified.
- Do not send `POST`, `PUT`, `PATCH`, or `DELETE` requests to Flagsmith.
- Do not mutate feature states until a later isolated-testing phase is explicitly implemented.

## License

FlagShield is licensed under the [MIT License](LICENSE).
