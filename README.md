# FlagShield

**Test Before You Toggle.**

FlagShield is an open-source tool for detecting dangerous feature-flag combinations and application regressions before production releases. It is designed to integrate with a self-hosted Flagsmith OSS instance without changing production flag configurations.

## Project status

Phase 1 provides the minimal backend foundation.

### Implemented

- A FastAPI application with `GET /health`
- A basic automated test for the health endpoint
- Environment configuration placeholders
- Python dependency declarations
- Repository hygiene, MIT licensing, and initial documentation

### Planned (not yet implemented)

- Read-only Flagsmith OSS integration
- Feature-flag combination generation and validation
- Demo application on port `8082`
- React, TypeScript, Vite, and Material UI frontend on port `5173`
- Regression execution and reporting workflows

FlagShield does not yet connect to Flagsmith, execute combination tests, provide a demo application, or include a frontend.

## Architecture

The Phase 1 structure intentionally keeps the API and its tests together while reserving top-level space for later components:

```text
flagshield/
|-- backend/
|   |-- app/
|   |   |-- __init__.py
|   |   `-- main.py
|   |-- tests/
|   |   `-- test_health.py
|   `-- requirements.txt
|-- .env.example
|-- .gitignore
|-- LICENSE
`-- README.md
```

The backend has a single application entry point and no service or configuration abstractions until they are needed. Flagsmith access will be introduced in a later phase using documented APIs and read-only behavior for production environments.

## Ports

| Component | Port | Phase 1 status |
| --- | ---: | --- |
| Flagsmith OSS | `8000` | External, already installed |
| FlagShield backend | `8080` | Implemented |
| Demo application | `8082` | Planned |
| Frontend | `5173` | Planned |

## Prerequisites

- Python 3.12
- The existing project virtual environment at `.venv`
- Flagsmith OSS at `http://localhost:8000` for future integration work

No Node.js packages or frontend setup are required in Phase 1.

## Installation

From Windows Command Prompt in the repository root:

```cmd
.venv\Scripts\activate
python -m pip install -r backend\requirements.txt
copy .env.example .env
```

Do not put real credentials in `.env.example`. The local `.env` file is ignored by Git. Phase 1 declares configuration values but does not load or use Flagsmith credentials yet.

## Run the backend

From the repository root with the virtual environment activated:

```cmd
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8080
```

Verify the endpoint in another terminal:

```cmd
curl http://127.0.0.1:8080/health
```

Expected response:

```json
{"status":"ok"}
```

Interactive API documentation is available at `http://127.0.0.1:8080/docs` while the backend is running.

## Run tests

From the repository root with the virtual environment activated:

```cmd
python -m pytest backend\tests -q
```

## Safety boundaries

- Never hardcode or commit secrets.
- Use documented Flagsmith APIs only.
- Treat production flag configurations as read-only.
- Test changes in isolated environments before any release workflow.

## License

FlagShield is licensed under the [MIT License](LICENSE).
