# Phase 4 Deployment Notes

## Docker-free Windows development (validated 2026-12-13)

Docker is optional for deployment demonstrations and is not required for local development. No Docker command was run for this validation. A Docker CLI path was already present in the environment; it was left untouched. The project already had its Python virtual environment, frontend dependencies, and a portable Node.js runtime; no dependencies or system services were installed during this validation. Celery and its Redis client are present from an earlier approved dependency change; no broker service is installed or configured.

Start the backend and frontend in separate PowerShell terminals:

```powershell
# Backend terminal
Set-Location 'C:\Users\<you>\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
$env:CORS_ALLOWED_ORIGINS = 'http://127.0.0.1:5174,http://127.0.0.1:5173,http://localhost:5173'
$env:CSRF_TRUSTED_ORIGINS = 'http://127.0.0.1:5174,http://127.0.0.1:5173,http://localhost:5173'
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

```powershell
# Frontend terminal, using the portable runtime available on the validation machine
Set-Location 'C:\Users\<you>\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\frontend'
$node = "$env:USERPROFILE\.copilot\node-portable\node-v24.11.1-win-x64\node.exe"
& $node .\node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5174 --strictPort
```

On a machine with Node.js and npm on `PATH`, the equivalent frontend command is `npm run dev -- --host 127.0.0.1`. During validation the backend health and database-health endpoints returned HTTP 200; Vite login and its `/api/` proxy returned HTTP 200. A browser smoke test confirmed an unauthenticated `/dashboard` request redirects to `/login`. This was a smoke check, not a complete browser E2E workflow.

The test runner used `pytest --reuse-db`; the configured Django test database name was verified to differ from the live database name. The browser workflow also used that isolated test database via a process-local `DB_NAME` override. No live database records were changed by the HTTP probes or browser workflow. No migrations were created.

### Broker status and approval gate

At validation, Celery 5.7.0 was installed in the project virtual environment, but no broker was configured: `CELERY_BROKER_URL` was unset, no Redis/Valkey/Memurai service was found, and TCP port 6379 was not listening. WSL was not installed. The existing `ThreadPoolExecutor` is therefore the active local fallback. When `CELERY_BROKER_URL` is explicitly set, a broker failure returns an explicit job-queue error; it must not fall back silently.

Free Docker-free choices, none installed or configured:

1. **WSL2 + Valkey (recommended for local-only/open-source development).** Valkey documents WSL as its Windows development path and does not officially support a native Windows service: [Valkey installation](https://valkey.io/topics/installation/). If approved, install WSL/Ubuntu (may require administrator approval and a restart), then in Ubuntu run `sudo apt update`, `sudo apt install valkey-server`, and `sudo service valkey-server start`. Verify with `valkey-cli ping`.
2. **Memurai Developer Edition (native Windows, free for development/testing).** It is Redis-compatible but proprietary; its Developer Edition is limited to development/testing and has a 10-day uptime limit. Review the [download page](https://www.memurai.com/get-memurai?version=windows-redis) and [license terms](https://www.memurai.com/terms) before approval. Installation creates a Windows service, so it will not be done without explicit approval.
3. **Upstash Redis free tier (hosted, not local).** Upstash documents a Celery integration using a TLS `rediss://` broker URL and currently lists a 250 MB / 500,000-command monthly free tier; see [Celery integration](https://upstash.com/docs/redis/integrations/celery) and [pricing/limits](https://upstash.com/docs/redis/overall/billing). Choosing it sends Celery task metadata (including job IDs) off the laptop; do not choose it without an explicit privacy decision.
4. **Keep the local executor.** No installation or broker configuration; Celery runtime verification remains blocked.

Only after a local Redis-compatible service is approved and started, use separate PowerShell terminals:

```powershell
# Set this in both the backend and worker terminals after the broker is running.
$env:CELERY_BROKER_URL = 'redis://127.0.0.1:6379/0'

# Backend terminal
Set-Location 'C:\Users\<you>\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
.\venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

```powershell
# Worker terminal
Set-Location 'C:\Users\<you>\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend'
.\venv\Scripts\celery.exe -A config.celery:app worker --pool=solo --loglevel=INFO
```

To run periodic stale-job recovery, start a separate Celery Beat terminal with `.\venv\Scripts\celery.exe -A config.celery:app beat --loglevel=INFO`. For hosted TLS brokers, configure the provider-issued `rediss://` URL in the process environment; do not put credentials in source code or terminal output. These worker commands are documented, not runtime-validated on this machine.

## Current local Compose demonstration

The Compose file now requires a private root `.env` containing explicit `SECRET_KEY`, `DB_PASSWORD`, `VALKEY_PASSWORD`, and `DEBUG` values. Copy `.env.example` to `.env`, replace all placeholders using an approved secret manager, and do not commit the result. `VALKEY_PASSWORD` must be URL-safe because it is included in the private broker URL. For a local HTTP demonstration set `DEBUG=True`; this disables production-only secure-cookie/HTTPS behavior and must not be used as a production deployment.

```powershell
Set-Location 'C:\Users\<you>\OneDrive - TECHWAVE\Desktop\Privacy Shield AI'
Copy-Item .env.example .env
# Edit .env locally; do not print it or commit it.
docker compose up --build
```

Local endpoints:

- Frontend: `http://127.0.0.1:5173`
- API: `http://127.0.0.1:8000`
- PostgreSQL: internal Compose network only; no host port is published.

The frontend Nginx container proxies `/api/` and `/admin/` to Django. PostgreSQL and Valkey have no published host ports; the backend reaches them on an internal network. Celery worker and scheduler containers use the same persistent private-media mount. Existing records are not deleted by these configuration changes. Compose startup still runs Django migrations; inspect and back up the database before applying migrations in any environment.

## Production requirements (not provided by this Compose setup)

- HTTPS ingress and trusted proxy configuration; `DEBUG=False`, explicit `ALLOWED_HOSTS`, secure cookies, and environment-specific CORS/CSRF origins.
- Managed/secured PostgreSQL connection and network ACLs.
- Private encrypted storage and tested recovery.
- Production-grade durable queue operations, tested worker leases, idempotency, and cancellation behavior.
- Private local AI gateway if the worker is separated from the application host.
- Secret/key management, distributed throttling, monitoring/alerting, backup retention, and audit checkpoint anchoring.

Valkey/Celery are configured but not runtime-tested. MinIO and cloud storage are not configured. Do not deploy the Compose file as a production service.

## Troubleshooting

- Missing required Compose variables: populate the named variables in the private root `.env`; do not put real values in source or command history.
- Local development does not need Docker; use the Docker-free Windows commands above. Compose remains optional for a separate deployment host.
- API unavailable from the UI: check backend health and Compose logs; do not change the frontend API URL to `http://backend:8000` because that hostname is container-internal.
- Database migration failure: stop deployment and inspect the error; never reset the database or delete migration files to recover.
- Do not use `docker compose down -v`; it deletes persistent PostgreSQL data.
