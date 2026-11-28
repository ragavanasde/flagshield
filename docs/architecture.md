# Architecture

FlagShield is four cooperating local services with explicit trust boundaries. It does not require a database, queue, or authentication service for its single-user MVP workflow.

## Components

| Component | Address | Responsibility | Credentials |
| --- | --- | --- | --- |
| React dashboard | `127.0.0.1:5173` | Select flags, submit runs, poll progress, render/export evidence | None |
| FlagShield backend | `127.0.0.1:8080` | Verify Sandbox, orchestrate combinations, assert responses, restore, report | Management API key and Sandbox environment key |
| Checkout demo | `127.0.0.1:8082` | Evaluate current flags and return checkout behavior | Sandbox environment key only |
| Flagsmith OSS | `127.0.0.1:8000` by default | Project features, environment states, evaluated flags | Owns both key types |
| Release-safety client | Local terminal | Official-CLI discovery, exact planning, human approval, polling, export, independent restoration check | Reads existing local configuration only in child processes |

The frontend proxies `/api`, `/health`, `/docs`, and `/openapi.json` to the backend during Vite development. It never calls Flagsmith directly.

## Runtime relationships

```mermaid
flowchart TB
    Browser[Browser dashboard] -->|HTTP| Backend[FastAPI backend]
    Backend --> Registry[(Bounded in-memory registry<br/>maximum 50 runs)]
    Backend --> Engine[CombinationTestEngine]
    Engine --> Session[Sandbox execution session]
    Session -->|Management API reads + guarded PATCH| Flagsmith[Flagsmith OSS]
    Engine -->|Flags API evaluated reads| Flagsmith
    Engine -->|Profile-defined HTTP request| Application[Trusted application target]
    Application -->|Flags API evaluated reads| Flagsmith
    Engine --> Reports[Risk report builder]
    Reports --> Registry
```

## One run, step by step

```mermaid
sequenceDiagram
    participant UI as Dashboard
    participant API as Backend API
    participant FS as Flagsmith Sandbox
    participant APP as Demo application

    UI->>API: POST /api/tests/approval with profile + flags
    API->>FS: Verify exact Sandbox identity
    API-->>UI: Five-minute one-use challenge + server-owned scope
    UI->>UI: Present exact scope and require explicit approval
    UI->>API: POST /api/tests/run + challenge + acknowledgement
    API->>FS: Verify approved environment identity
    API->>API: Validate exact scope, expiry, one-use state, profile, flags, exclusivity
    API-->>UI: 202 + run_id
    API->>FS: Verify environment name/project and recheck approved identity
    API->>FS: Capture feature-state snapshot
    API->>FS: Verify original evaluated values
    loop Every Boolean configuration, sequentially
        API->>FS: PATCH changed enabled values only
        API->>FS: Read evaluated flags and verify requested state
        API->>APP: Execute trusted profile request
        APP->>FS: Evaluate flags with environment key
        APP-->>API: HTTP + JSON response
        API->>API: Evaluate independent assertions and record evidence
        UI->>API: Poll GET /api/tests/runs/{run_id}
    end
    API->>FS: Restore captured values
    API->>FS: Independently verify restored evaluated values
    API->>API: Build recommendation and interaction evidence
    UI->>API: Read report/history/export
```

The run becomes terminal only after the Sandbox session exits and restoration has been attempted. A successful recommendation requires verified restoration.

## Safety boundaries

### Environment verification

Before discovery or mutation, the backend resolves the configured environment key through the Management API and requires:

- environment name exactly `Sandbox`;
- environment project ID equal to `FLAGSMITH_PROJECT_ID`; and
- stable environment identity throughout the operation.

Feature states must belong to that environment and project, represent a standard non-archived Boolean feature, and have one unambiguous environment-level state.

### Mutation scope

The internal client sends only environment-specific feature-state `PATCH` requests whose body is:

```json
{"enabled": true}
```

There is no public general-purpose mutation endpoint. The engine writes through `sandbox_execution_session`, which owns the snapshot, process-local guard, and restoration path.

The planning endpoint issues a random, process-local challenge that expires after five minutes. The run endpoint requires an explicit acknowledgement bound to that one-use challenge and the exact profile, ordered flag selection, planned configuration count, environment ID/name, and project ID. This prevents stale acceptance and request replay within the running process. The record is evidence of the accepted execution scope, not authentication or proof of a person's identity.

### Trusted application targets

Profiles are Python objects registered on the server. API callers choose a registered name and flag list; they cannot supply a URL, request method, request body, assertion code, or expected value. Redirects from the application target are rejected.

### Secret separation

- The backend reads both Flagsmith keys from ignored `.env`.
- The demo reads only the environment key.
- The browser receives neither key.
- Upstream error bodies and credentials are not returned in API errors.

## Execution and failure model

- Configurations are generated with `itertools.product((False, True), repeat=n)`.
- Runs are sequential; ordinary assertion failures are recorded and execution continues.
- Flagsmith verification failures, target connectivity failures, request timeouts, redirects, and inconsistent evaluated states stop further configurations.
- The application request timeout is 12 seconds.
- The execution phase is limited to 90 seconds within a 120-second overall deadline, leaving 30 seconds reserved for restoration.
- Restoration is placed in `finally` paths and shielded so cancellation waits for the restoration attempt.
- Partial updates restore every captured flag independently, then verify the complete original evaluated configuration.

## State and reporting

`RunRegistry` stores at most 50 mutable run records in process memory and permits one active run per backend process. Polling and report endpoints read those records; JSON export serializes the same report model used by the dashboard.

The optional release-safety client performs read-only official Flagsmith CLI discovery before planning, then repeats it after a terminal run. A successful PASS or BLOCK exit requires the complete CLI pre/post state map to match as well as backend restoration evidence. The official CLI never performs FlagShield's mutations.

Recommendation precedence is safety-oriented:

1. unfinished run: `PENDING`;
2. infrastructure/evidence/restoration issue: `INCONCLUSIVE`;
3. complete evidence with application failures: `BLOCK`;
4. all planned configurations passed with verified restoration: `PASS`.

Single-flag and pairwise candidates are ranked from tested pass/fail evidence. They are associations and must not be described as proven causes.

## Operational limitations

The lock and registry are process-local, so the backend must run with one Uvicorn worker. They cannot coordinate external writers or a second backend process. A hard process or host termination can interrupt restoration. Reports do not survive a restart. These tradeoffs are intentional for the local MVP and must be addressed before any shared or public deployment.
