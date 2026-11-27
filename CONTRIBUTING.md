# Contributing to FlagShield

Thanks for helping improve FlagShield. This repository is a safety-oriented local MVP, so correctness, restoration, and reproducible evidence take priority over feature count.

## Before you start

Read:

- [README.md](README.md) for setup, Flagsmith configuration, and commands;
- [docs/architecture.md](docs/architecture.md) for trust and failure boundaries; and
- [docs/custom-profiles.md](docs/custom-profiles.md) before adding an application target.

Discuss broad architectural changes before implementing them. Keep pull requests focused and avoid combining dependency upgrades, refactors, and behavior changes unless they are inseparable.

## Development setup

Use the tested toolchain:

- CPython 3.12.x;
- Node.js 22.12 or newer within 22.x, and npm 10.x; and
- a local Flagsmith OSS Sandbox.

Install exact dependencies:

```cmd
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements-lock.txt
cd frontend
npm ci
cd ..
copy .env.example .env
```

Store credentials only in ignored `.env`. Never add real keys to tests, examples, logs, screenshots, issues, commits, or build output.

## Safety invariants

Changes must preserve these properties:

- mutation is restricted to a verified environment named exactly `Sandbox` in the configured project;
- Development and Production are never mutated;
- environment/feature-state ownership is checked before writes;
- writes update only the Boolean `enabled` field;
- actual evaluated states are checked before application assertions;
- captured states are restored after success, error, timeout, partial update, and cancellation;
- restoration must be verified before PASS or BLOCK;
- the backend remains a single-worker process unless coordination is redesigned;
- API errors and logs do not expose credentials or raw sensitive upstream data; and
- users cannot submit arbitrary application targets or executable assertions.

Do not “fix” the checkout double-discount behavior accidentally. It is an intentional, documented defect isolated to the demo and provides the verified regression evidence.

## Make a change

1. Create a focused branch in your fork or local clone.
2. Preserve existing user changes and avoid committing generated output.
3. Add or update tests for behavior changes.
4. Update documentation when setup, APIs, safety behavior, or limitations change.
5. Run the normal verification suite.

```cmd
.venv\Scripts\python.exe -m pytest -q
cd frontend
npm run typecheck
npm test
npm run build
```

The four live tests are explicitly opt-in because they use real Flagsmith state. Run them sequentially only when the affected behavior warrants it; follow the commands in README.md.

## Dependency changes

- Do not update dependencies incidentally.
- Edit compatible direct ranges in `backend/requirements.txt` deliberately, test the resolved environment, and then regenerate `backend/requirements-lock.txt` from only the project's recursive dependency closure.
- Do not use an unreviewed global `pip freeze` as the lock file.
- Change frontend packages through npm so `package.json` and `package-lock.json` remain synchronized.
- Use `npm ci` to verify the lockfile from a clean installation.

## Pull request checklist

- [ ] The change is scoped and documented.
- [ ] No real credentials or personal absolute paths are present.
- [ ] Sandbox verification and restoration are not weakened.
- [ ] The normal Python and frontend checks pass.
- [ ] Relevant live tests, if run, were sequential and restored Sandbox.
- [ ] Generated directories such as `.venv`, `node_modules`, `dist`, and caches are untracked.
- [ ] New limitations or operational requirements are explicit.

By contributing, you agree that your contribution is licensed under the repository's [MIT License](LICENSE).
