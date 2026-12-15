# Phase 4 Baseline Audit

**Audit date:** 2026-12-13  
**Scope:** Existing repository and locally available tools. Secrets and the tagged `.env` file were not read or printed.

## Existing implementation

| Area | Observed baseline |
|---|---|
| Django | Django 4.2.8, DRF, Daphne, SimpleJWT, drf-spectacular; PostgreSQL configured through environment variables in `backend/config/settings.py`. |
| React | React, TypeScript, Vite, Axios and Vitest; `frontend/package.json` defines test, type-check and build scripts. |
| Authentication | Short-lived access token returned to the frontend; refresh token in an HttpOnly cookie; CSRF cookie/header handling is present. Access token still uses frontend localStorage. |
| Document storage | Private filesystem paths under `backend/private_media`; randomized names and upload checks exist. Files are not encrypted by the application, and there is no storage adapter or object-store integration. |
| Mapping encryption | Fernet encryption with current/previous environment-key fallback in `backend/apps/ai_engine/pseudonymization.py`; no organization-derived key hierarchy. |
| Jobs | `ThreadPoolExecutor(max_workers=2)` in `backend/apps/ai_engine/views.py`; job status is in PostgreSQL, but queued execution is process-local and not durable across process loss. |
| Audit | Organization-scoped SHA-256 hash chain in `backend/apps/enterprise/services.py`; no signed checkpoints or external anchor observed. |
| Containers | Dockerfiles and Compose exist. Baseline Compose included credential defaults, published the database port, suppressed superuser-creation errors, omitted the private-media volume, and gave the browser an internal Docker hostname for its API. |
| Migrations | Existing migrations were preserved. `makemigrations --check --dry-run` reported no changes. |
| Tests | Backend pytest suite and frontend Vitest suite are configured. No Playwright dependency/configuration was found in the inspected project manifests. |

## Infrastructure availability

- Docker CLI is installed, but `docker info` did not return a server version; the Docker daemon is unavailable or not responding.
- `redis-server`, `celery`, `ollama`, `psql`, Node.js, and npm were not available on PATH.
- TCP probes to `127.0.0.1:6379` and `127.0.0.1:5432` failed. Django tests nevertheless connected to the configured PostgreSQL test database; the database host and credentials were not printed.
- Frontend `node_modules` and the Vitest launcher exist, but invoking Vitest fails because the `node` executable is missing.

## Baseline verification

- Backend: **57 passed** in 171.47 seconds.
- Backend warnings: **44**, including missing `staticfiles` directory, a spaCy/Click deprecation warning, and test-database teardown warning that two database sessions remained connected.
- `python manage.py check`: passed, no issues.
- `python manage.py makemigrations --check --dry-run`: passed, no changes detected.
- `python -m pip check`: passed, no broken requirements.
- Frontend tests: **not run**; Vitest exited because `node` is not recognized.
- Frontend type-check/build: not run; Node.js is unavailable.
- Browser: the shared page rendered the login form, but repeated API requests returned `ERR_CONNECTION_REFUSED`; no workflow/E2E test was run.
- Docker build/compose execution: not run; Docker daemon unavailable.
- Ollama inference, Redis, and Celery: not run; components unavailable.

## Baseline decisions

No Python/Node package or infrastructure was installed. Compose and frontend container configuration were updated additively to remove insecure defaults and correct browser-to-API routing. Redis/Celery, MinIO/S3, monitoring, and key-service integration remain gated on explicit approval and resource/configuration review.
