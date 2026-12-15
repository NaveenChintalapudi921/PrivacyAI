# Local Windows Troubleshooting

## Port 8000 or 5175 is already occupied

The startup scripts report the owning PID and stop without changing that process. Do not terminate it unless you have independently confirmed it belongs to this project and explicitly intend to stop it. Port 5174 is not used by the current frontend setup.

## Backend reports an unapplied migration

Run `.\setup_demo.ps1` from the project root, then retry `.\start_backend.ps1`. The setup uses only the SQLite path under `%TEMP%`; it does not reset or flush the database. If the existing file is not a recognized PrivacyShield SQLite database, setup stops and leaves it untouched.

## Login returns 401

The API authenticates email against the user stored in the selected database. Accounts that exist only in PostgreSQL/Supabase or another SQLite file are not copied into the isolated demo database. Create/register a synthetic account in this demo database or run the idempotent demo setup with the correct password. Setup will not overwrite an existing account's password.

## Supplied demo password is rejected

The project has an enabled password similarity validator. The previously suggested static demo password is too similar to `demo@privacyshield.local` and is rejected when creating a new account. Do not disable the validator; enter a stronger unique password at the secure setup prompt. Existing accounts are only verified, never reset.

## Frontend reports that the API is unavailable

1. Check that `start_backend.ps1` reports `http://127.0.0.1:8000/` ready.
2. Visit `http://127.0.0.1:8000/api/v1/health/`.
3. Confirm the frontend URL is `http://127.0.0.1:5175/`.
4. Inspect the two current log files named in the scripts' output under `%TEMP%\privacyshield-demo-runtime`.

The frontend is configured for the API at `http://127.0.0.1:8000/api/v1`. Do not point it at a live database or expose credentials through `VITE_*` variables.

## Refresh fails after login

The browser must accept the HttpOnly `refresh_token` cookie and send the readable CSRF cookie/header. Use the same `127.0.0.1` host for both services; do not mix `localhost` and `127.0.0.1` during a session. The refresh token is not stored in JavaScript-accessible local storage.

## Broker or worker reports unavailable

This laptop setup deliberately leaves `CELERY_BROKER_URL` empty and uses the local `ThreadPoolExecutor`. It does not install or start Redis/Valkey/Celery infrastructure. A configured broker that fails must be reported as a failed job, not silently switched to local execution.

## Setup reports an existing account mismatch

No existing user's password or privilege is changed. Confirm you entered the password already associated with that local demo account. If unknown, use a separate new SQLite path under `%TEMP%` with `-DatabasePath` and `-MediaPath` rather than resetting or overwriting data.

## Logs and cleanup

Startup logs and PID manifests are in `%TEMP%\privacyshield-demo-runtime`. `.\stop_demo.ps1` stops only recorded process IDs that still match the recorded executable and command line. It does not delete database/media files or logs.

For functional limitations and validation scope, see [FINAL_RUNTIME_VALIDATION.md](./FINAL_RUNTIME_VALIDATION.md).
