# Phase 5 Test Report

## Backend

The complete backend suite passed on an isolated in-memory SQLite test database:

```text
77 passed, 55 warnings in 35.82s
```

The suite did not use or alter the configured application database. `config.test_settings` is a test-only settings module; the application default remains PostgreSQL.

The focused Phase 5 AI and enterprise tests also passed independently:

```text
11 passed, 4 warnings in 8.64s
```

Coverage added for contextual detection and safe evidence, custom recognizers, card validation and Unicode offsets, repeated pseudonymization and overlap handling, adaptive protection, risk boundaries, re-identification signals, verification leakage, policy conflicts and merging, deterministic copilot behavior, tenant-scoped analytics/export, organization-header authorization, and non-persistent role-protected policy simulation.

## Other checks

| Check | Result |
|---|---|
| `manage.py check` | PASS - no issues |
| `manage.py makemigrations --check --dry-run` | PASS - no changes detected |
| `pip check` | PASS - no broken requirements |
| Editor diagnostics for changed frontend files | PASS - no reported errors |
| Frontend Vitest suite | NOT RUN - Node.js/npm are not available in the current PowerShell environment |
| TypeScript CLI check | NOT RUN - `npx` is not available |
| Production frontend build | NOT RUN - Node.js/npm are not available |
| Browser end-to-end workflows | NOT TESTED |
| Live Celery/broker behavior | BLOCKED - no broker is configured or installed |
| PostgreSQL-specific test run | BLOCKED - the configured test database `test_postgres` already existed and had an active connection; safe setup/cleanup could not proceed |

The PostgreSQL test runner reported `database "test_postgres" already exists` and then failed to drop it because another session was connected. The drop attempt failed; no database was deleted. To avoid affecting another active session, the suite was rerun only against isolated SQLite memory.

Warnings in the passing backend suite include the existing missing `staticfiles` directory warning and a spaCy/Click deprecation warning. The passing SQLite suite is not evidence of PostgreSQL integration behavior.

## Reproduction

With the project's Python virtual environment:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
.\venv\Scripts\pytest.exe --ds=config.test_settings -q
```

This explicitly selects the isolated SQLite test database; do not remove `--ds=config.test_settings` when running the suite in this environment.

Once Node.js is available in `PATH`, run the existing frontend scripts:

```powershell
Set-Location 'C:\Users\nchintalapudi\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
npm run test -- --run
npm run type-check
npm run build
```

## Interpretation

The deterministic service layer and backend API tests pass locally. Phase 5 is not fully validated: frontend tests/build, browser workflows, and PostgreSQL-specific execution remain unverified. Do not interpret these results as production-readiness evidence.

## Final validation rerun

The following results supersede the earlier 77-test backend baseline for the final validation pass. The earlier result is retained above as historical evidence.

```text
83 passed, 59 warnings in 35.69s
```

The run used `config.test_settings` and its in-memory SQLite database only. It included regression tests for policy allowlist intersections and restrictive defaults, explicit human-review holds, malformed privacy modes, document-type/role policy checks, cross-organization header manipulation in document detail/download/search, unverified downloads with a real protected file, and audit timestamp ties.

| Final check | Result |
|---|---|
| Backend suite (`pytest --ds=config.test_settings -q`) | PASS - 83 passed |
| `manage.py check --settings=config.test_settings` | PASS |
| `makemigrations --check --dry-run --settings=config.test_settings` | PASS - no changes detected |
| `pip check` | PASS - no broken requirements |
| Frontend Vitest | BLOCKED - Node.js/npm unavailable |
| TypeScript CLI check | BLOCKED - Node.js/npm unavailable |
| Production build | BLOCKED - Node.js/npm unavailable |
| Browser login/register rendering | PARTIAL - both routes rendered on port 5173 |
| Authenticated browser workflows | NOT TESTED - no local backend listener found |
| PostgreSQL-specific tests | NOT TESTED - only isolated SQLite was used |

During the rerun, an audit test exposed equal event timestamps causing append/verification ordering to diverge. Append now makes tied timestamps strictly increasing; the new tie regression and final full suite pass. See [the final validation report](./PHASE_5_FINAL_VALIDATION.md) for evidence, limitations, and modified files.

## Latest follow-up

This follow-up supersedes the earlier blocked frontend status above while preserving the original test history.

```text
Backend: 86 passed, 61 warnings
Frontend: 13 passed in 5 files
TypeScript: passed
Production build: passed
Django check: passed
Migration consistency: no changes detected
pip check: no broken requirements
```

The backend run used isolated SQLite test settings. The frontend used the existing portable Node/npm toolchain and existing `node_modules`; no dependencies or migrations changed. Authenticated browser workflows against the temporary SQLite-backed development API are documented in [the E2E validation report](./PHASE_5_E2E_VALIDATION.md). PostgreSQL/Supabase integration remains untested.
