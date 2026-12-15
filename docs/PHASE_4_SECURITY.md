# Phase 4 Security Notes

## Implemented in this change

- Compose now requires explicit `SECRET_KEY`, `DB_PASSWORD`, and `DEBUG` values instead of embedding development credential defaults.
- PostgreSQL is no longer published to the host; backend/frontend ports bind to loopback for the local demo.
- Compose no longer attempts implicit superuser creation or suppresses its errors.
- Private media is mounted persistently rather than being lost with backend container replacement.
- Valkey is configured with a required password, AOF persistence, no published host port, and a separate internal data network. Celery worker and scheduler services are configured to share only the required internal network.
- Celery tasks use JSON messages, persistent delivery, late acknowledgement, one-message prefetch, worker-loss redelivery, database-backed ownership, and a 10-minute worker lease. Duplicate queue attempts use a conditional database state transition; broker failure surfaces as a safe error instead of silently switching backends.
- Backend build context excludes environment files, private media, virtual environments, and test caches.
- Frontend is served by an unprivileged Nginx image and proxies `/api/` to Django on the internal network; the browser no longer targets the Docker-only `backend` hostname.

## Existing controls and residual risks

- Refresh tokens are HttpOnly cookies and CSRF middleware is enabled. Access tokens remain in browser localStorage, so successful XSS can read them. Moving to memory-only access tokens requires coordinated auth-state and multi-tab behavior changes and is not included here.
- `DEBUG` must be false behind a correctly configured HTTPS reverse proxy in production. The supplied local Compose setup is HTTP-only and is for development/demo use only; it is not a production ingress.
- `backend/private_media` persistence is not encryption at rest. Protect host disks/volumes and backups with OS/storage encryption and strict access controls.
- Fernet key configuration is environment-based with previous-key compatibility, but key derivation is not organization-scoped and secrets are not managed by a KMS/HSM.
- Audit hash-chain verification is not a signed independent checkpoint. A sufficiently privileged attacker can rewrite a tail or replace local history.
- The default development fallback still uses ThreadPoolExecutor and can lose in-flight work on process exit. Celery/Valkey durability, lease recovery, shutdown, and retry behavior have not been exercised against a live broker/worker.
- Operational status currently contains simplistic health responses; it must not be interpreted as evidence that worker, Ollama, storage, backups, or audit history are healthy.
- No penetration test or full tenant-isolation audit was run as part of this Phase 4 baseline.

Do not include tokens, encryption keys, document contents, or raw PII in logs, test reports, or diagnostic output.
